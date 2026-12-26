#!/usr/bin/env python3
"""Update ChiNext Composite Index (399006) daily OHLCV from Tencent/Eastmoney.

Both sources provide unadjusted daily bars. Tencent is primary; Eastmoney is
queried only when Tencent is behind the current date. Existing history is
preserved, and recent overlapping closes must match before any append.
"""
from __future__ import annotations

import csv
import json
import random
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path


CSV_PATH = Path("real_data/01_指数数据/cyb_index_daily.csv")
SYMBOL = "sz399006"
SOURCE = "Tencent 399006 unadjusted daily index K-line (volume normalized to shares)"
BACKUP_SOURCE = "Eastmoney 399006 unadjusted daily index K-line (volume normalized to shares)"
OVERLAP_DAYS = 30
CLOSE_TOLERANCE = 0.05
VOLUME_RAW_TO_SHARES = 100
VOLUME_UNIT = "shares"
FIELDS = ["date", "open", "high", "low", "close", "volume"]
CHINA_TZ = ZoneInfo("Asia/Shanghai")


def china_today():
    """Return the current calendar date in the China A-share market timezone."""
    return datetime.now(CHINA_TZ).date()


def expected_data_cutoff_date(china_now: datetime) -> date:
    """Latest session date that should have a completed close at this China time.

    Before 18:00 China time, today's A-share close is not yet expected. This
    also makes delayed overnight Actions runs correctly validate the previous
    completed session instead of treating the not-yet-open current day as stale.
    """
    if china_now.hour < 18:
        return china_now.date() - timedelta(days=1)
    return china_now.date()


def normalize_provider_volume_to_shares(raw_volume):
    """Tencent/Eastmoney index K-line volume is returned in lots (100 shares)."""
    return float(raw_volume) * VOLUME_RAW_TO_SHARES


def fetch_tencent_bars():
    url = "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get"
    params = {
        "_var": "kline_day",
        "param": f"{SYMBOL},day,2010-01-01,{china_today().year + 1}-12-31,640,day",
        "r": str(random.random()),
    }
    request_url = url + "?" + urllib.parse.urlencode(params)
    last_error = None

    for attempt in range(3):
        try:
            req = urllib.request.Request(
                request_url,
                headers={
                    "User-Agent": "Mozilla/5.0 (compatible; ChiNextCycleMonitor/1.0)",
                    "Referer": "https://gu.qq.com/",
                },
            )
            with urllib.request.urlopen(req, timeout=40) as response:
                body = response.read().decode("utf-8")

            payload_text = body[body.find("={") + 1:] if "={" in body else body
            payload = json.loads(payload_text)
            data = payload.get("data", {}).get(SYMBOL, {})
            # Explicitly prefer unadjusted daily bars; do not fall back to qfq/hfq.
            rows = data.get("day") or []
            if not rows:
                raise RuntimeError("Tencent returned no unadjusted 399006 daily bars")

            bars = {}
            for row in rows:
                if len(row) < 6:
                    continue
                day = date.fromisoformat(row[0])
                bars[day] = {
                    "date": day.isoformat(),
                    "open": float(row[1]),
                    "close": float(row[2]),
                    "high": float(row[3]),
                    "low": float(row[4]),
                    "volume": normalize_provider_volume_to_shares(row[5]),
                }

            if len(bars) < 250:
                raise RuntimeError(f"Unexpectedly short Tencent history: {len(bars)} rows")
            return bars

        except Exception as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(2 ** attempt)

    raise RuntimeError(f"Tencent 399006 unadjusted daily data failed after 3 attempts: {last_error}")


def parse_eastmoney_bars(payload):
    """Parse Eastmoney historical daily K-lines with fqt=0 (unadjusted)."""
    data = payload.get("data") or {}
    rows = data.get("klines") or []
    if not rows:
        raise RuntimeError("Eastmoney returned no 399006 daily K-lines")
    bars = {}
    for row in rows:
        fields = row.split(",")
        if len(fields) < 6:
            continue
        day = date.fromisoformat(fields[0])
        bars[day] = {
            "date": day.isoformat(),
            "open": float(fields[1]),
            "close": float(fields[2]),
            "high": float(fields[3]),
            "low": float(fields[4]),
            "volume": normalize_provider_volume_to_shares(fields[5]),
        }
    if len(bars) < 250:
        raise RuntimeError(f"Unexpectedly short Eastmoney history: {len(bars)} rows")
    return bars


