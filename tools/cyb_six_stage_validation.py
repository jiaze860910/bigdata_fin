#!/usr/bin/env python3
"""创业板六阶段严格逐日历史验证；每个截面仅使用当日及之前数据。"""
from __future__ import annotations
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from cyb_cycle_monitor import load_rows, run
from cyb_six_stage import identify_six_stage


def validate(rows):
    observations = []
    for end in range(252, len(rows) + 1):
        prefix = rows[:end]
        engine = run(prefix)
        stage = identify_six_stage(prefix, engine)
        trough = (engine.get("current", {}).get("candidate_trough") or {})
        observations.append({
            "date": prefix[-1][0].isoformat(),
            "close": float(prefix[-1][1]),
            "stage": int(stage["stage_no"]),
            "trough_date": trough.get("date"),
            "trough_close": trough.get("close"),
        })

    counts = Counter(x["stage"] for x in observations)
    transitions = []
    for i, item in enumerate(observations):
        if i == 0 or item["stage"] != observations[i-1]["stage"]:
            transitions.append({"date": item["date"], "stage": item["stage"]})
    durations = []
    for i, item in enumerate(transitions):
        start_idx = next(j for j, x in enumerate(observations) if x["date"] == item["date"])
        end_date = transitions[i+1]["date"] if i+1 < len(transitions) else None
        end_idx = next((j for j, x in enumerate(observations) if x["date"] == end_date), len(observations)) if end_date else len(observations)
        durations.append({"stage": item["stage"], "start": item["date"], "end": end_date, "sessions": end_idx-start_idx})

    def forward_audit(stage_no, horizons=(20, 40, 60)):
        signals = [i for i, x in enumerate(observations) if x["stage"] == stage_no and (i == 0 or observations[i-1]["stage"] != stage_no)]
        results = []
        for i in signals:
            row = observations[i]
            future = rows[252+i:]
            if stage_no == 3:
                if row["trough_close"] is None:
                    continue
                record = {"signal_date": row["date"], "trough_date": row["trough_date"], "trough_close": row["trough_close"]}
                for h in horizons:
                    window = future[:h]
                    record[f"new_low_within_{h}d"] = any(c < float(row["trough_close"]) for _, c in window) if len(window) == h else None
            else:
                record = {"signal_date": row["date"], "signal_close": row["close"]}
                for h in horizons:
                    window = future[:h]
                    if len(window) == h:
                        closes = [float(c) for _, c in window]
                        record[f"return_{h}d_pct"] = round((closes[-1]/row["close"]-1)*100, 2)
                        record[f"max_drawdown_{h}d_pct"] = round((min(closes)/row["close"]-1)*100, 2)
                    else:
                        record[f"return_{h}d_pct"] = None
                        record[f"max_drawdown_{h}d_pct"] = None
            results.append(record)
        return results

    return {
        "validation_version": "walk-forward-v1",
        "method": "逐交易日截断历史数据；每个日期仅使用当日及之前的日线收盘价；原周期引擎与六阶段规则均按当日重新计算。",
        "data_start": rows[0][0].isoformat(),
        "data_end": rows[-1][0].isoformat(),
        "trading_days": len(rows),
        "evaluated_days": len(observations),
        "stage_day_counts": {str(k): counts.get(k, 0) for k in range(1, 7)},
        "stage_transitions": transitions,
        "stage_durations": durations,
        "stage3_entry_forward_audit": forward_audit(3),
        "stage6_entry_forward_audit": forward_audit(6),
        "caveat": "这是规则的历史识别稳定性审计，不是收益回测或未来预测；破位/收益统计仅对完整未来观察窗口报告。",
    }


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "real_data/01_指数数据/cyb_index_daily.csv"
    print(json.dumps(validate(load_rows(path)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
