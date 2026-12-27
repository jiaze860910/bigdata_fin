#!/usr/bin/env python3
"""Isolated shadow updater for the research-only weekly direction-lock snapshot.

This module is intentionally not imported by the production cycle engine.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from cyb_direction_lock_persistence import (  # noqa: E402
    RULE_VERSION, create_snapshot, load_snapshot_file, replay_full,
    recover_by_rebuild, save_snapshot_atomic, update_from_snapshot,
)
from cyb_major_cycle_research import load_daily, weekly_bars  # noqa: E402


SOURCE_ID_PREFIX = "399006-daily-csv"


def _signal_flags(report: dict) -> tuple[dict, dict]:
    rolling = report.get("rolling_walk_forward_full_cycle_audit") or {}
    bear = report.get("bear_risk_rule_comparison_audit") or {}
    rolling_rows = rolling.get("weekly_states")
    bear_rows = bear.get("weekly_states")
    if not isinstance(rolling_rows, list) or not isinstance(bear_rows, list):
        raise ValueError("research report is missing causal weekly signal states")
    bull_flags = {
        str(row["date"]): bool(row.get("bull_confirmed"))
        for row in rolling_rows if row.get("date")
    }
    bear_flags = {
        str(row["date"]): bool(row.get("low_break_plus_strict"))
        for row in bear_rows if row.get("date")
    }
    return bull_flags, bear_flags


def compute_shadow_result(weekly, bull_flags, bear_flags, prior_snapshot=None,
                          *, source_id=SOURCE_ID_PREFIX, rule_version=RULE_VERSION):
    """Resume or rebuild, then require exact equality with a full causal replay."""
    full = replay_full(weekly, bull_flags, bear_flags)
    if prior_snapshot is None:
        rebuilt = recover_by_rebuild(
            weekly, bull_flags, bear_flags,
            source_id=source_id, rule_version=rule_version,
        )
        status = "initialized_full_replay"
        reason = "no_prior_snapshot"
        appended = len(weekly)
        snapshot = rebuilt["next_snapshot"]
    else:
        resumed = update_from_snapshot(
            prior_snapshot, weekly, bull_flags, bear_flags,
            source_id=source_id, rule_version=rule_version,
        )
        if resumed.get("status") == "incremental":
            status = "incremental"
            reason = None
            appended = resumed["appended_rows_processed"]
            snapshot = resumed["next_snapshot"]
        else:
            reason = resumed.get("reason") or "unspecified_rebuild"
            rebuilt = recover_by_rebuild(
                weekly, bull_flags, bear_flags,
                source_id=source_id, rule_version=rule_version,
            )
            status = "full_rebuild"
            appended = len(weekly)
            snapshot = rebuilt["next_snapshot"]

    if (snapshot.get("direction") != full.get("direction")
            or snapshot.get("transitions") != full.get("transitions")
            or snapshot.get("row_count") != full.get("row_count")
            or snapshot.get("data_end") != full.get("data_end")):
        raise RuntimeError("shadow snapshot does not match full causal replay")

    return {
        "status": status,
        "reason": reason,
        "appended_rows_processed": appended,
        "full_replay": full,
        "snapshot": snapshot,
        "matches_full_replay": True,
    }


def run_shadow(csv_path: Path, report_path: Path, state_dir: Path,
               *, run_id: str, commit_sha: str):
    rows = load_daily(csv_path)
    weekly = weekly_bars(rows)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("data_end") != rows[-1][0].isoformat():
        raise ValueError("research report and checked-in daily CSV have different end dates")
    if report.get("weekly_observations") != len(weekly):
        raise ValueError("research report and checked-in daily CSV have different weekly counts")

    bull_flags, bear_flags = _signal_flags(report)
    update_status_path = Path("docs/data/update_status.json")
    update_status = {}
    if update_status_path.exists():
        update_status = json.loads(update_status_path.read_text(encoding="utf-8"))
    source_name = update_status.get("source") or "repository-daily-csv"
    source_id = f"{SOURCE_ID_PREFIX}:{source_name}"

    snapshot_path = state_dir / "snapshots" / "direction-lock.json"
    manifest_path = state_dir / "snapshots" / "manifest.json"
    prior = load_snapshot_file(snapshot_path) if snapshot_path.exists() else None

    result = compute_shadow_result(
        weekly, bull_flags, bear_flags, prior, source_id=source_id,
    )
    snapshot = result["snapshot"]
    expected_digest = prior.get("snapshot_digest") if prior else None
    persist = save_snapshot_atomic(
        snapshot_path, snapshot, expected_digest=expected_digest,
    )

    csv_digest = hashlib.sha256(csv_path.read_bytes()).hexdigest()
    manifest = {
        "purpose": "research-only shadow state; not consumed by production engine",
        "symbol": "399006",
        "source_id": source_id,
        "source_status": update_status.get("status"),
        "source_latest_date": update_status.get("latest_source_date"),
        "source_freshness_status": update_status.get("freshness_status"),
        "csv_sha256": csv_digest,
        "rule_version": RULE_VERSION,
        "snapshot_schema_version": snapshot.get("schema_version"),
        "snapshot_digest": snapshot.get("snapshot_digest"),
        "update_mode": result["status"],
        "rebuild_reason": result["reason"],
        "appended_rows_processed": result["appended_rows_processed"],
        "data_start": rows[0][0].isoformat(),
        "data_end": rows[-1][0].isoformat(),
        "daily_observations": len(rows),
        "weekly_observations": len(weekly),
        "direction": snapshot.get("direction"),
        "transition_count": len(snapshot.get("transitions", [])),
        "matches_full_causal_replay": result["matches_full_replay"],
        "snapshot_write_status": persist["status"],
        "workflow_run_id": str(run_id),
        "master_commit": commit_sha,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "production_engine_connected": False,
        "formal_strategy_changed": False,
        "formal_six_stage_changed": False,
        "cron_changed": False,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    temp = manifest_path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(manifest_path)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path, default=Path("real_data/01_指数数据/cyb_index_daily.csv"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--state-dir", type=Path, default=Path("state"))
    parser.add_argument("--run-id", default="manual")
    parser.add_argument("--commit-sha", default="unknown")
    args = parser.parse_args()
    run_shadow(args.csv, args.report, args.state_dir,
               run_id=args.run_id, commit_sha=args.commit_sha)


if __name__ == "__main__":
    main()
