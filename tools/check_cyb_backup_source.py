#!/usr/bin/env python3
"""Read-only live check of the Tencent -> Eastmoney fallback selection path."""
from __future__ import annotations
import json
from datetime import date
from update_cyb_data import (
    BACKUP_SOURCE, CLOSE_TOLERANCE, SOURCE,
    fetch_eastmoney_bars, fetch_tencent_bars, select_latest_source,
)

def main():
    tencent = fetch_tencent_bars()
    tencent_latest = max(tencent)
    if len(tencent) < 2:
        raise RuntimeError("Tencent history is too short for a safe failover simulation")

    # Simulate a one-session primary-source lag without modifying local history.
    simulated_primary = {day: bar for day, bar in tencent.items() if day < tencent_latest}
    eastmoney = fetch_eastmoney_bars()
    selected, source = select_latest_source(
        simulated_primary, lambda: eastmoney, today=date.today()
    )
    if source != BACKUP_SOURCE:
        raise RuntimeError(
            f"Fallback was not selected: simulated primary latest={max(simulated_primary)}, "
            f"Eastmoney latest={max(eastmoney)}, selected source={source}"
        )
    if max(selected) <= max(simulated_primary):
        raise RuntimeError("Selected backup is not newer than the simulated stale primary")

    overlap_start = max(selected) 
    common = sorted(
        day for day in set(simulated_primary).intersection(selected)
        if day >= max(simulated_primary).replace(day=max(simulated_primary).day)
    )
    # Restrict validation to the latest 30 calendar days relative to the selected bar.
    from datetime import timedelta
    cutoff = max(selected) - timedelta(days=30)
    common = [day for day in common if day >= cutoff]
    if not common:
        raise RuntimeError("No recent overlapping sessions available for cross-source validation")
    diffs = {
        day.isoformat(): abs(simulated_primary[day]["close"] - selected[day]["close"])
        for day in common
    }
    worst = max(diffs.values())
    if worst > CLOSE_TOLERANCE:
        raise RuntimeError(
            f"Cross-source close validation failed: max difference={worst}, "
            f"tolerance={CLOSE_TOLERANCE}"
        )
    print(json.dumps({
        "status": "passed",
        "mode": "read_only_simulated_primary_lag",
        "primary_source": SOURCE,
        "simulated_primary_latest": max(simulated_primary).isoformat(),
        "backup_source": BACKUP_SOURCE,
        "backup_latest": max(selected).isoformat(),
        "backup_latest_close": selected[max(selected)]["close"],
        "overlap_sessions_checked": len(common),
        "max_overlap_close_difference": round(worst, 6),
        "close_tolerance": CLOSE_TOLERANCE,
        "local_csv_modified": False,
        "strategy_parameters_modified": False,
    }, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
