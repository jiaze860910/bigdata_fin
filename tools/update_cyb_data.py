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
    # Tencent daily index K-line; same 399006 index, no constituent-stock data.
    # Request the recent calendar year and retain strict overlap validation below.
    import time
    import random
    symbol = "sz399006"
    url = "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get"
    params = {
        "_var": "kline_dayqfq",
        "param": f"{symbol},day,2010-01-01,{date.today().year + 1}-12-31,640,qfq",
        "r": str(random.random()),
    }
    request_url = url + "?" + urllib.parse.urlencode(params)
    last_error = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(request_url, headers={
                "User-Agent": "Mozilla/5.0 (compatible; ChiNextCycleMonitor/1.0)",
                "Referer": "https://gu.qq.com/",
            })
            with urllib.request.urlopen(req, timeout=40) as response:
                body = response.read().decode("utf-8")
            payload_text = body[body.find("={") + 1:] if "={" in body else body
            payload = json.loads(payload_text)
            data = payload.get("data", {}).get(symbol, {})
            rows = data.get("day") or data.get("qfqday") or []
            if not rows:
                raise RuntimeError("Tencent returned no 399006 daily K-line rows")
            bars = {}
            for row in rows:
                if len(row) < 6:
                    continue
                day = date.fromisoformat(row[0])
                bars[day] = {
                    "date": day.isoformat(), "open": float(row[1]),
                    "close": float(row[2]), "high": float(row[3]),
                    "low": float(row[4]), "volume": float(row[5]),
                }
            if len(bars) < 250:
                raise RuntimeError(f"Unexpectedly short Tencent history: {len(bars)} rows")
            return bars
        except Exception as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Tencent 399006 daily data failed after 3 attempts: {last_error}")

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
        "symbol": "399006", "source": "Tencent daily index K-line",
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