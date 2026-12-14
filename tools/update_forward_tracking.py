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
    return alerts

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
        raise ValueError("新快照日期早于现有记录，拒绝倒序写入")
    if rows and snapshot["date"] == rows[-1]["date"]:
        rows[-1] = snapshot
    else:
        rows.append(snapshot)
    ledger["latest_date"] = snapshot["date"]
    ledger["snapshot_count"] = len(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return ledger

if __name__ == "__main__":
    strategy_file = sys.argv[1] if len(sys.argv) > 1 else "docs/strategy_latest.json"
    ledger_file = sys.argv[2] if len(sys.argv) > 2 else "docs/data/forward_tracking.json"
    result = update_ledger(strategy_file, ledger_file)
    print(json.dumps({"latest_date": result["latest_date"], "snapshot_count": result["snapshot_count"]}, ensure_ascii=False))
