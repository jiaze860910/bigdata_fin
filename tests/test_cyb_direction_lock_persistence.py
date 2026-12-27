import json
import unittest
import tempfile
import os
import signal
import subprocess
import sys
import time
import fcntl
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from cyb_direction_lock_persistence import (
    create_snapshot, update_from_snapshot, replay_full, recover_by_rebuild,
    save_snapshot_atomic, load_snapshot_file, SnapshotConflict, SnapshotLockTimeout
)


class DirectionLockPersistenceTests(unittest.TestCase):
    def _fixture(self):
        weekly = [(date(2024, 1, 5) + timedelta(days=7*i), 100+i) for i in range(8)]
        bull = {"2024-01-05": True, "2024-02-02": True}
        bear = {"2024-01-26": True, "2024-02-16": True}
        return weekly, bull, bear

    def test_append_increment_matches_full_replay_and_restart(self):
        weekly, bull, bear = self._fixture()
        first = (weekly[:5], {k:v for k,v in bull.items() if k <= "2024-02-02"},
                 {k:v for k,v in bear.items() if k <= "2024-02-02"})
        snap = create_snapshot(*first)
        # Simulate process restart by JSON serialization/deserialization.
        snap = json.loads(json.dumps(snap))
        result = update_from_snapshot(snap, weekly, bull, bear)
        full = replay_full(weekly, bull, bear)
        self.assertEqual(result["status"], "incremental")
        self.assertEqual(result["appended_rows_processed"], 3)
        self.assertEqual(result["direction"], full["direction"])
        self.assertEqual(result["transitions"], full["transitions"])

    def test_historical_revision_requires_rebuild(self):
        weekly, bull, bear = self._fixture()
        snap = create_snapshot(weekly[:5], bull, bear)
        revised = list(weekly)
        revised[1] = (revised[1][0], revised[1][1] + 0.25)
        result = update_from_snapshot(snap, revised, bull, bear)
        self.assertEqual(result["status"], "rebuild_required")
        self.assertEqual(result["reason"], "historical_data_or_signal_revision")

    def test_source_switch_requires_rebuild(self):
        weekly, bull, bear = self._fixture()
        snap = create_snapshot(weekly[:5], bull, bear, source_id="primary")
        result = update_from_snapshot(snap, weekly, bull, bear, source_id="backup")
        self.assertEqual(result["reason"], "source_changed")

    def test_rule_change_requires_rebuild(self):
        weekly, bull, bear = self._fixture()
        snap = create_snapshot(weekly[:5], bull, bear)
        result = update_from_snapshot(snap, weekly, bull, bear, rule_version="new-rule")
        self.assertEqual(result["reason"], "rule_version_changed")

    def test_corrupted_snapshot_requires_rebuild(self):
        weekly, bull, bear = self._fixture()
        snap = create_snapshot(weekly[:5], bull, bear)
        snap["direction"] = "bear"
        result = update_from_snapshot(snap, weekly, bull, bear)
        self.assertEqual(result["reason"], "snapshot_invalid_or_corrupt")

    def test_every_historical_checkpoint_matches_full_replay(self):
        from cyb_direction_lock_persistence import historical_checkpoint_audit
        weekly, bull, bear = self._fixture()
        rolling = {"weekly_states": [
            {"date": d.isoformat(), "bull_confirmed": bull.get(d.isoformat(), False)}
            for d, _ in weekly]}
        bear_audit = {"weekly_states": [
            {"date": d.isoformat(), "low_break_plus_strict": bear.get(d.isoformat(), False)}
            for d, _ in weekly]}
        result = historical_checkpoint_audit(weekly, rolling, bear_audit)
        self.assertEqual(result["checkpoints_tested"], len(weekly) + 1)
        self.assertEqual(result["failed_checkpoints"], 0)

    def test_atomic_write_interruption_preserves_previous_snapshot(self):
        weekly, bull, bear = self._fixture()
        old = create_snapshot(weekly[:5], bull, bear)
        new = create_snapshot(weekly, bull, bear)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            save_snapshot_atomic(path, old, expected_digest=None)
            with self.assertRaises(OSError):
                save_snapshot_atomic(path, new, expected_digest=old["snapshot_digest"],
                                     fail_after_temp_write=True)
            self.assertEqual(load_snapshot_file(path)["snapshot_digest"], old["snapshot_digest"])
            self.assertTrue(path.with_name(path.name + ".lock").exists())
            self.assertEqual(list(Path(folder).glob("*.tmp")), [])

    def test_duplicate_retry_is_idempotent(self):
        weekly, bull, bear = self._fixture()
        snap = create_snapshot(weekly, bull, bear)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            first = save_snapshot_atomic(path, snap, expected_digest=None)
            retry = save_snapshot_atomic(path, snap, expected_digest=None)
            self.assertEqual(first["status"], "written")
            self.assertEqual(retry["status"], "already_present")

    def test_compare_and_swap_allows_only_one_concurrent_writer(self):
        weekly, bull, bear = self._fixture()
        base = create_snapshot(weekly[:5], bull, bear)
        candidate_a = create_snapshot(weekly, bull, bear, rule_version="candidate-a")
        candidate_b = create_snapshot(weekly, bull, bear, rule_version="candidate-b")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            save_snapshot_atomic(path, base, expected_digest=None)
            def write(candidate):
                try:
                    return save_snapshot_atomic(path, candidate,
                                                expected_digest=base["snapshot_digest"])
                except SnapshotConflict:
                    return {"status": "conflict"}
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(write, [candidate_a, candidate_b]))
            statuses = sorted(x["status"] for x in results)
            self.assertEqual(statuses, ["conflict", "written"])
            self.assertIn(load_snapshot_file(path)["snapshot_digest"],
                          [candidate_a["snapshot_digest"], candidate_b["snapshot_digest"]])

    def test_writer_lock_timeout_is_explicit(self):
        weekly, bull, bear = self._fixture()
        snap = create_snapshot(weekly, bull, bear)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            lock = path.with_name(path.name + ".lock")
            fd = os.open(str(lock), os.O_CREAT | os.O_RDWR, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                with self.assertRaises(SnapshotLockTimeout):
                    save_snapshot_atomic(path, snap, expected_digest=None, lock_timeout=0.03)
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)

    def test_forced_process_exit_releases_lock_and_next_writer_recovers(self):
        weekly, bull, bear = self._fixture()
        snap = create_snapshot(weekly, bull, bear)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            lock = path.with_name(path.name + ".lock")
            script = (
                "import fcntl,os,sys,time; "
                "fd=os.open(sys.argv[1],os.O_CREAT|os.O_RDWR,0o600); "
                "fcntl.flock(fd,fcntl.LOCK_EX); "
                "print('LOCKED',flush=True); time.sleep(60)"
            )
            proc = subprocess.Popen([sys.executable, "-c", script, str(lock)],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                self.assertEqual(proc.stdout.readline().strip(), "LOCKED")
                proc.kill()
                proc.wait(timeout=5)
                result = save_snapshot_atomic(path, snap, expected_digest=None, lock_timeout=0.5)
                self.assertEqual(result["status"], "written")
                self.assertEqual(load_snapshot_file(path)["snapshot_digest"],
                                 snap["snapshot_digest"])
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)

    def test_rebuild_restores_full_history_state(self):
        weekly, bull, bear = self._fixture()
        rebuilt = recover_by_rebuild(weekly, bull, bear)
        full = replay_full(weekly, bull, bear)
        self.assertEqual(rebuilt["status"], "rebuilt")
        self.assertEqual(rebuilt["direction"], full["direction"])
        self.assertEqual(rebuilt["transitions"], full["transitions"])


if __name__ == "__main__":
    unittest.main()
