#!/usr/bin/env python3
"""创业板指数周期监测器 V1.0

只使用创业板指数日线收盘价。规则冻结：
252交易日滚动高点回撤20%进入深跌；候选谷底反弹20%进入超跌反弹；
从反弹高点回撤10%进入回撤修复；回撤低点创新低则清除75%恢复信号；
突破原反弹高点正式确认；确认后最高收盘回撤20%启动新周期。
"""
from __future__ import annotations
import csv
import json
import sys
from datetime import date
from pathlib import Path

WINDOW = 252
DRAWDOWN_TRIGGER = 0.20
REBOUND_TRIGGER = 0.20
PULLBACK_TRIGGER = 0.10
RECOVERY_RATIO = 0.75
NEW_CYCLE_DRAWDOWN = 0.20
DEFAULT_CSV = Path("real_data/01_指数数据/cyb_index_daily.csv")


def load_rows(path: Path):
    by_date = {}
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or not {"date", "close"}.issubset(reader.fieldnames):
            raise ValueError("CSV必须包含 date、close 字段")
        for line_no, row in enumerate(reader, start=2):
            raw_date = (row.get("date") or "").strip()
            raw_close = (row.get("close") or "").strip()
            if not raw_date or not raw_close:
                continue
            try:
                day = date.fromisoformat(raw_date[:10])
                close = float(raw_close.replace(",", ""))
            except Exception as exc:
                raise ValueError(f"第{line_no}行日期或收盘价无效：{exc}") from exc
            if close <= 0:
                raise ValueError(f"第{line_no}行收盘价必须大于0")
            if day in by_date and by_date[day] != close:
                raise ValueError(f"日期重复且收盘价冲突：{day.isoformat()}")
            by_date[day] = close
    rows = sorted(by_date.items())
    if len(rows) < WINDOW:
        raise ValueError(f"至少需要{WINDOW}条交易日数据，当前只有{len(rows)}条")
    return rows


