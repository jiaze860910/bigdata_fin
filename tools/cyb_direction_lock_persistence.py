"""Research-only persistence prototype for the weekly direction-lock state machine.

Snapshots are deliberately not wired into any production cycle engine.
"""
from __future__ import annotations
import hashlib
import json

SCHEMA_VERSION = 1
RULE_VERSION = "weekly-direction-lock-research-v1"


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _digest(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _rows(weekly, bull_flags, bear_flags):
    result = []
    for day, close in weekly:
        key = day.isoformat() if hasattr(day, "isoformat") else str(day)
        result.append({"date": key, "close": float(close),
                       "bull": bool(bull_flags.get(key, False)),
                       "bear": bool(bear_flags.get(key, False))})
    return result


def _advance(direction, transitions, row):
    bull, bear = row["bull"], row["bear"]
    if bull and bear:
        return direction
    target = "bull" if bull else ("bear" if bear else None)
    if target and target != direction:
        transitions.append({"date": row["date"], "from": direction, "to": target,
                            "close": round(row["close"], 6)})
        return target
    return direction


def replay_full(weekly, bull_flags, bear_flags):
    rows = _rows(weekly, bull_flags, bear_flags)
    direction, transitions = None, []
    for row in rows:
        direction = _advance(direction, transitions, row)
    return {"direction": direction, "transitions": transitions,
            "data_end": rows[-1]["date"] if rows else None,
            "row_count": len(rows)}


def create_snapshot(weekly, bull_flags, bear_flags, *, source_id="primary",
                    rule_version=RULE_VERSION):
    rows = _rows(weekly, bull_flags, bear_flags)
    direction, transitions = None, []
    for row in rows:
        direction = _advance(direction, transitions, row)
    payload = {
        "schema_version": SCHEMA_VERSION, "rule_version": rule_version,
        "source_id": source_id, "data_end": rows[-1]["date"] if rows else None,
        "row_count": len(rows), "prefix_digest": _digest(rows),
        "direction": direction, "transitions": transitions,
        "last_row": rows[-1] if rows else None,
    }
    payload["snapshot_digest"] = _digest(payload)
    return payload


def _valid_snapshot(snapshot):
    if not isinstance(snapshot, dict):
        return False
    if snapshot.get("schema_version") != SCHEMA_VERSION:
        return False
    supplied = snapshot.get("snapshot_digest")
    payload = {k: v for k, v in snapshot.items() if k != "snapshot_digest"}
    return bool(supplied) and supplied == _digest(payload)


def update_from_snapshot(snapshot, weekly, bull_flags, bear_flags, *,
                         source_id="primary", rule_version=RULE_VERSION):
    """Return incremental result or an explicit rebuild-required reason."""
    if not _valid_snapshot(snapshot):
        return {"status": "rebuild_required", "reason": "snapshot_invalid_or_corrupt"}
    if snapshot.get("rule_version") != rule_version:
        return {"status": "rebuild_required", "reason": "rule_version_changed"}
    if snapshot.get("source_id") != source_id:
        return {"status": "rebuild_required", "reason": "source_changed"}
    rows = _rows(weekly, bull_flags, bear_flags)
    old_count = snapshot.get("row_count", -1)
    if old_count < 0 or len(rows) < old_count:
        return {"status": "rebuild_required", "reason": "history_truncated"}
    old_rows = rows[:old_count]
    if _digest(old_rows) != snapshot.get("prefix_digest"):
        return {"status": "rebuild_required", "reason": "historical_data_or_signal_revision"}
    if old_count and (rows[old_count - 1] != snapshot.get("last_row")
                      or rows[old_count - 1]["date"] != snapshot.get("data_end")):
        return {"status": "rebuild_required", "reason": "snapshot_boundary_mismatch"}

    direction = snapshot.get("direction")
    transitions = list(snapshot.get("transitions", []))
    appended = rows[old_count:]
    for row in appended:
        direction = _advance(direction, transitions, row)
    return {
        "status": "incremental",
        "direction": direction,
        "transitions": transitions,
        "appended_rows_processed": len(appended),
        "data_end": rows[-1]["date"] if rows else None,
        "row_count": len(rows),
        "next_snapshot": create_snapshot(weekly, bull_flags, bear_flags,
                                         source_id=source_id, rule_version=rule_version),
    }


def recover_by_rebuild(weekly, bull_flags, bear_flags, *, source_id="primary",
                       rule_version=RULE_VERSION):
    result = replay_full(weekly, bull_flags, bear_flags)
    return {"status": "rebuilt", **result,
            "next_snapshot": create_snapshot(weekly, bull_flags, bear_flags,
                                             source_id=source_id, rule_version=rule_version)}


def historical_checkpoint_audit(weekly, rolling_audit, bear_rule_audit,
                                *, source_id="primary", rule_version=RULE_VERSION):
    """Compare snapshot+incremental continuation with full causal replay at every cutoff."""
    bull = {x["date"]: bool(x.get("bull_confirmed"))
            for x in (rolling_audit or {}).get("weekly_states", [])}
    bear = {x["date"]: bool(x.get("low_break_plus_strict"))
            for x in (bear_rule_audit or {}).get("weekly_states", [])}
    rows = list(weekly or [])
    baseline = replay_full(rows, bull, bear)
    failures = []
    for cutoff in range(len(rows) + 1):
        snap = create_snapshot(rows[:cutoff], bull, bear,
                               source_id=source_id, rule_version=rule_version)
        resumed = update_from_snapshot(snap, rows, bull, bear,
                                       source_id=source_id, rule_version=rule_version)
        if (resumed.get("status") != "incremental" or
                resumed.get("direction") != baseline["direction"] or
                resumed.get("transitions") != baseline["transitions"]):
            failures.append({"cutoff_rows": cutoff,
                             "status": resumed.get("status"),
                             "reason": resumed.get("reason")})
            if len(failures) >= 20:
                break
    return {
        "method": "snapshot at every historical weekly cutoff, then process remaining rows",
        "checkpoints_tested": len(rows) + 1,
        "matching_checkpoints": len(rows) + 1 - len(failures),
        "failed_checkpoints": len(failures),
        "full_replay_direction": baseline["direction"],
        "full_replay_transition_count": len(baseline["transitions"]),
        "failure_examples": failures,
        "research_only": True,
        "limitations": [
            "This verifies deterministic state continuation on the supplied historical signal stream.",
            "It does not verify persistence storage durability, concurrent writers, or external provider operational guarantees.",
            "Historical corrections and source/rule changes deliberately require full rebuild."
        ]
    }


# Filesystem persistence helpers: research-only, not wired to production.
import os
import tempfile
import time
from pathlib import Path


class SnapshotConflict(RuntimeError):
    """Another writer changed the snapshot after this caller read it."""


class SnapshotLockTimeout(TimeoutError):
    """Could not acquire the single-writer lock within the configured window."""


def load_snapshot_file(path):
    """Load and validate a persisted JSON snapshot."""
    with Path(path).open("r", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    if not _valid_snapshot(snapshot):
        raise ValueError("persisted snapshot is invalid or corrupt")
    return snapshot


def save_snapshot_atomic(path, snapshot, *, expected_digest,
                         lock_timeout=2.0, fail_after_temp_write=False):
    """Atomic compare-and-swap write.

    expected_digest is the digest observed by the caller; use None only when
    the caller expects the snapshot file not to exist. A retry that finds the
    exact same snapshot already present is treated as idempotent success.
    """
    if not _valid_snapshot(snapshot):
        raise ValueError("refusing to persist an invalid snapshot")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    lock_path = target.with_name(target.name + ".lock")
    deadline = time.monotonic() + max(0.0, lock_timeout)
    lock_fd = None
    while lock_fd is None:
        try:
            lock_fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            if time.monotonic() >= deadline:
                raise SnapshotLockTimeout("snapshot writer lock timed out")
            time.sleep(0.01)

    temp_path = None
    try:
        os.write(lock_fd, str(os.getpid()).encode("ascii"))
        os.close(lock_fd)
        lock_fd = None

        current = None
        if target.exists():
            current = load_snapshot_file(target)
            if current.get("snapshot_digest") == snapshot.get("snapshot_digest"):
                return {"status": "already_present", "snapshot_digest": snapshot["snapshot_digest"]}
        current_digest = current.get("snapshot_digest") if current else None
        if current_digest != expected_digest:
            raise SnapshotConflict("snapshot changed since it was read")

        fd, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp",
                                         dir=str(target.parent))
        temp_path = Path(temp_name)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(snapshot, handle, ensure_ascii=False, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())

        if fail_after_temp_write:
            raise OSError("simulated interruption after temporary-file fsync")

        os.replace(str(temp_path), str(target))
        temp_path = None
        try:
            dir_fd = os.open(str(target.parent), os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            # Some filesystems do not support directory fsync; atomic replace
            # still protects readers from partially written JSON.
            pass
        return {"status": "written", "snapshot_digest": snapshot["snapshot_digest"]}
    finally:
        if lock_fd is not None:
            os.close(lock_fd)
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
        try:
            lock_path.unlink(missing_ok=True)
        except OSError:
            pass
