#!/usr/bin/env python3
"""创业板指数周期监测器 V1.0

只使用收盘价和交易日期；规则按项目冻结版执行。
默认数据：real_data/01_指数数据/cyb_index_daily.csv
运行：python tools/cyb_cycle_monitor.py [CSV路径]
仅依赖 Python 标准库。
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
                d = date.fromisoformat(raw_date[:10])
                close = float(raw_close.replace(",", ""))
            except Exception as exc:
                raise ValueError(f"第{line_no}行日期或收盘价无效：{exc}") from exc
            if close <= 0:
                raise ValueError(f"第{line_no}行收盘价必须大于0")
            if d in by_date and by_date[d] != close:
                raise ValueError(f"日期重复且收盘价冲突：{d.isoformat()}")
            by_date[d] = close
    return sorted(by_date.items())


def run(rows):
    if not rows:
        raise ValueError("没有可用行情记录")

    state = "观察中"
    cycle_no = 0
    rebound_no = 0
    bottom = None
    bottom_date = None
    rebound_start = None
    rebound_high = None
    rebound_high_date = None
    pullback_low = None
    pullback_low_date = None
    recovery_date = None
    confirmation_date = None
    confirmed_high = None
    confirmed_high_date = None
    events = []

    closes = []
    dates = []

    for d, close in rows:
        ds = d.isoformat()
        closes.append(close)
        dates.append(ds)
        rolling_high = max(closes[-WINDOW:]) if len(closes) >= WINDOW else None

        if state == "观察中":
            if rolling_high is not None and close <= rolling_high * (1 - DRAWDOWN_TRIGGER):
                cycle_no += 1
                state = "深跌阶段"
                bottom, bottom_date = close, ds

        elif state == "深跌阶段":
            if close < bottom:
                bottom, bottom_date = close, ds
            if close >= bottom * (1 + REBOUND_TRIGGER):
                rebound_no += 1
                state = "超跌反弹"
                rebound_start = ds
                rebound_high, rebound_high_date = close, ds
                pullback_low = pullback_low_date = None
                recovery_date = confirmation_date = None

        elif state == "超跌反弹":
            if close > rebound_high:
                rebound_high, rebound_high_date = close, ds
            if close <= rebound_high * (1 - PULLBACK_TRIGGER):
                state = "回撤修复"
                pullback_low, pullback_low_date = close, ds
                recovery_date = None

        elif state == "回撤修复":
            if close < pullback_low:
                pullback_low, pullback_low_date = close, ds
                recovery_date = None
            recovery_level = pullback_low + (rebound_high - pullback_low) * RECOVERY_RATIO
            if recovery_date is None and close >= recovery_level:
                recovery_date = ds
            if close > rebound_high:
                state = "中期反转确认"
                confirmation_date = ds
                confirmed_high, confirmed_high_date = close, ds
                events.append({
                    "cycle": cycle_no, "rebound": rebound_no,
                    "bottom_date": bottom_date, "bottom_close": bottom,
                    "rebound_start": rebound_start,
                    "rebound_high_date": rebound_high_date,
                    "rebound_high": round(rebound_high, 3),
                    "pullback_low_date": pullback_low_date,
                    "pullback_low": round(pullback_low, 3),
                    "recovery_75_date": recovery_date,
                    "confirmation_date": confirmation_date,
                    "result": "正式确认",
                })

        elif state == "中期反转确认":
            if close > confirmed_high:
                confirmed_high, confirmed_high_date = close, ds
            if close <= confirmed_high * (1 - NEW_CYCLE_DRAWDOWN):
                events.append({
                    "cycle": cycle_no, "rebound": rebound_no,
                    "confirmation_date": confirmation_date,
                    "confirmed_high_date": confirmed_high_date,
                    "confirmed_high": round(confirmed_high, 3),
                    "result": "确认后回撤达到20%，启动新周期",
                })
                cycle_no += 1
                state = "深跌阶段"
                bottom, bottom_date = close, ds
                rebound_start = rebound_high = rebound_high_date = None
                pullback_low = pullback_low_date = None
                recovery_date = confirmation_date = None
                confirmed_high = confirmed_high_date = None

    last_date, last_close = rows[-1]
    result = {
        "version": "V1.0",
        "rule_status": "冻结规则；未加入额外指标或参数",
        "data": {
            "start_date": rows[0][0].isoformat(),
            "end_date": last_date.isoformat(),
            "trading_days": len(rows),
            "source_file": str(sys.argv[1]) if len(sys.argv) > 1 else "real_data/01_指数数据/cyb_index_daily.csv",
        },
        "current": {
            "state": state,
            "cycle_no": cycle_no,
            "rebound_no": rebound_no,
            "close": round(last_close, 3),
            "candidate_bottom": round(bottom, 3) if bottom is not None else None,
            "candidate_bottom_date": bottom_date,
            "rebound_start": rebound_start,
            "rebound_high": round(rebound_high, 3) if rebound_high is not None else None,
            "rebound_high_date": rebound_high_date,
            "pullback_low": round(pullback_low, 3) if pullback_low is not None else None,
            "pullback_low_date": pullback_low_date,
            "recovery_75_date": recovery_date,
            "confirmation_date": confirmation_date,
            "confirmed_high": round(confirmed_high, 3) if confirmed_high is not None else None,
            "confirmed_high_date": confirmed_high_date,
        },
        "event_log": events,
        "next_trigger": {
            "深跌阶段": "收盘价较候选谷底上涨20%，触发超跌反弹",
            "超跌反弹": "收盘价较反弹高点回撤10%，进入回撤修复",
            "回撤修复": "收盘价突破此前反弹高点，正式中期反转确认",
            "中期反转确认": "收盘价较确认后最高收盘价回撤20%，启动新一轮深跌",
            "观察中": "收盘价较此前252个交易日最高收盘价回撤20%，启动深跌",
        }.get(state, ""),
        "data_caveat": "本程序只处理输入CSV；不会自动联网补数。结果日期不晚于输入文件最后日期。",
    }
    return result


def main():
    default = Path("real_data/01_指数数据/cyb_index_daily.csv")
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else default
    output = run(load_rows(path))
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
