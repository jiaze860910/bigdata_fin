#!/usr/bin/env python3
"""Append one complete weekly causal observation row. Research-only; no signals/trades."""
import argparse, csv, json
from pathlib import Path
from datetime import date
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data/warning_system_v1"
PANEL=DATA/"cyb_online_causal_observation_panel_v0_1.csv"
TRANSITIONS=DATA/"cyb_online_causal_observation_transitions_v0_1.csv"
TECH=DATA/"cyb_weekly_technical_features_v1_0.csv"
TREND=DATA/"cyb_three_layer_causal_weekly_states_v0_1.csv"
SIX=DATA/"cyb_six_layer_causal_weekly_states_v0_1.csv"
EVENTS=DATA/"cyb_post_exhaustion_structure_pivot_event_ledger_v0_1.csv"
CURRENT=DATA/"cyb_online_causal_observation_current_v0_1.csv"
PANEL_FIELDS="week_date week_end weekly_close week_low reference_candidate_week reference_available_week reference_low reference_type reference_age_weeks reference_status low_buffer_pct close_buffer_pct within_2pct_band reference_test_episode_count reference_test_weeks_count reference_test_weeks_last13 low_buffer_change_1w_pp low_buffer_change_4w_pp lower_low_vs_prior_week lower_low_count_last4w rsi14 rsi_change_1w macd_hist macd_hist_change_1w momentum_state ema20_pressure_active ema40_environment_active ema60_trend_active trend_pressure_layer_count trend_pressure_breadth_change ema40_repair_sustained3 ema60_repair_sustained3 parent_reversal_candidate observation_tags data_known_at data_asof rule_status".split()
TRANS_FIELDS="week_date event_type component from_state to_state reference_candidate_week reference_available_week reference_low observed_week_low known_at interpretation".split()
def read(p):
    with p.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def n(v):
    try:return float(v) if v not in ("",None,"NaN","nan") else None
    except (TypeError,ValueError):return None
