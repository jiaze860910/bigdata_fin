#!/usr/bin/env python3
"""Daily read-only live refresh for ChiNext historical statistics; never forecasts."""
from __future__ import annotations
import argparse,csv,hashlib,json,sys
from datetime import datetime,timezone,timedelta,date\nfrom zoneinfo import ZoneInfo
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import cyb_live_provider_observation as providers
import cyb_incremental_week_acceptance as inc
import cyb_trading_calendar as calendar
import cyb_unified_generation_pipeline as gen
import cyb_cycle_empirical_statistics_v0_1 as hist

DAILY=ROOT/"real_data/01_指数数据/cyb_index_daily.csv"

def write_csv(path,rows):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    if not rows: raise ValueError("refusing to write empty output: "+str(path))
    with p.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),extrasaction="ignore");w.writeheader();w.writerows(rows)

def read_csv(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

def write_json(path,obj):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def run(out_dir):
    observed=datetime.now(timezone.utc).isoformat()
    previous=read_csv(DAILY);gen.validate_daily(previous)
    audit={"observed_at_utc":observed,"instrument":"创业板指数399006",
           "mode":"READ_ONLY_DUAL_PROVIDER_LIVE_REFRESH","tracked_data_write_performed":False,
           "forecasting_performed":False}
    out=Path(out_dir);out.mkdir(parents=True,exist_ok=True)
    tencent,tmeta=providers.tencent()
    eastmoney,emeta=providers.eastmoney()
    cross=providers.compare(tencent,eastmoney)
    latest=max(tencent)
    latest_east=max(eastmoney)
    if latest!=latest_east: raise ValueError("provider latest dates differ")
    if not cross["recent_close_match"]:
        raise ValueError("dual-provider recent 30-session close comparison failed")
    provider_rows=inc.normalize_provider_bars(tencent)
    window_audit=inc.validate_provider_window(previous,provider_rows)
    merged=inc.merge_provider_with_baseline(previous,provider_rows)
    # Verify every overlapping OHLC value before accepting a refreshed snapshot.
    old_by_date={r["date"]:r for r in previous}
    new_by_date={r["date"]:r for r in merged}
    revised=[]
    for d in sorted(set(old_by_date)&set(new_by_date)):
        for key in ("open","high","low","close"):
            if abs(float(old_by_date[d][key])-float(new_by_date[d][key]))>0.011:
                revised.append({"date":d,"field":key,"baseline":old_by_date[d][key],"provider":new_by_date[d][key]})
                break
    if revised:
        raise ValueError("historical OHLC revisions exceed 0.01-point tolerance: "+json.dumps(revised[:20],ensure_ascii=False))
    cal=calendar.load_calendar()
    gaps=calendar.audit_missing_sessions([r["date"] for r in merged],previous[-1]["date"],latest,cal)
    if gaps["missing_sessions"] or gaps["unexpected_weekday_rows"]:
        raise ValueError("exchange-calendar session audit failed: "+json.dumps(gaps,ensure_ascii=False))
    appended=sorted(set(new_by_date)-set(old_by_date))
    delta={"status":"UPDATED" if appended else "NO_NEW_SESSION_IDEMPOTENT_REFRESH",
           "appended_dates":appended,"baseline_latest_date":previous[-1]["date"],
           "latest_provider_date":latest,"historical_ohlc_revision_count":0,
           "provider_window_audit":window_audit}
    weekly_all=gen.build_weekly(merged)
    latest_day=__import__("datetime").date.fromisoformat(latest)
    monday=latest_day-timedelta(days=latest_day.weekday())
    friday=monday+timedelta(days=4)
    expected_week_sessions=calendar.sessions_between(monday-timedelta(days=1),friday,cal)
    observed_dates={r["date"] for r in merged}
    week_complete=bool(expected_week_sessions) and all(d in observed_dates for d in expected_week_sessions)
    weekly=weekly_all if week_complete else weekly_all[:-1]
    if not weekly: raise ValueError("no completed weekly bar available for historical statistics")
    features=gen.build_features(weekly)
    gen.validate_aligned((weekly,"period"),(features,"date"))
    phase_rows=hist.build_phase_rows(weekly)
    statistics=hist.summarize(phase_rows)
    latest_bar=weekly[-1];latest_feature=features[-1]
    closes=[float(x["close"]) for x in weekly]
    current_week_bar=weekly_all[-1]
    peak=max(closes[-104:])
    current={
      "instrument":"创业板指数399006","latest_daily_date":latest,
      "latest_daily_close":float(tencent[latest]["close"]),
      "latest_complete_week":latest_bar["period"],"week_end":latest_bar["end"],
      "weekly_close":float(latest_bar["close"]),
      "drawdown_104w_pct":round((closes[-1]/peak-1)*100,4),
      "close_vs_ema20_pct":float(latest_feature["close_vs_ema20_pct"]),
      "close_vs_ema40_pct":float(latest_feature["close_vs_ema40_pct"]),
      "close_vs_ema120_pct":float(latest_feature["close_vs_ema120_pct"]),
      "close_vs_ema200_pct":float(latest_feature["close_vs_ema200_pct"]),
      "ema20_slope_4w_pct":float(latest_feature["ema20_slope_4w"]),
      "ema40_slope_8w_pct":float(latest_feature["ema40_slope_8w"]),
      "ema60_slope_13w_pct":float(latest_feature["ema60_slope_13w"]),
      "rsi14":float(latest_feature["rsi14"]) if latest_feature["rsi14"] else None,
      "macd_hist":float(latest_feature["macd_hist"]),
      "boll_position":float(latest_feature["boll_position"]) if latest_feature["boll_position"] else None,
      "historical_phase_statistics":statistics["phase_statistics"],
      "historical_phase_sample_counts":statistics["phase_sample_counts"],
      "historical_duration_frequencies":statistics["historical_duration_frequencies"],
      "historical_extreme_frequencies":statistics["historical_extreme_frequencies"],
      "interpretation_boundary":"Current observations and historical sample descriptions only; no future forecast or future probability."
    }
    audit.update({
      "status":"PASS_LIVE_DUAL_SOURCE_REFRESH_READ_ONLY",
      "providers":{"tencent":{"latest_date":latest,"latest_close":tencent[latest]["close"],"rows":len(tencent),"request":tmeta},
                   "eastmoney":{"latest_date":latest_east,"latest_close":eastmoney[latest_east]["close"],"rows":len(eastmoney),"request":emeta}},
      "cross_source_recent_30_sessions":cross,"increment_audit":delta,
      "exchange_calendar_audit":gaps,
      "daily_rows":len(merged),"daily_range":[merged[0]["date"],merged[-1]["date"]],
      "weekly_rows":len(weekly_all),"weekly_range":[weekly_all[0]["period"],weekly_all[-1]["period"]],
      "completed_week_rows":len(weekly),"latest_week_complete":week_complete,
      "historical_phase_rows":len(phase_rows),"historical_statistics_status":statistics["status"],
      "tracked_data_write_performed":False,"forecasting_performed":False
    })
    write_csv(out/"merged_daily.csv",merged)
    write_csv(out/"weekly.csv",weekly_all)
    write_csv(out/"weekly_features.csv",features)
    write_csv(out/"historical_phase_statistics.csv",phase_rows)
    write_json(out/"current_market_snapshot.json",current)
    write_json(out/"live_refresh_audit.json",audit)
    return audit

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out-dir",required=True)
    a=p.parse_args()
    try:
        result=run(a.out_dir)
    except Exception as exc:
        print(json.dumps({"status":"FAILED_CLOSED","reason":f"{type(exc).__name__}: {exc}",
          "tracked_data_write_performed":False,"forecasting_performed":False},ensure_ascii=False,indent=2))
        raise
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
