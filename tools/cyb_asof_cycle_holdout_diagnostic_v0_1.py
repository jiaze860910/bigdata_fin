#!/usr/bin/env python3
"""Cycle-wise held-out diagnostics for the as-of ChiNext state panel.

Turning points are retrospective evaluation anchors only. Signals are read from
the contemporaneous as-of panel; no anchor date or future label is a feature.
"""
from __future__ import annotations
import argparse,csv,json
from datetime import date
from pathlib import Path

CYCLES=[
 ("R0","2010-12-20","2012-12-03","2015-06-01"),
 ("R1","2015-06-01","2018-10-15","2021-08-02"),
 ("R2","2021-08-02","2024-01-29","2026-06-22"),
]

def read_csv(p):
    with Path(p).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def dt(s):return date.fromisoformat(s)
def week_distance(a,b):return (dt(a)-dt(b)).days/7
def parse_events(row):
    try:return json.loads(row.get("causal_event_details") or "[]")
    except json.JSONDecodeError as e:raise ValueError("invalid causal_event_details JSON") from e

def nearest_causal_event(panel,event_type,anchor,before,after):
    candidates=[]
    for row in panel:
        known=row.get("week_date","")
        if not known or not (-before<=week_distance(known,anchor)<=after):continue
        for event in parse_events(row):
            candidate=event.get("candidate_week","")
            if event.get("event_type")==event_type and candidate:
                offset=week_distance(candidate,anchor)
                if -before<=offset<=after:
                    candidates.append((abs(offset),known,row,event,offset))
    return sorted(candidates,key=lambda x:(x[0],x[1]))[0] if candidates else None

def make_result(cid,kind,anchor,signal_name,signal,eligible,episode_entries=0,candidate_offset=""):
    if signal:
        known=signal.get("week_date","")
        lead=round(week_distance(anchor,known),2)
        status="DETECTED_BEFORE" if lead>0 else "DETECTED_ON_ANCHOR" if lead==0 else "DETECTED_AFTER"
    else:known="";lead="";status="MISSED_IN_WINDOW"
    return {"cycle_id":cid,"held_out_cycle":cid,"turning_point":kind,"anchor_date":anchor,
      "evaluation_window_start":eligible[0]["week_date"] if eligible else "",
      "evaluation_window_end":eligible[-1]["week_date"] if eligible else "",
      "signal_definition":signal_name,"signal_week":known,"lead_weeks_positive_is_early":lead,
      "detection_status":status,"signal_episode_entries_in_window":episode_entries,
      "candidate_pivot_offset_weeks":candidate_offset,
      "signal_is_retrospective_anchor_input":False,"probability_calibrated":False}

