#!/usr/bin/env python3
"""Update ChiNext Composite Index (399006) daily OHLCV from Eastmoney.

Only the index itself is queried. Existing history is preserved; new rows are
appended only after a recent overlapping close passes a consistency check.
"""
from __future__ import annotations
import csv
import json
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

CSV_PATH = Path("real_data/01_指数数据/cyb_index_daily.csv")
API_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
FIELDS = "f51,f52,f53,f54,f55,f56,f57"

def fetch_bars():
    params = {
        "secid": "0.399006", "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": FIELDS, "klt": "101", "fqt": "0",
        "beg": "20100601", "end": "20500101", "lmt": "100000",
    }
    url = API_URL + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; ChiNextCycleMonitor/1.0)",
        "Referer": "https://quote.eastmoney.com/",
    })
    with urllib.request.urlopen(req, timeout=40) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if payload.get("rc") != 0 or not payload.get("data") or not payload["data"].get("klines"):
        raise RuntimeError("Eastmoney returned no valid 399006 daily K-line data")
    bars = {}
    for line in payload["data"]["klines"]:
        parts = line.split(",")
        if len(parts) < 7:
            continue
        day = date.fromisoformat(parts[0])
        bars[day] = {
            "date": day.isoformat(), "open": float(parts[1]),
            "high": float(parts[3]), "low": float(parts[4]),
            "close": float(parts[2]), "volume": float(parts[5]),
        }
    if len(bars) < 250:
        raise RuntimeError(f"Unexpectedly short history from Eastmoney: {len(bars)} rows")
    return bars

def main():
    if not CSV_PATH.exists():
        raise FileNotFoundError(CSV_PATH)
    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ["date", "open", "high", "low", "close", "volume"]:
            raise RuntimeError(f"Unexpected CSV schema: {reader.fieldnames}")
        existing = {date.fromisoformat(r["date"]): r for r in reader if r.get("date")}
    if not existing:
        raise RuntimeError("Existing index CSV is empty")
    remote = fetch_bars()
    old_latest = max(existing)
    common = sorted(set(existing).intersection(remote))
    recent_common = [d for d in common if d >= old_latest - timedelta(days=30)]
    if not recent_common:
        raise RuntimeError("No overlapping date within 30 calendar days; refusing to mix data sources")
    check_day = recent_common[-1]
    old_close = float(existing[check_day]["close"])
    new_close = remote[check_day]["close"]
    if abs(old_close - new_close) > 0.05:
        raise RuntimeError(f"Source mismatch on {check_day}: CSV={old_close}, Eastmoney={new_close}; no file changed")
    additions = [remote[d] for d in sorted(remote) if d > old_latest]
    if additions:
        with CSV_PATH.open("a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["date", "open", "high", "low", "close", "volume"])
            for row in additions:
                writer.writerow({k: (row[k] if k == "date" else (f"{row[k]:.3f}" if k != "volume" else f"{row[k]:.0f}")) for k in row})
    print(json.dumps({
        "symbol": "399006", "source": "Eastmoney daily index K-line",
        "old_latest_date": old_latest.isoformat(),
        "consistency_check_date": check_day.isoformat(),
        "consistency_check_close_csv": old_close,
        "consistency_check_close_source": new_close,
        "new_rows": len(additions),
        "new_latest_date": max(remote).isoformat(),
        "new_latest_close": remote[max(remote)]["close"],
        "status": "updated" if additions else "already_current",
    }, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()