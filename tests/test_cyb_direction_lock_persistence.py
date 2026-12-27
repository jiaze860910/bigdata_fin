import json
import unittest
from datetime import date, timedelta
from cyb_direction_lock_persistence import (
    create_snapshot, update_from_snapshot, replay_full, recover_by_rebuild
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

    def test_rebuild_restores_full_history_state(self):
        weekly, bull, bear = self._fixture()
        rebuilt = recover_by_rebuild(weekly, bull, bear)
        full = replay_full(weekly, bull, bear)
        self.assertEqual(rebuilt["status"], "rebuilt")
        self.assertEqual(rebuilt["direction"], full["direction"])
        self.assertEqual(rebuilt["transitions"], full["transitions"])


if __name__ == "__main__":
    unittest.main()
