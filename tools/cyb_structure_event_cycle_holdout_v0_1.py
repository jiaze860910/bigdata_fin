#!/usr/bin/env python3
"""Exploratory leave-one-complete-cycle-out diagnostics for 399006 structure pivots.

The manually curated turning-point anchors are retrospective diagnostics, not a
blind test set. This tool never emits calibrated probabilities or live signals.
"""
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from statistics import median
from datetime import date

ANCHORS = [
    {"date":"2015-06-01","side":"H","label":"2015顶部"},
    {"date":"2018-10-15","side":"L","label":"2018底部"},
    {"date":"2021-08-02","side":"H","label":"2021顶部"},
    {"date":"2024-01-29","side":"L","label":"2024底部"},
    {"date":"2026-06-22","side":"H","label":"2026顶部"},
]
CYCLES = [
    {"id":"C1","start":"2015-06-01","end":"2018-10-15","kind":"顶部至底部"},
    {"id":"C2","start":"2018-10-15","end":"2021-08-02","kind":"底部至顶部"},
    {"id":"C3","start":"2021-08-02","end":"2024-01-29","kind":"顶部至底部"},
    {"id":"C4","start":"2024-01-29","end":"2026-06-22","kind":"底部至顶部"},
]
GRID=[(l,c) for l in (8,12,16,20) for c in (1,2,3)]

def load_weekly(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        rows=list(csv.DictReader(f))
    dates=[r["period"] for r in rows]
    if dates!=sorted(dates) or len(set(dates))!=len(dates):
        raise ValueError("weekly dates must be unique and ascending")
    for r in rows:
        o,h,l,c=[float(r[k]) for k in ("open","high","low","close")]
        if min(o,h,l,c)<=0 or h<max(o,l,c) or l>min(o,h,c):
            raise ValueError("invalid OHLC at "+r["period"])
    return rows

def pivots(rows,lookback,confirm):
    out=[]; pending=None
    for i in range(lookback,len(rows)):
        hi=float(rows[i]["high"]); lo=float(rows[i]["low"])
        if pending:
            side,j,level,n=pending
            failed=hi<level if side=="H" else lo>level
            if failed:
                n+=1
                if n>=confirm:
                    out.append({"side":side,"candidate":rows[j]["period"],
                                "known":rows[i]["period"],"level":level,
                                "delay":i-j})
                    pending=None
                else: pending=(side,j,level,n)
            else: pending=None
        if pending is None:
            ph=max(float(x["high"]) for x in rows[i-lookback:i])
            pl=min(float(x["low"]) for x in rows[i-lookback:i])
            if hi>ph: pending=("H",i,hi,0)
            elif lo<pl: pending=("L",i,lo,0)
    return out

def daydiff(a,b):
    return abs((date.fromisoformat(a)-date.fromisoformat(b)).days)

def anchor_match(events,anchor,tolerance=28):
    candidates=[e for e in events if e["side"]==anchor["side"]]
    candidates=[dict(e,dist=daydiff(e["candidate"],anchor["date"])) for e in candidates]
    candidates=[e for e in candidates if e["dist"]<=tolerance]
    return min(candidates,key=lambda e:(e["dist"],e["delay"])) if candidates else None

def fit_score(events,anchors):
    matches=[anchor_match(events,a) for a in anchors]
    hit=[m for m in matches if m]
    # Coverage first, then date error, then avoid excessive unmatched pivots.
    errors=[m["dist"] for m in hit]
    unmatched=max(0,len(events)-len(hit))
    return (-len(hit), median(errors) if errors else 9999, unmatched), {
        "anchor_count":len(anchors),"matched":len(hit),
        "coverage":len(hit)/len(anchors) if anchors else None,
        "median_abs_anchor_error_days":median(errors) if errors else None,
        "pivot_events":len(events),"unmatched_pivots_not_labelled_false":unmatched,
    }

def run(rows):
    all_events={(l,c):pivots(rows,l,c) for l,c in GRID}
    output=[]
    for cycle in CYCLES:
        held=[a for a in ANCHORS if a["date"] in (cycle["start"],cycle["end"])]
        train=[a for a in ANCHORS if a not in held]
        rankings=[]
        for params,events in all_events.items():
            score,metrics=fit_score(events,train)
            rankings.append((score,params,metrics))
        rankings.sort(key=lambda x:(x[0],x[1][0],x[1][1]))
        best_score,best_params,train_metrics=rankings[0]
        test_events=all_events[best_params]
        test_metrics=fit_score(test_events,held)[1]
        matched=[]
        for a in held:
            m=anchor_match(test_events,a)
            matched.append({"anchor":a["label"],"anchor_date":a["date"],
                            "matched":bool(m),"candidate_week":m["candidate"] if m else None,
                            "first_known_week":m["known"] if m else None,
                            "date_error_days":m["dist"] if m else None,
                            "confirmation_delay_weeks":m["delay"] if m else None})
        start=date.fromisoformat(cycle["start"]);end=date.fromisoformat(cycle["end"])
        n=sum(1 for e in test_events if start<=date.fromisoformat(e["candidate"])<=end)
        weeks=(end-start).days/7
        output.append({"cycle_id":cycle["id"],"cycle_type":cycle["kind"],
          "held_out_start":cycle["start"],"held_out_end":cycle["end"],
          "train_anchor_count":len(train),"selected_lookback":best_params[0],
          "selected_confirm":best_params[1],"train_coverage":train_metrics["coverage"],
          "train_median_error_days":train_metrics["median_abs_anchor_error_days"],
          "heldout_anchor_count":len(held),"heldout_coverage":test_metrics["coverage"],
          "heldout_median_error_days":test_metrics["median_abs_anchor_error_days"],
          "heldout_pivot_events":n,"heldout_pivots_per_52w":n/weeks*52,
          "heldout_anchor_details":matched})
    return output,all_events

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--weekly",required=True);ap.add_argument("--out-json",required=True)
    ap.add_argument("--out-csv",required=True)
    args=ap.parse_args()
    rows=load_weekly(args.weekly)
    results,_=run(rows)
    payload={"status":"EXPLORATORY_LOCO_COMPLETE","weekly_rows":len(rows),
      "first_week":rows[0]["period"],"last_week":rows[-1]["period"],
      "parameter_grid":[{"lookback":l,"confirm":c} for l,c in GRID],
      "anchor_tolerance_days":28,"anchors_are_retrospective":True,
      "probabilities_calibrated":False,"results":results}
    Path(args.out_json).write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    fields=[k for k in results[0] if k!="heldout_anchor_details"]
    with Path(args.out_csv).open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in results:w.writerow({k:r[k] for k in fields})
    print(json.dumps({"status":payload["status"],"weekly_rows":len(rows),
      "cycles":len(results),"heldout_coverage":[r["heldout_coverage"] for r in results],
      "selected_parameters":[[r["selected_lookback"],r["selected_confirm"]] for r in results],
      "probabilities_calibrated":False},ensure_ascii=False))
if __name__=="__main__":main()
