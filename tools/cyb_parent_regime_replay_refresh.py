#!/usr/bin/env python3
"""Refresh 399006 parent-regime replay from the V0.5 accepted week, read-only."""
# Cross-run artifact access is read-only; all generated outputs remain in CI artifacts.
from __future__ import annotations
import argparse,csv,hashlib,json,sys
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import cyb_live_provider_observation as providers
import cyb_incremental_week_acceptance as inc
import cyb_unified_generation_pipeline as gen
import cyb_parent_regime_replay_v1_4 as replay

DAILY=ROOT/"real_data/01_指数数据/cyb_index_daily.csv"
NETWORK=ROOT/"config/warning_system_v1/cyb_full_cycle_state_network_v1_1.json"
PROBE=ROOT/"data/warning_system_v1/state_candidate_rule_probe_v1_1.csv"

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def write_json(path,obj):
    Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")

def write_csv(path,rows):
    if not rows: raise ValueError("refusing to write empty research output")
    with Path(path).open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),extrasaction="ignore")
        w.writeheader();w.writerows(rows)

def validate_prior_acceptance(acceptance,expected_week_end,tencent_bars):
    if acceptance.get("status")!="PASS" or acceptance.get("scope")!="REAL_PROVIDER_COMPLETE_WEEK_SHADOW_ONLY":
        raise ValueError("prior V0.5 artifact is not a passing real-provider complete-week acceptance")
    if acceptance.get("expected_week_end")!=expected_week_end or acceptance.get("generated_latest_week")!="2026-12-28":
        raise ValueError("prior V0.5 artifact does not describe the requested complete week")
    if acceptance.get("tracked_data_write_performed") is not False:
        raise ValueError("prior V0.5 artifact indicates tracked-data write")
    snap=acceptance.get("provider_audit_snapshot") or {}
    if snap.get("status")!="PASS" or snap.get("recent_close_sessions")!=30:
        raise ValueError("prior V0.5 artifact lacks a passing independent 30-session audit")
    if float(snap.get("audit_age_seconds",float("inf")))>1800:
        raise ValueError("the original V0.5 provider audit was not fresh at acceptance time")
    cross=acceptance.get("provider_cross_check") or {}
    pairs=cross.get("recent_close_pairs") or []
    if cross.get("recent_close_match") is not True or len(pairs)!=30:
        raise ValueError("prior V0.5 artifact does not contain 30 passing close pairs")
    if pairs[-1].get("date")!=expected_week_end:
        raise ValueError("prior V0.5 close-pair audit does not reach final session")
    live_diffs=[]
    for p in pairs:
        d=p["date"]
        if d not in tencent_bars:
            raise ValueError("current Tencent snapshot lacks audited date "+d)
        current=float(tencent_bars[d]["close"])
        t0=float(p["tencent_close"]);e0=float(p["eastmoney_close"])
        if abs(current-t0)>0.05 or abs(t0-e0)>0.05:
            raise ValueError("current Tencent / frozen V0.5 two-source close mismatch on "+d)
        live_diffs.append(abs(current-t0))
    return {"status":"PASS_PRIOR_V0_5_DUAL_SOURCE_AUDIT_REVALIDATED",
            "prior_acceptance_observed_at_utc":acceptance["observed_at_utc"],
            "prior_provider_probe_observed_at_utc":snap["probe_observed_at_utc"],
            "prior_probe_age_at_acceptance_seconds":snap["audit_age_seconds"],
            "sessions_rechecked_against_current_tencent":len(pairs),
            "rechecked_start":pairs[0]["date"],"rechecked_end":pairs[-1]["date"],
            "max_current_tencent_vs_prior_tencent_close_diff":max(live_diffs),
            "max_prior_tencent_vs_eastmoney_close_diff":float(cross["recent_close_max_abs_diff"])}