def run(rows, include_history=False):
    if not rows:
        raise ValueError("没有可用行情记录")

    state = "正常观察"
    cycle_no = 0
    rebound_no = 0
    trough = trough_date = None
    rebound_start = rebound_start_price = None
    rebound_peak = rebound_peak_date = None
    pullback_low = pullback_low_date = None
    recovery75_date = None
    confirmed_date = None
    post_high = post_high_date = None
    events = []
    closes = []
    daily_history = []

    def record_history(day, close):
        if not include_history:
            return
        rebound_progress = None
        if state == "深跌跟踪" and trough is not None:
            rebound_progress = max(0.0, min(100.0, ((close / trough - 1) / REBOUND_TRIGGER) * 100))
        drawdown = None
        if state == "确认后跟踪" and post_high is not None:
            drawdown = max(0.0, (1 - close / post_high) * 100)
        daily_history.append({
            "date": day,
            "close": round(close, 3),
            "state": state,
            "candidate_trough_close": round(trough, 3) if trough is not None else None,
            "rebound_progress_pct": round(rebound_progress, 4) if rebound_progress is not None else None,
            "post_confirmation_drawdown_pct": round(drawdown, 4) if drawdown is not None else None,
        })

    def failed(day, reason):
        events.append({
            "cycle": cycle_no,
            "rebound": rebound_no,
            "trough_date": trough_date,
            "trough_close": round(trough, 3),
            "rebound_start": rebound_start,
            "rebound_start_close": round(rebound_start_price, 3),
            "pullback_low_date": pullback_low_date,
            "pullback_low": round(pullback_low, 3) if pullback_low is not None else None,
            "recovery75_date": recovery75_date,
            "rebound_peak_date": rebound_peak_date,
            "rebound_peak": round(rebound_peak, 3) if rebound_peak is not None else None,
            "max_rebound_pct": round((rebound_peak / trough - 1) * 100, 2) if rebound_peak is not None and trough else None,
            "result": reason,
            "end_date": day,
        })

    for index, (day_obj, close) in enumerate(rows):
        day = day_obj.isoformat()
        closes.append(close)

        if state == "正常观察":
            if len(closes) >= WINDOW:
                rolling_high = max(closes[-WINDOW:])
                if close <= rolling_high * (1 - DRAWDOWN_TRIGGER):
                    cycle_no += 1
                    state = "深跌跟踪"
                    trough, trough_date = close, day

        elif state == "深跌跟踪":
            if close < trough:
                trough, trough_date = close, day
            if close >= trough * (1 + REBOUND_TRIGGER):
                rebound_no += 1
                state = "超跌反弹"
                rebound_start, rebound_start_price = day, close
                rebound_peak, rebound_peak_date = close, day
                pullback_low = pullback_low_date = recovery75_date = None

        elif state == "超跌反弹":
            if close < trough:
                failed(day, "候选谷底被跌破")
                state = "深跌跟踪"
                trough, trough_date = close, day
                rebound_start = rebound_start_price = None
                rebound_peak = rebound_peak_date = None
                pullback_low = pullback_low_date = recovery75_date = None
                record_history(day, close)
                continue
            if close > rebound_peak:
                rebound_peak, rebound_peak_date = close, day
            if close <= rebound_peak * (1 - PULLBACK_TRIGGER):
                state = "回撤修复"
                pullback_low, pullback_low_date = close, day
                recovery75_date = None

        elif state == "回撤修复":
            if close < trough:
                failed(day, "候选谷底被跌破")
                state = "深跌跟踪"
                trough, trough_date = close, day
                rebound_start = rebound_start_price = None
                rebound_peak = rebound_peak_date = None
                pullback_low = pullback_low_date = recovery75_date = None
                record_history(day, close)
                continue

            if close < pullback_low:
                pullback_low, pullback_low_date = close, day
                recovery75_date = None

            recovery_line = pullback_low + RECOVERY_RATIO * (rebound_peak - pullback_low)
            if recovery75_date is None and close >= recovery_line:
                recovery75_date = day

            if close > rebound_peak:
                events.append({
                    "cycle": cycle_no,
                    "rebound": rebound_no,
                    "trough_date": trough_date,
                    "trough_close": round(trough, 3),
                    "rebound_start": rebound_start,
                    "rebound_start_close": round(rebound_start_price, 3),
                    "rebound_peak_date": rebound_peak_date,
                    "rebound_peak": round(rebound_peak, 3),
                    "max_rebound_pct": round((rebound_peak / trough - 1) * 100, 2),
                    "pullback_low_date": pullback_low_date,
                    "pullback_low": round(pullback_low, 3),
                    "recovery75_date": recovery75_date,
                    "confirmation_date": day,
                    "result": "正式确认",
                })
                state = "确认后跟踪"
                confirmed_date = day
                post_high, post_high_date = close, day
                trough = trough_date = None
                rebound_start = rebound_start_price = None
                rebound_peak = rebound_peak_date = None
                pullback_low = pullback_low_date = recovery75_date = None

        elif state == "确认后跟踪":
            if close > post_high:
                post_high, post_high_date = close, day
            if close <= post_high * (1 - NEW_CYCLE_DRAWDOWN):
                state = "深跌跟踪"
                trough, trough_date = close, day
                rebound_start = rebound_start_price = None
                rebound_peak = rebound_peak_date = None
                pullback_low = pullback_low_date = recovery75_date = None
                confirmed_date = None
                post_high = post_high_date = None
                cycle_no += 1

        record_history(day, close)

    last_day, last_close = rows[-1]
    result = {
        "version": "V1.0",
        "data_start": rows[0][0].isoformat(),
        "data_end": last_day.isoformat(),
        "trading_days": len(rows),
        "latest_close": round(last_close, 3),
        "state": state,
        "cycle_no": cycle_no,
        "rebound_no": rebound_no,
        "current": {
            "candidate_trough": {"date": trough_date, "close": round(trough, 3)} if trough is not None else None,
            "rebound_start": {"date": rebound_start, "close": round(rebound_start_price, 3)} if rebound_start else None,
            "rebound_peak": {"date": rebound_peak_date, "close": round(rebound_peak, 3)} if rebound_peak is not None else None,
            "pullback_low": {"date": pullback_low_date, "close": round(pullback_low, 3)} if pullback_low is not None else None,
            "recovery75_date": recovery75_date,
            "confirmation_date": confirmed_date,
            "post_confirmation_high": {"date": post_high_date, "close": round(post_high, 3)} if post_high is not None else None,
        },
        "event_count": len(events),
        "confirmed_count": sum(e["result"] == "正式确认" for e in events),
        "failed_count": sum(e["result"] == "候选谷底被跌破" for e in events),
        "recovery75_count": sum(bool(e.get("recovery75_date")) for e in events),
        "events": events,
        "next_trigger": {
            "正常观察": "收盘价较最近252个交易日最高收盘价回撤20%",
            "深跌跟踪": "收盘价较候选谷底上涨20%",
            "超跌反弹": "收盘价较反弹最高收盘价回撤10%",
            "回撤修复": "突破原反弹高点正式确认；75%恢复仅作观察",
            "确认后跟踪": "收盘价较确认后最高收盘价回撤20%",
        }[state],
        "data_note": "仅使用输入CSV中的创业板指数日线收盘价；不使用成分股数据，不预测指数点位，不自动补齐缺失交易日。",
    }
    if include_history:
        result["daily_history"] = daily_history
    return result


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV
    rows = load_rows(path)\n    result = run(rows)\n    from cyb_six_stage import identify_six_stage\n    result["six_stage"] = identify_six_stage(rows, result)\n    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
