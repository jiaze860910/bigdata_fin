#!/usr/bin/env python3
"""创业板独立仓位策略回放；不修改或替代周期识别规则。"""
from __future__ import annotations
import json
import sys
from pathlib import Path
from cyb_cycle_monitor import DEFAULT_CSV, load_rows, run

def target_position(snapshot):
    """返回收盘后目标仓位（0-1）；信号在当日收盘后形成，次日生效。"""
    state = snapshot["state"]
    if state == "正常观察":
        return 0.0
    if state == "深跌跟踪":
        progress = snapshot.get("rebound_progress_pct")
        progress = 0.0 if progress is None else max(0.0, min(100.0, progress))
        # 三档分批建仓，避免每日随价格微调导致过度换手。
        if progress <= 0:
            return 0.0
        if progress < 100.0 / 3.0:
            return 0.10
        if progress < 200.0 / 3.0:
            return 0.20
        return 0.30
    if state == "超跌反弹":
        return 0.60
    if state == "回撤修复":
        return 0.80
    if state == "确认后跟踪":
        drawdown = snapshot.get("post_confirmation_drawdown_pct") or 0.0
        if drawdown >= 20.0:
            return 0.0
        if drawdown >= 15.0:
            return 0.30
        if drawdown >= 10.0:
            return 0.60
        if drawdown >= 5.0:
            return 0.80
        return 1.0
    raise ValueError(f"未知周期阶段：{state}")

def portfolio_metrics(closes, positions, one_way_cost_bps=0.0):
    if len(closes) != len(positions):
        raise ValueError("收盘价与仓位序列长度必须一致")
    if one_way_cost_bps < 0:
        raise ValueError("交易成本不能为负数")
    equity = 1.0
    peak = 1.0
    max_drawdown = 0.0
    for i in range(1, len(closes)):
        # 前一日收盘后确定的仓位承受今日涨跌，避免使用未来信息。
        daily_return = (closes[i] / closes[i-1] - 1.0) * positions[i-1]
        equity *= 1.0 + daily_return
        # 今日收盘按新目标仓位再平衡；成本按单边成交额×费率扣除。
        traded_fraction = abs(positions[i] - positions[i-1])
        transaction_cost = traded_fraction * one_way_cost_bps / 10000.0
        equity *= max(0.0, 1.0 - transaction_cost)
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, 1.0 - equity / peak)
    years = max((len(closes)-1) / 252.0, 1/252.0)
    cagr = equity ** (1.0 / years) - 1.0
    changes = sum(1 for i in range(1, len(positions)) if positions[i] != positions[i-1])
    turnover = sum(abs(positions[i] - positions[i-1]) for i in range(1, len(positions)))
    return {
        "total_return_pct": round((equity - 1.0) * 100, 2),
        "cagr_pct": round(cagr * 100, 2),
        "max_drawdown_pct": round(max_drawdown * 100, 2),
        "average_exposure_pct": round(sum(positions) / len(positions) * 100, 2),
        "position_change_count": changes,
        "one_way_turnover_pct": round(turnover * 100, 2),
        "ending_equity": round(equity, 4),
        "one_way_cost_bps": one_way_cost_bps,
    }

def run_strategy(rows):
    cycle = run(rows, include_history=True)
    history = cycle["daily_history"]
    closes = [x["close"] for x in history]
    positions = [target_position(x) for x in history]
    strategy_stats = portfolio_metrics(closes, positions)
    buy_hold = portfolio_metrics(closes, [1.0] * len(closes))
    cost_sensitivity = [portfolio_metrics(closes, positions, bps) for bps in (2, 5, 10, 20)]
    latest = history[-1]
    return {
        "version": "Position Strategy V1.0",
        "data_start": cycle["data_start"],
        "data_end": cycle["data_end"],
        "trading_days": cycle["trading_days"],
        "cycle_state": cycle["state"],
        "current_target_position_pct": round(positions[-1] * 100, 1),
        "current_stage_rule": {
            "正常观察": "0%",
            "深跌跟踪": "0–30%，分三档10/20/30%建仓；反弹达到20%时转入60%",
            "超跌反弹": "60%",
            "回撤修复": "80%",
            "确认后跟踪": "回撤不足5%为100%；5/10/15%回撤阶梯降至80/60/30%；20%回撤降至0%并进入新周期",
        }[cycle["state"]],
        "latest_post_confirmation_drawdown_pct": latest.get("post_confirmation_drawdown_pct"),
        "strategy": strategy_stats,
        "buy_and_hold_100pct": buy_hold,
        "cost_sensitivity": cost_sensitivity,
        "comparison_note": "仓位在收盘后确定，下一交易日生效。成本敏感性按每100%单边成交额分别扣除2/5/10/20个基点；这是综合成本假设，不等同于真实券商费率。现金收益未计入，税费及ETF跟踪误差未单独建模。回放为规则检验，不是未来收益预测。",
    }

def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV
    print(json.dumps(run_strategy(load_rows(path)), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
