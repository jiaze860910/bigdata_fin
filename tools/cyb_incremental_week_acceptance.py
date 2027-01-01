#!/usr/bin/env python3
"""V0.5 real-week incremental acceptance; all writes stay in a temporary directory."""
from __future__ import annotations
import argparse,csv,hashlib,json,sys,tempfile,shutil,io,contextlib
from pathlib import Path
from datetime import date,datetime,timezone,timedelta
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import cyb_live_provider_observation as providers
import cyb_trading_calendar as calendar
import cyb_unified_generation_pipeline as gen
import cyb_online_causal_observation_update as updater
import cyb_data_availability_audit as availability

DAILY=ROOT/"real_data/01_指数数据/cyb_index_daily.csv"
DATA=ROOT/"data/warning_system_v1"

def read_csv(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

def write_csv(path,rows,fields=None):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if fields is None:fields=list(rows[0]) if rows else []
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader();w.writerows(rows)

def sha256(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def normalize_provider_bars(bars):
    out=[]
    for d in sorted(bars):
        x=bars[d]
        out.append({"date":d,"open":str(x["open"]),"high":str(x["high"]),
                    "low":str(x["low"]),"close":str(x["close"]),
                    "volume":str(x["volume_raw"])})
    return out

def merge_provider_with_baseline(previous,provider_rows):
    """Retain pre-provider history while overlaying every date the live source exposes."""
    merged={r["date"]:dict(r) for r in previous}
    for row in provider_rows:merged[row["date"]]=dict(row)
    return [merged[d] for d in sorted(merged)]

def validate_provider_window(previous,provider_rows):
    """Detect missing baseline dates inside the provider's actually returned date window."""
    if not provider_rows:
        raise ValueError("provider returned no daily bars")
    provider_dates={r["date"] for r in provider_rows}
    window_start=min(provider_dates);window_end=max(provider_dates)
    missing=sorted(r["date"] for r in previous
                   if window_start<=r["date"]<=window_end and r["date"] not in provider_dates)
    if missing:
        raise ValueError("provider omitted historical dates inside its returned window: "+json.dumps(missing))
    return {"provider_window_start":window_start,"provider_window_end":window_end,
            "baseline_sessions_checked":sum(window_start<=r["date"]<=window_end for r in previous),
            "missing_baseline_sessions":[]}

def validate_complete_increment(previous,current,expected_week_end,cal=None):
    gen.validate_daily(current)
    expected_end=date.fromisoformat(expected_week_end)
    if not calendar.is_session(expected_end,cal):
        raise ValueError("declared week end is not an official exchange session")
    if not current or current[-1]["date"]!=expected_week_end:
        raise ValueError("provider data has not reached the declared final session")
    old={r["date"]:r for r in previous};new={r["date"]:r for r in current}
    revised=[]
    # Stored baseline retains 3 decimal places; Tencent daily bars expose 2.
    # A 0.01-point tolerance covers only source precision/rounding, not material revisions.
    ohlc_tolerance=0.01
    for d in sorted(set(old)&set(new)):
        for k in ("open","high","low","close"):
            if abs(float(old[d][k])-float(new[d][k]))>ohlc_tolerance+1e-9:
                revised.append(d);break
    removed=sorted(set(old)-set(new))
    appended=sorted(set(new)-set(old))
    if revised or removed:
        raise ValueError("historical provider snapshot revised/removed dates: "+json.dumps({"revised":revised,"removed":removed}))
    if not appended:
        raise ValueError("no new daily sessions since stored baseline")
    monday=expected_end-timedelta(days=expected_end.weekday())
    prior=monday-timedelta(days=1)
    expected_sessions=calendar.sessions_between(prior,expected_end,cal)
    observed=[d for d in appended if monday.isoformat()<=d<=expected_week_end]
    if observed!=expected_sessions:
        raise ValueError("new week is incomplete or has unexpected sessions: "+json.dumps({"expected":expected_sessions,"observed":observed}))
    return {"status":"APPENDED_COMPLETE_WEEK","appended_dates":appended,
            "week_sessions":expected_sessions,"week_start":monday.isoformat(),
            "week_end":expected_week_end,"ohlc_revision_tolerance_points":ohlc_tolerance,
            "revised_dates":[],"removed_dates":[]}

def validate_provider_audit(audit,tencent_bars,expected_week_end,max_age_seconds=1800):
    """Validate a fresh independent V0.4 two-source audit against the current Tencent bars."""
    if audit.get("audit_status")!="PASS":
        raise ValueError("independent provider audit is not PASS")
    providers_map=audit.get("providers") or {}
    for name in ("tencent","eastmoney"):
        if (providers_map.get(name) or {}).get("latest_bar_date")!=expected_week_end:
            raise ValueError(f"{name} provider audit does not reach expected final session")
    cross=audit.get("cross_source_close_check") or {}
    pairs=cross.get("recent_close_pairs") or []
    if cross.get("recent_close_match") is not True or len(pairs)!=30:
        raise ValueError("provider audit lacks a passing 30-session close cross-check")
    dates=[p.get("date") for p in pairs]
    if dates!=sorted(set(dates)) or dates[-1]!=expected_week_end:
        raise ValueError("provider audit close pairs are not unique, ordered, and current")
    if float(cross.get("recent_close_max_abs_diff",float("inf")))>0.05:
        raise ValueError("provider audit 30-session close difference exceeds tolerance")
    live_diffs=[]
    for pair in pairs:
        d=pair["date"]
        if d not in tencent_bars:
            raise ValueError(f"current Tencent response lacks audited common date {d}")
        td=float(tencent_bars[d]["close"])
        ad=float(pair["tencent_close"])
        ed=float(pair["eastmoney_close"])
        if abs(td-ad)>0.05 or abs(ad-ed)>0.05:
            raise ValueError(f"provider audit does not agree with current Tencent on {d}")
        live_diffs.append(abs(td-ad))
    observed_raw=audit.get("probe_observed_at_utc")
    if not observed_raw:
        raise ValueError("provider audit observation timestamp is missing")
    observed=datetime.fromisoformat(observed_raw.replace("Z","+00:00"))
    if observed.tzinfo is None:
        raise ValueError("provider audit observation timestamp is not timezone-aware")
    age=(datetime.now(timezone.utc)-observed.astimezone(timezone.utc)).total_seconds()
    if age<0 or age>max_age_seconds:
        raise ValueError("provider audit is outside the permitted freshness window")
    return {"status":"PASS","probe_observed_at_utc":observed_raw,
            "audit_age_seconds":round(age,3),"recent_close_sessions":len(pairs),
            "recent_close_start":dates[0],"recent_close_end":dates[-1],
            "audit_max_abs_close_diff":float(cross["recent_close_max_abs_diff"]),
            "current_tencent_vs_audit_max_abs_diff":max(live_diffs),
            "freshness_limit_seconds":max_age_seconds}

def run(expected_week_end,provider_audit_path=None,export_dir=None):
    observed_at=datetime.now(timezone.utc).isoformat()
    previous=read_csv(DAILY)
    gen.validate_daily(previous)
    t_bars,t_meta=providers.tencent()
    if provider_audit_path:
        audit=json.loads(Path(provider_audit_path).read_text(encoding="utf-8"))
        provider_audit_summary=validate_provider_audit(audit,t_bars,expected_week_end)
        cross=audit["cross_source_close_check"]
        eastmoney_info=audit["providers"]["eastmoney"]
    else:
        e_bars,e_meta=providers.eastmoney()
        cross=providers.compare(t_bars,e_bars)
        if not cross["recent_close_match"]:
            raise ValueError("primary and backup provider close mismatch")
        provider_audit_summary=None
        eastmoney_info={"rows":len(e_bars),"latest_date":max(e_bars),
                        "latest_close":e_bars[max(e_bars)]["close"],"response":e_meta}
    provider_rows=normalize_provider_bars(t_bars)
    provider_window_audit=validate_provider_window(previous,provider_rows)
    current=merge_provider_with_baseline(previous,provider_rows)
    delta=validate_complete_increment(previous,current,expected_week_end)
    delta["provider_window_audit"]=provider_window_audit
    # For every prior date, all OHLC fields must remain identical. Volume is excluded
    # from historical-revision comparison because its provider units are not harmonized.
    daily_hash=hashlib.sha256(json.dumps(current,separators=(",",":"),sort_keys=True).encode()).hexdigest()
    bars=gen.build_weekly(current)
    features=gen.build_features(bars)
    trend,six,events=gen.build_states(bars,features)
    segments=read_csv(gen.STORED["segments"])
    pivot=gen.build_pivot_ledger(bars,segments)
    gen.validate_aligned((bars,"period"),(features,"date"),(trend,"week_date"),(six,"week_date"))
    with tempfile.TemporaryDirectory(prefix="cyb_v05_real_increment_") as td:
        out=Path(td)
        for name,rows in (("weekly",bars),("features",features),("trend",trend),("six",six),("events",events),("pivot",pivot)):
            write_csv(out/(name+".csv"),rows)
        # Copy historical observation state to temp; never touch tracked files.
        for name in ("panel","transitions","current"):
            shutil.copy2(gen.STORED[name],out/(name+".csv"))
        mapping={"TECH":"features","TREND":"trend","SIX":"six","EVENTS":"pivot",
                 "PANEL":"panel","TRANSITIONS":"transitions","CURRENT":"current"}
        def fresh_patches():
            return [patch.object(updater,k,out/(v+".csv")) for k,v in mapping.items()]
        buf=io.StringIO()
        with contextlib.ExitStack() as stack:
            for item in fresh_patches():stack.enter_context(item)
            stack.enter_context(patch.object(sys,"argv",["updater","--known-at",observed_at]))
            stack.enter_context(contextlib.redirect_stdout(buf))
            updater.main()
        panel_result=json.loads(buf.getvalue())
        if panel_result.get("status")!="APPENDED":
            raise RuntimeError("shadow panel did not append exactly one new week: "+json.dumps(panel_result))
        panel=read_csv(out/"panel.csv")
        if panel[-1]["data_known_at"]!=observed_at:
            raise RuntimeError("first observed timestamp was not persisted in shadow panel")
        transitions=read_csv(out/"transitions.csv")
        latest_transitions=[r for r in transitions if r.get("week_date")==bars[-1]["period"]]
        if any(r.get("known_at")!=observed_at for r in latest_transitions):
            raise RuntimeError("transition ledger known_at does not match actual observation time")
        # Repeat against the same isolated files: duplicate execution must be a no-op.
        buf=io.StringIO()
        with contextlib.ExitStack() as stack:
            for item in fresh_patches():stack.enter_context(item)
            stack.enter_context(patch.object(sys,"argv",["updater","--known-at",observed_at]))
            stack.enter_context(contextlib.redirect_stdout(buf))
            updater.main()
        repeat=json.loads(buf.getvalue())
        if repeat.get("status")!="IDEMPOTENT_NOOP":
            raise RuntimeError("repeat append was not idempotent")
        if export_dir:
            export=Path(export_dir);export.mkdir(parents=True,exist_ok=True)
            for name in ("weekly","features","trend","six","events","pivot","panel","transitions"):
                shutil.copy2(out/(name+".csv"),export/(name+".csv"))
            write_csv(export/"merged_daily.csv",current)
        result={"status":"PASS","scope":"REAL_PROVIDER_COMPLETE_WEEK_SHADOW_ONLY",
            "observed_at_utc":observed_at,"expected_week_end":expected_week_end,
            "increment":delta,"provider_cross_check":cross,
            "tencent":{"rows":len(t_bars),"latest_date":max(t_bars),"latest_close":t_bars[max(t_bars)]["close"],
                       "response":t_meta},
            "eastmoney":eastmoney_info,
            "provider_audit_snapshot":provider_audit_summary,
            "daily_snapshot_sha256":daily_hash,"provider_snapshot_rows":len(provider_rows),
            "merged_daily_rows":len(current),"generated_weekly_rows":len(bars),
            "generated_latest_week":bars[-1]["period"],
            "panel":{"append":panel_result,"repeat":repeat,"rows_after":len(panel),
                     "last_data_known_at":panel[-1]["data_known_at"]},
            "tracked_data_write_performed":False,
            "limitations":["Provider publication time is not inferred from response time.",
              "No tracked CSV, old dashboard, master branch, scheduled job or trading rule is changed.",
              "Volume fields are not compared across providers or used as a cycle signal."]}
    return result

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--expected-week-end",required=True,help="Official final trading session of the week; must be independently verified.")
    ap.add_argument("--provider-audit-json",help="Fresh V0.4 provider-audit artifact containing 30 recent close pairs.")
    ap.add_argument("--export-dir",help="Optional isolated output directory for research replay inputs.")
    args=ap.parse_args()
    try:
        result=run(args.expected_week_end,args.provider_audit_json,args.export_dir)
    except ValueError as exc:
        # Incomplete week is a deliberate fail-closed state, not a successful acceptance.
        print(json.dumps({"status":"DATA_PENDING_OR_REJECTED","reason":str(exc),
                          "expected_week_end":args.expected_week_end,
                          "tracked_data_write_performed":False},ensure_ascii=False,indent=2))
        raise SystemExit(4)
    except Exception as exc:
        # Provider/network/runtime failures must be machine-readable and non-zero.
        print(json.dumps({"status":"PROVIDER_UNAVAILABLE_OR_RUNTIME_ERROR",
                          "reason":f"{type(exc).__name__}: {exc}",
                          "expected_week_end":args.expected_week_end,
                          "tracked_data_write_performed":False},
                         ensure_ascii=False,indent=2))
        raise SystemExit(5)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