def flag(v):return int(str(v or "0").strip() in ("1","1.0","True","true"))
def write(p,fields,rows):
    with p.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader();w.writerows(rows)
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--dry-run",action="store_true");ap.add_argument("--known-at",default="UNKNOWN_NOT_RECORDED");args=ap.parse_args()
    tech,trend,six,events,panel,trans=map(read,[TECH,TREND,SIX,EVENTS,PANEL,TRANSITIONS])
    maps=[{r[k]:r for r in rows} for rows,k in [(tech,"date"),(trend,"week_date"),(six,"week_date")]]
    common=set(maps[0])&set(maps[1])&set(maps[2])
    if not common:raise SystemExit("DATA_PENDING: no common complete week")
    latest=max(common)
    if any(latest!=max(m) for m in maps):raise SystemExit("DATA_PENDING: upstream latest weeks are not aligned")
    if panel and latest<panel[-1]["week_date"]:raise SystemExit("REJECTED: source week is older than the panel")
    if panel and latest>panel[-1]["week_date"]:
        gap=(date.fromisoformat(latest)-date.fromisoformat(panel[-1]["week_date"])).days
        if gap>7:raise SystemExit("DATA_PENDING: one or more intermediate complete weeks are missing")
    if panel and latest==panel[-1]["week_date"]:
        print(json.dumps({"status":"IDEMPOTENT_NOOP","week_date":latest,"panel_rows":len(panel),"transition_rows":len(trans)},ensure_ascii=False));return
    t,tr,s=maps[0][latest],maps[1][latest],maps[2][latest]
    prev=panel[-1] if panel else {}
    eligible=[e for e in events if e["first_available_week"]<=latest]
    ev=max(eligible,key=lambda e:e["first_available_week"]) if eligible else None
    refweek=ev["candidate_week"] if ev else "";avail=ev["first_available_week"] if ev else ""
    refl=n(ev["candidate_low"]) if ev else None
    low=n(s["low"]);close=n(t["close"])
    lb=(low/refl-1)*100 if low is not None and refl else None
    cb=(close/refl-1)*100 if close is not None and refl else None
    band=int(lb is not None and 0<=lb<=2)
    same=[r for r in panel if r.get("reference_candidate_week","")==refweek] if refweek else []
    inside=[flag(r.get("within_2pct_band")) for r in same]
    seq=inside+[band]
    episodes=sum(1 for i,x in enumerate(seq) if x and (i==0 or not seq[i-1]))
    age=(date.fromisoformat(latest)-date.fromisoformat(avail)).days//7 if avail else ""
    low1=lb-n(prev.get("low_buffer_pct")) if lb is not None and prev.get("reference_candidate_week")==refweek and n(prev.get("low_buffer_pct")) is not None else ""
    old4=panel[-4] if len(panel)>=4 else {}
    low4=lb-n(old4.get("low_buffer_pct")) if lb is not None and old4.get("reference_candidate_week")==refweek and n(old4.get("low_buffer_pct")) is not None else ""
    rsi=n(t.get("rsi14"));mh=n(t.get("macd_hist"))
    rd=rsi-n(prev.get("rsi14")) if rsi is not None and n(prev.get("rsi14")) is not None else None
    md=mh-n(prev.get("macd_hist")) if mh is not None and n(prev.get("macd_hist")) is not None else None
    mom="INSUFFICIENT_DATA" if rd is None or md is None else "BOTH_DETERIORATING" if rd<0 and md<0 else "BOTH_IMPROVING" if rd>0 and md>0 else "MIXED"
    e20=flag(tr["ema20_pressure_active"]);e40=flag(tr["ema40_environment_active"]);e60=flag(tr["ema60_trend_active"]);breadth=e20+e40+e60
    oldb=n(prev.get("trend_pressure_layer_count"))
    bchange="FIRST" if oldb is None else "EXPANSION" if breadth>oldb else "RELIEF" if breadth<oldb else "UNCHANGED"
    broken=flag(s.get("low_hold_invalidated_this_week")) or (low is not None and refl is not None and low<refl)
    status="NO_REFERENCE" if ev is None else "INVALIDATED" if broken else "ACTIVE"
    tags=[]
    if band:tags.append("REFERENCE_TEST")
    if low is not None and n(prev.get("week_low")) is not None and low<n(prev["week_low"]):tags.append("WEEKLY_LOWER_LOW")
    if breadth==3:tags.append("THREE_LAYER_TREND_PRESSURE")
    if mom=="BOTH_DETERIORATING":tags.append("MOMENTUM_BOTH_DETERIORATING")
    if broken:tags.append("REFERENCE_LOW_BROKEN")
    row={"week_date":latest,"week_end":s["week_end"],"weekly_close":t["close"],"week_low":s["low"],
      "reference_candidate_week":refweek,"reference_available_week":avail,"reference_low":ev["candidate_low"] if ev else "",
      "reference_type":ev["event_type"] if ev else "","reference_age_weeks":age,"reference_status":status,
      "low_buffer_pct":lb if lb is not None else "","close_buffer_pct":cb if cb is not None else "",
      "within_2pct_band":band,"reference_test_episode_count":episodes,"reference_test_weeks_count":sum(inside)+band,
      "reference_test_weeks_last13":sum(inside[-12:])+band,"low_buffer_change_1w_pp":low1,"low_buffer_change_4w_pp":low4,
      "lower_low_vs_prior_week":int("WEEKLY_LOWER_LOW" in tags),
      "lower_low_count_last4w":sum(flag(r.get("lower_low_vs_prior_week")) for r in panel[-3:])+int("WEEKLY_LOWER_LOW" in tags),
      "rsi14":rsi if rsi is not None else "","rsi_change_1w":rd if rd is not None else "",
      "macd_hist":mh if mh is not None else "","macd_hist_change_1w":md if md is not None else "",
      "momentum_state":mom,"ema20_pressure_active":e20,"ema40_environment_active":e40,"ema60_trend_active":e60,
      "trend_pressure_layer_count":breadth,"trend_pressure_breadth_change":bchange,
      "ema40_repair_sustained3":flag(s.get("ema40_repair_sustained3")),"ema60_repair_sustained3":flag(s.get("ema60_repair_sustained3")),
      "parent_reversal_candidate":flag(s.get("parent_reversal_candidate")),"observation_tags":"|".join(tags),
      "data_known_at":args.known_at,"data_asof":latest,"rule_status":"DESCRIPTIVE_CAUSAL_OBSERVATION_NOT_A_TRADING_SIGNAL"}
    new=[]
    def add(kind,comp,a,b,meaning):
        if str(a)!=str(b):new.append({"week_date":latest,"event_type":kind,"component":comp,"from_state":a,"to_state":b,
          "reference_candidate_week":refweek,"reference_available_week":avail,"reference_low":refl or "",
          "observed_week_low":low,"known_at":"UNKNOWN_NOT_RECORDED","interpretation":meaning})
    if prev:
        add("MOMENTUM_STATE_CHANGE","momentum",prev.get("momentum_state"),mom,"RSI与MACD柱方向状态变化，仅作描述。")
        add("TREND_PRESSURE_BREADTH_CHANGE","trend_environment",prev.get("trend_pressure_layer_count"),breadth,"E20/E40/E60活跃层数变化，保留各层独立状态。")
        add("REFERENCE_STATUS_CHANGE","reference_low",prev.get("reference_status"),status,"在线参考低点状态变化，不等于父级反转。")
        add("EMA40_REPAIR_CHANGE","ema40_repair",prev.get("ema40_repair_sustained3"),row["ema40_repair_sustained3"],"EMA40三周修复条件变化。")
        add("EMA60_REPAIR_CHANGE","ema60_repair",prev.get("ema60_repair_sustained3"),row["ema60_repair_sustained3"],"EMA60三周修复条件变化。")
    if args.dry_run:
        print(json.dumps({"status":"DRY_RUN_VALIDATED","candidate_row":row,"new_transition_count":len(new)},ensure_ascii=False));return
    panel.append(row);trans.extend(new)
    write(PANEL,PANEL_FIELDS,panel);write(TRANSITIONS,TRANS_FIELDS,trans);write(CURRENT,PANEL_FIELDS,[row])
    print(json.dumps({"status":"APPENDED","week_date":latest,"panel_rows":len(panel),"new_transitions":len(new)},ensure_ascii=False))
if __name__=="__main__":main()
