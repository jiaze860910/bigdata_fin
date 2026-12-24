#!/usr/bin/env python3
"""Append one idempotent daily snapshot to the frozen-strategy forward-tracking ledger."""
from __future__ import annotations
import json
import sys
from pathlib import Path

def build_snapshot(strategy):
    rolling = strategy.get("rolling_stability", {})
    latest_rolling = (rolling.get("rolling") or [])[-1:]
    cost10 = next((x for x in strategy.get("cost_sensitivity", []) if x.get("one_way_cost_bps") == 10), {})
    stability = strategy.get("position_stability_analysis", {})
    scenarios = stability.get("scenarios", [])
    by_name = {row.get("scenario", "").split()[0]: row.get("latest_target_position_pct") for row in scenarios}
    formal = strategy.get("current_target_position_pct")
    scenario_positions = {
        "A_formal_pct": by_name.get("A", formal),
        "B_confirm_2d_pct": by_name.get("B"),
        "C_buffer_pct": by_name.get("C"),
    }
    comparable = [value for value in scenario_positions.values() if value is not None]
    divergent = [
        name for name, value in (
            ("B", scenario_positions["B_confirm_2d_pct"]),
            ("C", scenario_positions["C_buffer_pct"]),
        )
        if value is not None and formal is not None and value != formal
    ]
    position_stability_snapshot = {
        **scenario_positions,
        "divergent_scenarios_vs_formal": divergent,
        "max_gap_pct_points": round(max(comparable) - min(comparable), 1) if comparable else None,
        "formal_rule_changed": False,
    } if scenarios else None
    return {
        "date": strategy["data_end"],
        "cycle_state": strategy["cycle_state"],
        "target_position_pct": strategy["current_target_position_pct"],
        "strategy_total_return_pct": strategy["strategy"]["total_return_pct"],
        "strategy_max_drawdown_pct": strategy["strategy"]["max_drawdown_pct"],
        "strategy_cagr_pct": strategy["strategy"]["cagr_pct"],
        "average_exposure_pct": strategy["strategy"]["average_exposure_pct"],
        "one_way_turnover_pct": strategy["strategy"]["one_way_turnover_pct"],
        "return_10bp_pct": cost10.get("total_return_pct"),
        "latest_3y_window": latest_rolling[0] if latest_rolling else None,
        "position_stability": position_stability_snapshot,
    }

def detect_alerts(previous, current):
    if not previous:
        return []
    alerts = []
    if current["cycle_state"] != previous["cycle_state"]:
        alerts.append({"level": "重要", "type": "周期阶段变化", "message": f'{previous["cycle_state"]} → {current["cycle_state"]}'})
    if current["target_position_pct"] != previous["target_position_pct"]:
        alerts.append({"level": "重要", "type": "建议仓位变化", "message": f'{previous["target_position_pct"]}% → {current["target_position_pct"]}%'})
    deterioration = current["strategy_max_drawdown_pct"] - previous["strategy_max_drawdown_pct"]
    if deterioration >= 3:
        alerts.append({"level": "风险", "type": "历史最大回撤恶化", "message": f'扩大 {deterioration:.2f} 个百分点'})
    current_stability = current.get("position_stability")
    previous_stability = previous.get("position_stability")
    if current_stability:
        current_divergence = current_stability.get("divergent_scenarios_vs_formal", [])
        previous_divergence = (previous_stability or {}).get("divergent_scenarios_vs_formal", [])
        if current_divergence != previous_divergence:
            label = "、".join(current_divergence) if current_divergence else "无"
            alerts.append({
                "level": "观察",
                "type": "实验档位与正式规则分歧变化",
                "message": f"当前分歧方案：{label}；实验值仅供前瞻比较，不改变正式目标仓位",
            })
    return alerts

def update_ledger(strategy_path, ledger_path):
    strategy = json.loads(Path(strategy_path).read_text(encoding="utf-8"))
    snapshot = build_snapshot(strategy)
    path = Path(ledger_path)
    ledger = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
        "version": "Forward Tracking V1.0",
        "strategy_frozen": True,
        "method": "每个交易日记录一次冻结策略快照；同一数据日期重复运行时覆盖当日记录，不重复计数。",
        "snapshots": [],
    }
    rows = ledger.setdefault("snapshots", [])
    if rows and snapshot["date"] < rows[-1]["date"]:
        # A delayed/older data snapshot must never roll the ledger backward.
        # Treat it as a safe no-op so the dashboard can still publish the
        # verified current data while preserving the newer existing ledger.
        ledger["_update_status"] = "stale_snapshot_ignored"
        ledger["_incoming_snapshot_date"] = snapshot["date"]
        return ledger
    previous = rows[-2] if rows and snapshot["date"] == rows[-1]["date"] and len(rows) > 1 else (rows[-1] if rows and snapshot["date"] != rows[-1]["date"] else None)
    snapshot["alerts"] = detect_alerts(previous, snapshot)
    if rows and snapshot["date"] == rows[-1]["date"]:
        rows[-1] = snapshot
    else:
        rows.append(snapshot)
    ledger["latest_date"] = snapshot["date"]
    ledger["snapshot_count"] = len(rows)
    ledger["_update_status"] = "updated"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return ledger

if __name__ == "__main__":
    strategy_file = sys.argv[1] if len(sys.argv) > 1 else "docs/strategy_latest.json"
    ledger_file = sys.argv[2] if len(sys.argv) > 2 else "docs/data/forward_tracking.json"
    result = update_ledger(strategy_file, ledger_file)
    print(json.dumps({
        "latest_date": result["latest_date"],
        "snapshot_count": result["snapshot_count"],
        "status": result.get("_update_status", "unchanged"),
        "incoming_snapshot_date": result.get("_incoming_snapshot_date"),
    }, ensure_ascii=False))