def fetch_eastmoney_bars():
    """Fetch unadjusted daily index bars from Eastmoney as a guarded fallback."""
    url = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
    params = {
        "secid": "0.399006",
        "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": "f51,f52,f53,f54,f55,f56,f57",
        "klt": "101",
        "fqt": "0",
        "beg": "20100101",
        "end": f"{china_today().year + 1}1231",
    }
    request_url = url + "?" + urllib.parse.urlencode(params)
    last_error = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                request_url,
                headers={
                    "User-Agent": "Mozilla/5.0 (compatible; ChiNextCycleMonitor/1.0)",
                    "Referer": "https://quote.eastmoney.com/",
                    "Accept": "application/json,text/plain,*/*",
                },
            )
            with urllib.request.urlopen(req, timeout=40) as response:
                payload = json.loads(response.read().decode("utf-8"))
            return parse_eastmoney_bars(payload)
        except Exception as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Eastmoney 399006 unadjusted daily data failed after 3 attempts: {last_error}")


def select_latest_source(primary_bars, backup_fetcher, today=None):
    """Prefer Tencent; use Eastmoney only when it provides a newer bar."""
    today = today or date.today()
    source_bars = primary_bars
    source_name = SOURCE
    if max(primary_bars) < today:
        try:
            backup_bars = backup_fetcher()
            if backup_bars and max(backup_bars) > max(primary_bars):
                source_bars = backup_bars
                source_name = BACKUP_SOURCE
        except Exception:
            # Preserve primary data; downstream freshness audit reports any gap.
            pass
    return source_bars, source_name


def expected_cn_trading_weekdays(start_exclusive: date, end_inclusive: date):
    """Weekdays excluding holidays using the supported statutory calendar.

    chinese-calendar currently publishes complete holiday/workday adjustments
    only through 2025. Never extrapolate an unverified future calendar.
    """
    from chinese_calendar import is_workday

    # Official SSE/SZSE 2026 closure schedule (公告〔2025〕45号).
    # Exchange weekends are always closed, including adjusted work weekends.
    closures_2026 = [
        (date(2026, 1, 1), date(2026, 1, 3)),
        (date(2026, 2, 15), date(2026, 2, 23)),
        (date(2026, 4, 4), date(2026, 4, 6)),
        (date(2026, 5, 1), date(2026, 5, 5)),
        (date(2026, 6, 19), date(2026, 6, 21)),
        (date(2026, 9, 25), date(2026, 9, 27)),
        (date(2026, 10, 1), date(2026, 10, 7)),
    ]

    days = []
    current = start_exclusive + timedelta(days=1)
    while current <= end_inclusive:
        if current.weekday() < 5:
            if current.year == 2026:
                closed = any(start <= current <= end for start, end in closures_2026)
                if not closed:
                    days.append(current)
            else:
                # Historical supported years come from chinese-calendar.
                # Unsupported future years raise; caller marks calendar unknown.
                if is_workday(current):
                    days.append(current)
        current += timedelta(days=1)
    return days


def filter_completed_session_bars(bars, cutoff_date: date):
    """Discard the current A-share session until the official close-data cutoff."""
    return {day: row for day, row in bars.items() if day <= cutoff_date}


def exclude_unconfirmed_local_rows(existing, cutoff_date: date):
    """Remove local rows newer than the latest session that should be finalized."""
    kept = {day: row for day, row in existing.items() if day <= cutoff_date}
    removed = sorted(day for day in existing if day > cutoff_date)
    return kept, removed


def classify_update_status(new_rows: int, missing_expected_sessions: int | None) -> str:
    """Separate a no-op update from a genuinely fresh dataset."""
    if new_rows > 0:
        return "updated"
    if missing_expected_sessions is None:
        return "calendar_unavailable"
    if missing_expected_sessions > 0:
        return "stale_no_new_rows"
    return "already_current"


