#!/usr/bin/env python3
"""Exchange-sourced SZSE trading calendar. Unsupported years fail closed."""
from __future__ import annotations
import json
from datetime import date, timedelta
from pathlib import Path

CALENDAR_PATH=Path(__file__).resolve().parents[1]/"data/reference/szse_trading_calendar_2026_2027.json"

def load_calendar(path=CALENDAR_PATH):
    payload=json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("market")!="SZSE":raise ValueError("unexpected exchange calendar")
    return payload

def is_session(day, calendar=None):
    day=date.fromisoformat(day) if isinstance(day,str) else day
    calendar=calendar or load_calendar()
    closed=calendar.get("closed_weekdays",{}).get(str(day.year))
    if closed is None:raise NotImplementedError(f"no verified SZSE calendar for {day.year}")
    return day.weekday()<5 and day.isoformat() not in set(closed)

def sessions_between(start_exclusive, end_inclusive, calendar=None):
    start=date.fromisoformat(start_exclusive) if isinstance(start_exclusive,str) else start_exclusive
    end=date.fromisoformat(end_inclusive) if isinstance(end_inclusive,str) else end_inclusive
    if end<start:raise ValueError("end precedes start")
    calendar=calendar or load_calendar()
    out=[];day=start+timedelta(days=1)
    while day<=end:
        if day.year not in {int(y) for y in calendar.get("closed_weekdays",{})} and day.weekday()<5:
            raise NotImplementedError(f"no verified SZSE calendar for {day.year}")
        if is_session(day,calendar):out.append(day.isoformat())
        day+=timedelta(days=1)
    return out

def audit_missing_sessions(observed_dates, start_exclusive, end_inclusive, calendar=None):
    expected=sessions_between(start_exclusive,end_inclusive,calendar)
    observed=set(observed_dates)
    return {"expected_sessions":expected,
            "missing_sessions":[d for d in expected if d not in observed],
            "unexpected_weekday_rows":[d for d in observed if not is_session(d,calendar)]}
