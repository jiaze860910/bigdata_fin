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
