#!/usr/bin/env python3
"""Read-only audit of stored 2026 ChiNext sessions against the official SZSE calendar."""
import csv, json
from pathlib import Path
from cyb_trading_calendar import audit_missing_sessions

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"real_data/01_指数数据/cyb_index_daily.csv"

def main():
    with DATA.open(encoding="utf-8-sig",newline="") as f:
        rows=list(csv.DictReader(f))
    dates=[r["date"] for r in rows if r["date"].startswith("2026-")]
    if not dates:raise RuntimeError("No 2026 local daily observations")
    result=audit_missing_sessions(dates,"2025-12-31",max(dates))
    output={"audit_version":"cyb-historical-calendar-audit-v0.4",
        "instrument":"创业板指数 399006","year":2026,
        "observed_sessions":len(dates),"first_observed":min(dates),
        "last_observed":max(dates),"expected_sessions":len(result["expected_sessions"]),
        "missing_sessions":result["missing_sessions"],
        "unexpected_weekday_rows":result["unexpected_weekday_rows"],
        "calendar_source":"SZSE official 2026 closure notice",
        "local_file_write_performed":False,
        "status":"PASS" if not result["missing_sessions"] and not result["unexpected_weekday_rows"] else "GAP_OR_UNEXPECTED_DATE"}
    print(json.dumps(output,ensure_ascii=False,indent=2))
    if output["status"]!="PASS":raise SystemExit(2)

if __name__=="__main__":main()
