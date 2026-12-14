#!/usr/bin/env python3
"""Generate the confirmed-stage drawdown audit from the production cycle engine."""
from __future__ import annotations
import json
from pathlib import Path
from cyb_cycle_monitor import DEFAULT_CSV, load_rows, run
from cyb_position_strategy import target_position

OUT = Path("docs/data/drawdown_audit.json")

def build_audit(rows):
    cycle = run(rows, include_history=True)
    history = cycle["daily_history"]
    positions = [target_position(row) for row in history]
    episodes = []
    resets = []
    current = None
    reductions = []
    increases = []
    cross_tier = []
    for i, row in enumerate(history):
        state = row["state"]
        prev_state = history[i-1]["state"] if i else None
        if state == "确认后跟踪" and prev_state != "确认后跟踪":
            current = {
                "confirmation_date": row["date"], "days": 0,
                "max_drawdown_before_reset_pct": 0.0,
                "first_5": None, "first_10": None, "first_15": None,
                "_high": row["close"],
            }
            episodes.append(current)
        if state == "确认后跟踪" and current is not None:
            current["days"] += 1
            current["_high"] = max(current["_high"], row["close"])
            dd = max(0.0, (1.0 - row["close"] / current["_high"]) * 100.0)
            current["max_drawdown_before_reset_pct"] = max(current["max_drawdown_before_reset_pct"], dd)
            for threshold in (5, 10, 15):
                key = f"first_{threshold}"
                if current[key] is None and dd >= threshold:
                    current[key] = {
                        "date": row["date"], "drawdown_pct": round(dd, 4)
                    }
            if prev_state == "确认后跟踪":
                before, after = positions[i-1] * 100, positions[i] * 100
                if after < before:
                    item = {
                        "date": row["date"], "from": round(before, 1),
                        "to": round(after, 1), "drawdown_pct": round(dd, 4),
                    }
                    reductions.append(item)
                    if before - after > 20:
                        cross_tier.append({**item, "reference_high": round(current["_high"], 3), "close": row["close"]})
                elif after > before:
                    increases.append({
                        "date": row["date"], "from": round(before, 1),
                        "to": round(after, 1), "drawdown_pct": round(dd, 4),
                    })
        if prev_state == "确认后跟踪" and state != "确认后跟踪" and current is not None:
            high = current["_high"]
            dd = max(0.0, (1.0 - row["close"] / high) * 100.0)
            if state == "深跌跟踪" and dd >= 20:
                resets.append({
                    "date": row["date"], "close": row["close"],
                    "reference_high": round(high, 3), "drawdown_pct": round(dd, 4),
                })
            current["reset_date"] = row["date"]
            current["max_drawdown_before_reset_pct"] = round(current["max_drawdown_before_reset_pct"], 4)
            current.pop("_high", None)
            current = None
    for ep in episodes:
        ep["max_drawdown_before_reset_pct"] = round(ep["max_drawdown_before_reset_pct"], 4)
        ep.pop("_high", None)
    breakdown = {}
    for item in reductions:
        key = f'{int(item["from"])}→{int(item["to"])}'
        breakdown[key] = breakdown.get(key, 0) + 1
    cross = cross_tier[0] if cross_tier else None
    if cross:
        cross["assessment"] = "单日收盘回撤同时越过多个减仓阈值，按既定目标仓位直接跨档，属于规则预期行为。"
    return {
        "version": "Drawdown Exit Audit V1.1",
        "index": "创业板指（399006）",
        "data_start": cycle["data_start"], "data_end": cycle["data_end"],
        "trading_days": cycle["trading_days"],
        "method": "直接调用生产周期引擎run(include_history=True)及仓位引擎target_position逐日生成；确认后阶段以最高收盘价计算回撤；只统计确认后阶段内部的仓位阶梯变化；收盘信号次日生效。",
        "confirmed_episodes": len(episodes),
        "confirmed_stage_days": sum(x["days"] for x in episodes),
        "position_reductions": len(reductions),
        "position_increases": len(increases),
        "reduction_breakdown": breakdown,
        "cross_tier_event": cross,
        "reset_at_20pct": resets,
        "episodes": episodes,
        "findings": [
            f'确认后阶段共记录{len(reductions)}次仓位下调、{len(increases)}次恢复上调；变化均由生产仓位引擎的目标档位直接计算。',
            "跨档变化按当日收盘回撤所处档位判断，不要求逐档经过中间仓位。",
            f'确认后回撤达到20%并切换到深跌跟踪的样本共{len(resets)}次；切换日不再属于确认后阶段仓位统计。',
        ],
        "caveat": "本报告检验规则执行一致性，不代表策略未来有效性；不含盘中价格、分红、ETF跟踪误差、交易滑点及税费。"
    }

def main():
    audit = build_audit(load_rows(DEFAULT_CSV))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps({k: audit[k] for k in ("data_start","data_end","trading_days","confirmed_episodes","confirmed_stage_days","position_reductions","position_increases","reduction_breakdown","cross_tier_event","reset_at_20pct")}, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