def main():
    if not CSV_PATH.exists():
        raise FileNotFoundError(CSV_PATH)

    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise RuntimeError(f"Unexpected CSV schema: {reader.fieldnames}")
        existing = {
            date.fromisoformat(row["date"]): row
            for row in reader
            if row.get("date")
        }

    if not existing:
        raise RuntimeError("Existing index CSV is empty")

    china_now = datetime.now(CHINA_TZ)
    expected_through = expected_data_cutoff_date(china_now)
    # Tencent/Eastmoney may expose an in-progress daily candle before the
    # official post-close data window. Never compare or persist that partial bar.
    primary = fetch_tencent_bars()
    remote, source_used = select_latest_source(primary, fetch_eastmoney_bars, today=expected_through)
    remote = filter_completed_session_bars(remote, expected_through)
    if not remote:
        raise RuntimeError(
            f"No completed 399006 daily bars available through cutoff {expected_through.isoformat()}"
        )
    existing, provisional_local_rows_removed = exclude_unconfirmed_local_rows(existing, expected_through)
    if not existing:
        raise RuntimeError("No finalized local index history remains after excluding unconfirmed sessions")
    old_latest = max(existing)
    remote_latest = max(remote)
    if remote_latest < old_latest:
        raise RuntimeError(
            f"Remote data is stale: latest source session {remote_latest.isoformat()} "
            f"is older than local latest session {old_latest.isoformat()}; "
            "refusing to report already_current or publish stale data"
        )

    overlap_start = old_latest - timedelta(days=OVERLAP_DAYS)
    common_recent = sorted(
        day for day in set(existing).intersection(remote)
        if day >= overlap_start
    )
    if not common_recent:
        raise RuntimeError(
            f"No overlapping session in latest {OVERLAP_DAYS} calendar days; "
            "refusing to mix data sources"
        )

    mismatches = []
    max_abs_diff = 0.0
    for day in common_recent:
        old_close = float(existing[day]["close"])
        new_close = remote[day]["close"]
        diff = abs(old_close - new_close)
        max_abs_diff = max(max_abs_diff, diff)
        if diff > CLOSE_TOLERANCE:
            mismatches.append({
                "date": day.isoformat(),
                "csv_close": old_close,
                "source_close": new_close,
                "absolute_difference": round(diff, 6),
            })

    if mismatches:
        raise RuntimeError(
            "Recent overlap validation failed; no file changed. "
            + json.dumps(mismatches[:10], ensure_ascii=False)
        )

    additions = [remote[day] for day in sorted(remote) if day > old_latest]
    # Rewrite only after overlap checks pass; this also removes any previously
    # persisted partial candle for the still-open current trading session.
    merged = dict(existing)
    merged.update({date.fromisoformat(row["date"]): row for row in additions})
    with CSV_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for day in sorted(merged):
            row = merged[day]
            writer.writerow({
                key: (
                    row[key] if key == "date"
                    else f"{float(row[key]):.0f}" if key == "volume"
                    else f"{float(row[key]):.3f}"
                )
                for key in FIELDS
            })

    latest_remote_day = max(remote)
    try:
        expected_sessions = expected_cn_trading_weekdays(latest_remote_day, expected_through)
        missing_expected_sessions = len(expected_sessions)
        freshness_status = "stale" if missing_expected_sessions else "current"
        calendar_status = "available"
    except NotImplementedError:
        expected_sessions = []
        missing_expected_sessions = None
        freshness_status = "calendar_unavailable"
        calendar_status = "unsupported_date_range"
    print(json.dumps({
        "symbol": "399006",
        "source": source_used,
        "price_basis": "unadjusted_index_daily",
        "volume_unit": VOLUME_UNIT,
        "raw_provider_volume_unit": "lots_of_100_shares",
        "raw_volume_to_shares_multiplier": VOLUME_RAW_TO_SHARES,
        "old_latest_date": old_latest.isoformat(),
        "overlap_start": overlap_start.isoformat(),
        "overlap_sessions_checked": len(common_recent),
        "max_overlap_close_difference": round(max_abs_diff, 6),
        "close_tolerance": CLOSE_TOLERANCE,
        "new_rows": len(additions),
        "provisional_local_rows_removed": [d.isoformat() for d in provisional_local_rows_removed],
        "completed_session_cutoff": expected_through.isoformat(),
        "new_latest_date": latest_remote_day.isoformat(),
        "new_latest_close": remote[latest_remote_day]["close"],
        "calendar_status": calendar_status,
        "expected_sessions_since_latest": missing_expected_sessions,
        "missing_expected_session_dates": [d.isoformat() for d in expected_sessions],
        "freshness_status": freshness_status,
        "status": classify_update_status(len(additions), missing_expected_sessions),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