def evaluate(panel,window_before=26,top_after=26,bottom_after=52):
    if not panel:raise ValueError("empty as-of panel")
    dates=[r["week_date"] for r in panel]
    if dates!=sorted(dates) or len(dates)!=len(set(dates)):raise ValueError("panel dates must be unique ascending")
    for r in panel:
        if r.get("future_data_used_for_state")!="False" or r.get("retrospective_labels_used_as_features")!="False":
            raise ValueError("panel leakage guard missing or failed")
        if r.get("asof_timestamp_basis")!="WEEK_END_CLOSE":raise ValueError("as-of timestamp basis missing")
    rows=[];cycle_summaries=[]
    for cid,top,bottom,next_top in CYCLES:
        cycle_rows=[]
        for kind,anchor,after in (("TOP",top,top_after),("BOTTOM",bottom,bottom_after)):
            eligible=[r for r in panel if -window_before<=week_distance(r["week_date"],anchor)<=after]
            if kind=="TOP":
                sig=None;entries=0;prev=False
                for r in eligible:
                    cur=(r.get("parent_candidate_environment")=="TOP_TRANSITION" or r.get("confirmed_parent_regime")=="TOP_TRANSITION")
                    if cur and not prev and sig is None:sig=r
                    if cur and not prev:entries+=1
                    prev=cur
                cycle_rows.append(make_result(cid,kind,anchor,"TOP_TRANSITION_CANDIDATE_OR_CONFIRMED",sig,eligible,entries))
                ev=nearest_causal_event(panel,"SWING_HIGH_CONFIRMED",anchor,window_before,top_after)
                cycle_rows.append(make_result(cid,kind,anchor,"SWING_HIGH_CONFIRMED_NEAR_ANCHOR",ev[2] if ev else None,eligible,
                    1 if ev else 0,round(ev[4],2) if ev else ""))
            else:
                ev=nearest_causal_event(panel,"SWING_LOW_CONFIRMED",anchor,window_before,bottom_after)
                cycle_rows.append(make_result(cid,kind,anchor,"SWING_LOW_CONFIRMED_NEAR_ANCHOR",ev[2] if ev else None,eligible,
                    1 if ev else 0,round(ev[4],2) if ev else ""))
                post=[r for r in eligible if week_distance(r["week_date"],anchor)>=0]
                bull=next((r for r in post if r.get("confirmed_parent_regime")=="BULL_REGIME"),None)
                entries=0;prev=False
                for r in post:
                    cur=r.get("confirmed_parent_regime")=="BULL_REGIME"
                    if cur and not prev:entries+=1
                    prev=cur
                cycle_rows.append(make_result(cid,kind,anchor,"CONFIRMED_BULL_REGIME_AFTER_BOTTOM",bull,eligible,entries))
        rows.extend(cycle_rows)
        cycle_summaries.append({"cycle_id":cid,"held_out_cycle":cid,"signal_checks":len(cycle_rows),
          "detected":sum(x["detection_status"]!="MISSED_IN_WINDOW" for x in cycle_rows),
          "missed":sum(x["detection_status"]=="MISSED_IN_WINDOW" for x in cycle_rows),
          "top_transition_status":next(x["detection_status"] for x in cycle_rows if x["turning_point"]=="TOP" and x["signal_definition"].startswith("TOP_TRANSITION")),
          "top_swing_high_status":next(x["detection_status"] for x in cycle_rows if x["turning_point"]=="TOP" and x["signal_definition"].startswith("SWING_HIGH")),
          "bottom_swing_low_status":next(x["detection_status"] for x in cycle_rows if x["turning_point"]=="BOTTOM" and x["signal_definition"].startswith("SWING_LOW")),
          "bottom_bull_confirmation_status":next(x["detection_status"] for x in cycle_rows if x["turning_point"]=="BOTTOM" and x["signal_definition"].startswith("CONFIRMED_BULL")),
          "cycle_boundaries_shared":True,"independent_cycle_count":1})
    result={"status":"EXPLORATORY_CYCLE_HELDOUT_DIAGNOSTIC",
      "panel_rows":len(panel),"cycle_count":len(CYCLES),"signal_checks":len(rows),
      "detected":sum(x["detection_status"]!="MISSED_IN_WINDOW" for x in rows),
      "missed":sum(x["detection_status"]=="MISSED_IN_WINDOW" for x in rows),
      "cycles_are_independent":False,"parameters_frozen":False,"probabilities_calibrated":False,
      "windows":{"before_weeks":window_before,"top_after_weeks":top_after,"bottom_after_weeks":bottom_after},
      "limitations":["Only three adjacent peak-to-peak cycles are available; adjacent cycles share top boundaries.",
        "Anchors and phase boundaries are retrospective evaluation labels, never live features.",
        "This is a descriptive signal-timing diagnostic, not a trained classifier or out-of-sample predictive performance estimate.",
        "Swing high/low confirmations are causal but lag pivot candidates by construction.",
        "No parameter selection, probability, confidence interval, or trading signal is produced."],
      "cycle_summaries":cycle_summaries}
    return rows,result

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--panel",required=True);p.add_argument("--out-csv",required=True);p.add_argument("--out-json",required=True)
    a=p.parse_args();rows,result=evaluate(read_csv(a.panel))
    Path(a.out_csv).parent.mkdir(parents=True,exist_ok=True)
    with Path(a.out_csv).open("w",encoding="utf-8",newline="") as f:
        fields=list(rows[0]);w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    Path(a.out_json).write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:result[k] for k in ("status","panel_rows","cycle_count","signal_checks","detected","missed","cycle_summaries")},ensure_ascii=False))
if __name__=="__main__":main()