def compare_prior_parent_replay(refreshed):
    prior_path=ROOT/"data/warning_system_v1/cyb_hierarchical_state_replay_v1_3.csv"
    prior=inc.read_csv(prior_path)
    old={r["date"]:r for r in prior}
    current={r["week_date"]:r for r in refreshed}
    common=sorted(set(old)&set(current))
    mismatches=[{"date":d,"prior_regime":old[d]["regime"],
                 "refreshed_regime":current[d]["confirmed_parent_regime"],
                 "prior_main_state":old[d]["main_state_id"]}
                for d in common
                if old[d]["regime"]!=current[d]["confirmed_parent_regime"]]
    old_eps=len({r["parent_episode_id"] for r in prior if r.get("parent_episode_id")})
    old_confirmed_eps=len({r["parent_episode_id"] for r in prior
                           if r.get("parent_episode_id") and r.get("regime") in
                           ("BULL_REGIME","BEAR_REGIME","TOP_TRANSITION")})
    new_eps=len({r["parent_episode_id"] for r in refreshed if r.get("parent_episode_id")})
    bootstrap_only=[x for x in mismatches
                    if x["prior_regime"]=="TRANSITION" and x["refreshed_regime"]=="UNCONFIRMED"]
    return {
        "prior_rows":len(prior),"refreshed_rows":len(refreshed),
        "overlap_weeks":len(common),"first_overlap":common[0] if common else None,
        "last_overlap":common[-1] if common else None,
        "prior_parent_episode_ids_including_bootstrap":old_eps,
        "prior_confirmed_parent_episode_ids":old_confirmed_eps,
        "refreshed_confirmed_parent_episode_ids":new_eps,
        "bootstrap_only_mismatch_weeks":len(bootstrap_only),
        "post_bootstrap_mismatch_weeks":len(mismatches)-len(bootstrap_only),
        "regime_mismatch_weeks":len(mismatches),
        "regime_mismatch_rate":len(mismatches)/len(common) if common else None,
        "mismatch_examples":mismatches[:20],
        "prior_regime_counts":dict(__import__("collections").Counter(old[d]["regime"] for d in common)),
        "refreshed_regime_counts_on_overlap":dict(__import__("collections").Counter(current[d]["confirmed_parent_regime"] for d in common)),
        "note":"The V1.4 replay is a documented parent-regime-only reconstruction; differences are diagnostic and do not imply one version is validated."
    }

def run(acceptance_path,out_dir,expected_week_end):
    observed=datetime.now(timezone.utc).isoformat()
    previous=inc.read_csv(DAILY)
    gen.validate_daily(previous)
    tencent,tmeta=providers.tencent()
    audit=validate_prior_acceptance(read_json(acceptance_path),expected_week_end,tencent)
    provider_rows=inc.normalize_provider_bars(tencent)
    window=inc.validate_provider_window(previous,provider_rows)
    current=inc.merge_provider_with_baseline(previous,provider_rows)
    delta=inc.validate_complete_increment(previous,current,expected_week_end)
    delta["provider_window_audit"]=window
    weekly=gen.build_weekly(current)
    features=gen.build_features(weekly)
    if len(weekly)!=850 or weekly[-1]["period"]!="2026-12-28":
        raise ValueError("refreshed history does not reproduce the V0.5 850-week 2026-12-28 baseline")
    gen.validate_aligned((weekly,"period"),(features,"date"))
    matrix=replay.build_candidate_matrix(read_json(NETWORK),inc.read_csv(PROBE))
    parent=replay.replay_parent_regime(weekly,features)
    summary=replay.summarize(parent,matrix)
    prior_comparison=compare_prior_parent_replay(parent)
    out=Path(out_dir);out.mkdir(parents=True,exist_ok=True)
    write_csv(out/"merged_daily.csv",current)
    write_csv(out/"weekly.csv",weekly)
    write_csv(out/"features.csv",features)
    write_csv(out/"parent_regime_replay_v1_4.csv",parent)
    write_csv(out/"45_state_coverage_matrix_v1_2.csv",matrix)
    result={
        "status":"PASS_PARENT_REPLAY_REFRESH_READ_ONLY",
        "observed_at_utc":observed,
        "expected_week_end":expected_week_end,
        "daily_rows":len(current),"daily_range":[current[0]["date"],current[-1]["date"]],
        "weekly_rows":len(weekly),"weekly_range":[weekly[0]["period"],weekly[-1]["period"]],
        "provider":{"name":"Tencent","rows":len(tencent),"latest_date":max(tencent),
                    "latest_close":tencent[max(tencent)]["close"],"response":tmeta},
        "prior_v0_5_dual_source_revalidation":audit,
        "increment":delta,
        "daily_snapshot_sha256":hashlib.sha256(json.dumps(current,separators=(",",":"),sort_keys=True).encode()).hexdigest(),
        "parent_regime_summary":summary,
        "comparison_with_prior_v1_3":prior_comparison,
        "candidate_coverage_source":"Prior 849-week exploratory rule-probe aggregate; not recalculated on the refreshed 850-week axis.",
        "tracked_data_write_performed":False,
        "probabilities_released":False,
        "limitations":[
            "The refreshed parent-regime layer is a coarse causal environment replay, not a 45-state mutually exclusive classifier.",
            "The 42 proxy-rule hit counts remain the historical 849-week aggregate baseline; no weekly hit matrix exists in this repo snapshot.",
            "This refresh revalidates the prior V0.5 two-source 30-session close audit against a newly fetched Tencent snapshot; it does not claim a new live Eastmoney request succeeded.",
            "No formal tracked data, dashboard, master branch, schedule, or trading rule is changed."
        ]
    }
    write_json(out/"parent_regime_replay_refresh_summary.json",result)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return result

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--acceptance-json",required=True)
    ap.add_argument("--out-dir",required=True)
    ap.add_argument("--expected-week-end",default="2026-12-31")
    args=ap.parse_args()
    result=run(args.acceptance_json,args.out_dir,args.expected_week_end)
    if result["status"]!="PASS_PARENT_REPLAY_REFRESH_READ_ONLY":raise SystemExit(1)
if __name__=="__main__":main()
