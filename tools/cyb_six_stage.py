#!/usr/bin/env python3
"""创业板六阶段周期定位；只读分析层，不改变正式仓位策略A。"""
from __future__ import annotations
from datetime import date

STAGES = [
    ("深度下跌", "前期主要下跌阶段"),
    ("底部候选区", "出现候选低点，底部尚未确认"),
    ("底部构筑", "候选低点稳定，底部结构逐步形成"),
    ("初步反转", "日线趋势转强，仍需周线确认"),
    ("周线趋势反转", "周线中期趋势得到确认"),
    ("牛市主升浪", "周线多头趋势及突破结构成立"),
]

def _sma(values, period):
    return sum(values[-period:]) / period if len(values) >= period else None

def _weekly_closes(rows):
    grouped = {}
    for day, close in rows:
        d = day if isinstance(day, date) else date.fromisoformat(str(day)[:10])
        iso = d.isocalendar()
        grouped[(iso.year, iso.week)] = (d, float(close))
    return [v[1] for _, v in sorted(grouped.items())]

def identify_six_stage(rows, engine_result):
    """基于日线/周线收盘数据定位六阶段；证据不足时保守停留在较早阶段。"""
    if len(rows) < 252:
        raise ValueError("六阶段定位至少需要252个交易日")
    closes = [float(x[1]) for x in rows]
    dates = [x[0].isoformat() if isinstance(x[0], date) else str(x[0])[:10] for x in rows]
    weekly = _weekly_closes(rows)
    state = engine_result.get("state")
    current = engine_result.get("current") or {}
    trough = current.get("candidate_trough")
    reasons, evidence = [], {}

    sma20, sma50 = _sma(closes, 20), _sma(closes, 50)
    sma20_prev5 = _sma(closes[:-5], 20)
    close = closes[-1]
    sma20_flat_or_rising = bool(sma20 and sma20_prev5 and sma20 >= sma20_prev5)
    daily_up = bool(sma20 and sma50 and sma20_prev5 and close > sma20 > sma50 and sma20 > sma20_prev5)
    ws10, ws20 = _sma(weekly, 10), _sma(weekly, 20)
    ws10_prev4 = _sma(weekly[:-4], 10)
    weekly_up = bool(ws10 and ws20 and ws10_prev4 and weekly[-1] > ws10 > ws20 and ws10 > ws10_prev4)
    prior26 = max(weekly[-27:-1]) if len(weekly) >= 27 else None
    breakout26 = bool(weekly_up and prior26 and weekly[-1] > prior26)
    evidence.update({
        "close": round(close, 3), "sma20": round(sma20, 3) if sma20 else None,
        "sma50": round(sma50, 3) if sma50 else None, "sma20_flat_or_rising": sma20_flat_or_rising, "daily_trend_up": daily_up,
        "weekly_close": round(weekly[-1], 3), "weekly_sma10": round(ws10, 3) if ws10 else None,
        "weekly_sma20": round(ws20, 3) if ws20 else None, "weekly_trend_up": weekly_up,
        "prior_26_week_high": round(prior26, 3) if prior26 else None,
        "weekly_breakout_26w": breakout26, "weekly_observations": len(weekly),
    })

    if breakout26:
        stage = 6
        reasons.append("周线多头排列且周收盘突破此前26周最高收盘")
    elif weekly_up and state == "确认后跟踪":
        stage = 5
        reasons.append("周期引擎已正式确认，且周线10/20周均线结构转强")
    elif daily_up and state in ("超跌反弹", "回撤修复", "确认后跟踪"):
        stage = 4
        reasons.append("日线收盘高于20/50日均线且20日均线上行")
    elif state in ("超跌反弹", "回撤修复", "确认后跟踪"):
        stage = 3
        reasons.append("已离开单纯候选谷底阶段，进入反弹与底部结构验证")
    elif state == "深跌跟踪":
        stage = 2
        reasons.append("候选谷底尚未满足原周期引擎的20%反弹确认")
        if trough:
            td = date.fromisoformat(trough["date"])
            sessions = sum(1 for x in rows if (x[0] if isinstance(x[0], date) else date.fromisoformat(str(x[0])[:10])) > td)
            recent20, previous20 = closes[-20:], closes[-40:-20]
            no_new_low = min(recent20) >= float(trough["close"])
            range_not_wider = bool(previous20 and max(recent20)-min(recent20) <= max(previous20)-min(previous20))
            evidence.update({
                "candidate_trough_date": trough["date"], "candidate_trough_close": round(float(trough["close"]), 3),
                "sessions_since_candidate_trough": sessions, "last_20_sessions_no_new_low": no_new_low,
                "last_20_range_not_wider_than_prior_20": range_not_wider,
            })
            if sessions >= 20 and no_new_low and range_not_wider and sma20_flat_or_rising:
                stage = 3
                reasons.append("候选谷底后至少20个交易日未创新低、近20日区间未扩大，且20日均线走平或上行")
            else:
                reasons.append("底部构筑条件未全部满足：需至少20个交易日不创新低、波动区间收敛且20日均线走平或上行")
    else:
        stage = 1
        reasons.append("尚未进入深跌跟踪周期，处于长期下跌/常态观察区")

    return {
        "version": "V1.0", "model": "创业板六阶段周期定位", "data_end": dates[-1],
        "latest_close": round(close, 3), "stage_no": stage, "stage_name": STAGES[stage-1][0],
        "stage_description": STAGES[stage-1][1], "next_stage": STAGES[stage][0] if stage < 6 else None,
        "status": "规则识别" if stage in (1, 2) else "结构确认中" if stage in (3, 4) else "趋势确认",
        "reasons": reasons, "evidence": evidence,
        "stage_definitions": [{"stage": i+1, "name": n, "description": d} for i,(n,d) in enumerate(STAGES)],
        "method": "日线/周线收盘价识别；周线取每周最后一个实际交易日。阶段3需候选谷底后至少20个交易日未创新低、近20日区间不扩大且20日均线走平或上行；阶段6需周线多头结构并突破此前26周最高收盘。",
        "caveat": "六阶段仅作市场状态识别，不改变正式仓位策略A；新增阶段规则需历史回放验收后再冻结。"
    }
