#!/usr/bin/env python3
"""Retrospective cycle-phase event study with matched within-phase controls."""
from __future__ import annotations
import argparse,csv,json
from collections import defaultdict
from datetime import date
from pathlib import Path

CYCLES=[
 ("R0","2010-12-20","2012-12-03","2015-06-01"),
 ("R1","2015-06-01","2018-10-15","2021-08-02"),
 ("R2","2021-08-02","2024-01-29","2026-06-22"),
]
HORIZONS=(4,13,26,52)

def read_csv(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

def load_weekly(rows):
    dates=[r["period"] for r in rows]
    if dates!=sorted(dates) or len(dates)!=len(set(dates)):raise ValueError("weekly dates must be unique and ascending")
    out=[]
    for r in rows:
        o,h,l,c=[float(r[k]) for k in ("open","high","low","close")]
        if min(o,h,l,c)<=0 or h<max(o,l,c) or l>min(o,l,c):raise ValueError("invalid OHLC "+r["period"])
        out.append({"date":r["period"],"high":h,"low":l,"close":c})
    return out

def phases():
    out=[]
    for cid,top,bottom,next_top in CYCLES:
        out.append({"phase_id":cid+"_BEAR","cycle_id":cid,"direction":"BEAR","start":top,"end":bottom})
        out.append({"phase_id":cid+"_BULL","cycle_id":cid,"direction":"BULL","start":bottom,"end":next_top})
    return out

def dedupe_events(events):
    grouped={}
    for e in events:
        typ=e["event_type"]
        if not e.get("first_available_week"):continue
        if typ in ("FAILED_BREAKOUT","FAILED_BREAKDOWN","RETEST_HELD"):
            key=(typ,e.get("source_event_type"),e.get("candidate_week"),e.get("price_level"))
        elif typ=="FAILED_REBOUND":
            key=(typ,e.get("breakdown_week"),e.get("rebound_pivot_week"),e.get("failure_week"))
        else:
            key=(typ,e.get("formation_start_week"),e.get("candidate_week"),e.get("pivot_weeks"))
        if key not in grouped or e["first_available_week"]<grouped[key]["first_available_week"]:
            grouped[key]=dict(e)
    return list(grouped.values())

def path_metrics(bars,start_i,end_i):
    base=bars[start_i]["close"];res={}
    for h in HORIZONS:
        j=min(end_i,start_i+h)
        observed=j-start_i
        future=bars[start_i+1:j+1]
        res[f"return_{h}w_pct"]=round((bars[j]["close"]/base-1)*100,4) if observed==h else None
        res[f"observed_{h}w"]=observed
        res[f"right_censored_{h}w"]=int(observed<h)
        if future:
            res[f"mfe_{h}w_pct"]=round((max(x["high"] for x in future)/base-1)*100,4)
            res[f"mae_{h}w_pct"]=round((min(x["low"] for x in future)/base-1)*100,4)
        else:
            res[f"mfe_{h}w_pct"]=None;res[f"mae_{h}w_pct"]=None
    return res

def classify(direction,metrics):
    r=metrics.get("return_26w_pct")
    if r is None:return "RIGHT_CENSORED_26W"
    if direction=="BULL":return "UP_PATH" if r>0 else "DOWN_OR_FAILED_PATH"
    return "DOWN_PATH" if r<0 else "REBOUND_OR_FAILED_DECLINE"

def run(weekly,labels):
    bars=load_weekly(weekly);ix={b["date"]:i for i,b in enumerate(bars)}
    events=dedupe_events(labels);event_rows=[];control_rows=[];phase_rows=[]
    for ph in phases():
        if ph["start"] not in ix or ph["end"] not in ix:continue
        a,b=ix[ph["start"]],ix[ph["end"]]
        if b<=a:continue
        inside=[]
        for e in events:
            d=e["first_available_week"]
            if d in ix and a<=ix[d]<=b:
                inside.append(e)
        occupied={ix[e["first_available_week"]] for e in inside}
        for e in inside:
            k=ix[e["first_available_week"]]
            m=path_metrics(bars,k,len(bars)-1)
            event_rows.append({"cycle_id":ph["cycle_id"],"phase_id":ph["phase_id"],
              "phase_direction":ph["direction"],"phase_start":ph["start"],"phase_end":ph["end"],
              "event_type":e["event_type"],"candidate_week":e.get("candidate_week",""),
              "first_available_week":e["first_available_week"],
              "confirmation_week":e.get("confirmation_week",""),
              "event_known_index":k-a,"weeks_to_phase_end":b-k,
              "path_class_26w":classify(ph["direction"],m),**m})
        # Deterministic 13-week-spaced controls; exclude +/-4 weeks around any event-known date.
        candidates=[]
        for k in range(a+6,b-3,13):
            if any(abs(k-x)<=4 for x in occupied):continue
            candidates.append(k)
        for k in candidates:
            m=path_metrics(bars,k,len(bars)-1)
            control_rows.append({"cycle_id":ph["cycle_id"],"phase_id":ph["phase_id"],
              "phase_direction":ph["direction"],"control_week":bars[k]["date"],
              "weeks_to_phase_end":b-k,"path_class_26w":classify(ph["direction"],m),**m})
        phase_rows.append({"cycle_id":ph["cycle_id"],"phase_id":ph["phase_id"],
          "direction":ph["direction"],"start":ph["start"],"end":ph["end"],
          "phase_weeks":b-a,"event_count":len(inside),"control_count":len(candidates),
          "independent_cycle_count":1,"cycle_boundaries_shared":True})
    return event_rows,control_rows,phase_rows

def write_csv(path,rows):
    fields=[]
    for r in rows:
        for k in r:
            if k not in fields:fields.append(k)
    with Path(path).open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--weekly",required=True);p.add_argument("--labels",required=True)
    p.add_argument("--out-json",required=True);p.add_argument("--out-events",required=True)
    p.add_argument("--out-controls",required=True);p.add_argument("--out-phases",required=True)
    a=p.parse_args()
    weekly=read_csv(a.weekly);payload=json.loads(Path(a.labels).read_text(encoding="utf-8"))
    ev,ctrl,ph=run(weekly,payload["events"])
    result={"status":"RETROSPECTIVE_CYCLE_PATH_AUDIT_EXPLORATORY",
      "weekly_rows":len(weekly),"deduplicated_labels":len(dedupe_events(payload["events"])),
      "event_rows_in_phases":len(ev),"control_rows":len(ctrl),"phase_rows":len(ph),
      "cycles_are_independent":False,"phase_membership_is_retrospective":True,
      "events_use_first_available_week_not_candidate_week":True,\n      "forward_outcomes_continue_across_phase_boundary":True,
      "controls":"deterministic 13-week-spaced within-phase starts, excluding +/-4 weeks around event-known dates",
      "horizons_weeks":list(HORIZONS),"probabilities_calibrated":False,
      "event_type_counts":{},"phase_summary":ph}
    for row in ev:
        result["event_type_counts"][row["event_type"]]=result["event_type_counts"].get(row["event_type"],0)+1
    Path(a.out_json).write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    write_csv(a.out_events,ev);write_csv(a.out_controls,ctrl);write_csv(a.out_phases,ph)
    print(json.dumps({k:result[k] for k in ("status","weekly_rows","deduplicated_labels","event_rows_in_phases","control_rows","phase_rows","event_type_counts")},ensure_ascii=False))
if __name__=="__main__":main()
