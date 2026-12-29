#!/usr/bin/env python3
"""Rebuild weekly OHLCV from frozen daily CSV and compare without writing outputs."""
import csv,json,math
from collections import defaultdict
from datetime import date,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DAILY=ROOT/"real_data/01_指数数据/cyb_index_daily.csv"
WEEKLY=ROOT/"data/warning_system_v1/cyb_weekly_ohlcv.csv"

def load(path):
    with path.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

def main():
    daily=load(DAILY); observed=load(WEEKLY)
    groups=defaultdict(list)
    for row in daily:
        d=date.fromisoformat(row["date"])
        monday=d-timedelta(days=d.weekday())
        groups[monday.isoformat()].append(row)
    rebuilt=[]
    for period,items in sorted(groups.items()):
        items=sorted(items,key=lambda r:r["date"])
        rebuilt.append({
          "period":period,"start":items[0]["date"],"end":items[-1]["date"],
          "open":float(items[0]["open"]),
          "high":max(float(x["high"]) for x in items),
          "low":min(float(x["low"]) for x in items),
          "close":float(items[-1]["close"]),
          "volume":sum(float(x["volume"]) for x in items),
          "trading_days":len(items),
        })
    errors=[]
    if len(rebuilt)!=len(observed):
        errors.append({"field":"row_count","expected":len(rebuilt),"actual":len(observed)})
    for i,(a,b) in enumerate(zip(rebuilt,observed)):
        for field in ("period","start","end","trading_days"):
            actual=str(b[field])
            expected=str(a[field])
            if actual!=expected:errors.append({"row":i,"period":a["period"],"field":field,"expected":expected,"actual":actual})
        for field in ("open","high","low","close","volume"):
            x=float(a[field]);y=float(b[field])
            tol=0.001 if field!="volume" else 0.5
            if not math.isclose(x,y,rel_tol=0,abs_tol=tol):
                errors.append({"row":i,"period":a["period"],"field":field,"expected":x,"actual":y,"difference":y-x})
    report={
      "status":"PASS" if not errors else "FAIL",
      "daily_rows":len(daily),"rebuilt_weekly_rows":len(rebuilt),"stored_weekly_rows":len(observed),
      "daily_range":[daily[0]["date"],daily[-1]["date"]],
      "weekly_range":[rebuilt[0]["period"],rebuilt[-1]["period"]],
      "fields_checked":["period","start","end","open","high","low","close","volume","trading_days"],
      "mismatch_count":len(errors),"mismatch_examples":errors[:20],
      "write_performed":False,
      "method":"Monday-based calendar weeks; first open, max high, min low, last close, summed daily volume and trading-day count."
    }
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if errors:raise SystemExit(1)

if __name__=="__main__":main()
