#!/usr/bin/env python3
"""Exploratory leave-one-complete-cycle-out diagnostics for 399006 structure pivots.

Retrospective anchors are diagnostic labels, not a blind test set. Training
scores use only training-anchor matches; tied parameter sets remain tied.
"""
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from statistics import median
from datetime import date

ANCHORS=[
 {"date":"2010-12-20","side":"H","label":"2010顶部"},
 {"date":"2012-12-03","side":"L","label":"2012底部"},
 {"date":"2015-06-01","side":"H","label":"2015顶部"},
 {"date":"2018-10-15","side":"L","label":"2018底部"},
 {"date":"2021-08-02","side":"H","label":"2021顶部"},
 {"date":"2024-01-29","side":"L","label":"2024底部"},
 {"date":"2026-06-22","side":"H","label":"2026顶部"},
]
CYCLES=[
 {"id":"R0","start":"2010-12-20","end":"2015-06-01","kind":"顶部→底部→顶部"},
 {"id":"R1","start":"2015-06-01","end":"2021-08-02","kind":"顶部→底部→顶部"},
 {"id":"R2","start":"2021-08-02","end":"2026-06-22","kind":"顶部→底部→顶部"},
]
GRID=[(l,c) for l in (8,12,16,20) for c in (1,2,3)]

def load_weekly(path):
 with Path(path).open(encoding="utf-8-sig",newline="") as f: rows=list(csv.DictReader(f))
 dates=[r["period"] for r in rows]
 if dates!=sorted(dates) or len(set(dates))!=len(dates): raise ValueError("weekly dates must be unique and ascending")
 for r in rows:
  o,h,l,c=[float(r[k]) for k in ("open","high","low","close")]
  if min(o,h,l,c)<=0 or h<max(o,l,c) or l>min(o,h,c): raise ValueError("invalid OHLC at "+r["period"])
 return rows

def pivots(rows,lookback,confirm):
 out=[];pending=None
 for i in range(lookback,len(rows)):
  hi=float(rows[i]["high"]);lo=float(rows[i]["low"])
  if pending:
   side,j,level,n=pending
   failed=hi<level if side=="H" else lo>level
   if failed:
    n+=1
    if n>=confirm:
     out.append({"side":side,"candidate":rows[j]["period"],"known":rows[i]["period"],"level":level,"delay":i-j});pending=None
    else: pending=(side,j,level,n)
   else: pending=None
  if pending is None:
   ph=max(float(x["high"]) for x in rows[i-lookback:i]);pl=min(float(x["low"]) for x in rows[i-lookback:i])
   if hi>ph: pending=("H",i,hi,0)
   elif lo<pl: pending=("L",i,lo,0)
 return out

def daydiff(a,b): return abs((date.fromisoformat(a)-date.fromisoformat(b)).days)

def anchor_match(events,anchor,tolerance=28):
 xs=[dict(e,dist=daydiff(e["candidate"],anchor["date"])) for e in events if e["side"]==anchor["side"]]
 xs=[e for e in xs if e["dist"]<=tolerance]
 return min(xs,key=lambda e:(e["dist"],e["delay"])) if xs else None

def fit_score(events,anchors):
 matches=[anchor_match(events,a) for a in anchors];hit=[m for m in matches if m]
 errors=[m["dist"] for m in hit];delays=[m["delay"] for m in hit]
 metrics={"anchor_count":len(anchors),"matched":len(hit),
  "coverage":len(hit)/len(anchors) if anchors else None,
  "median_abs_anchor_error_days":median(errors) if errors else None,
  "median_confirmation_delay_weeks":median(delays) if delays else None}
 # Selection uses only anchor coverage and timing error. Confirmation delay and event density are reported as trade-offs, not optimized away.
 score=(-len(hit),median(errors) if errors else 9999)
 return score,metrics

def run(rows):
 all_events={(l,c):pivots(rows,l,c) for l,c in GRID};output=[]
 for cycle in CYCLES:
  # All turning points inside the held-out full cycle are excluded from training.
  held=[a for a in ANCHORS if cycle["start"]<=a["date"]<=cycle["end"]]
  train=[a for a in ANCHORS if a not in held]
  ranked=[]
  for params,events in all_events.items():
   score,metrics=fit_score(events,train);ranked.append((score,params,metrics))
  best=min(x[0] for x in ranked)
  tied=[(p,m) for s,p,m in ranked if s==best]
  per_param=[]
  start=date.fromisoformat(cycle["start"]);end=date.fromisoformat(cycle["end"])
  weeks=(end-start).days/7
  for params,train_metrics in tied:
   events=all_events[params]
   test_metrics=fit_score(events,held)[1]
   details=[]
   for a in held:
    m=anchor_match(events,a)
    details.append({"anchor":a["label"],"anchor_date":a["date"],"matched":bool(m),
     "candidate_week":m["candidate"] if m else None,"first_known_week":m["known"] if m else None,
     "date_error_days":m["dist"] if m else None,"confirmation_delay_weeks":m["delay"] if m else None})
   n=sum(1 for e in events if start<=date.fromisoformat(e["candidate"])<=end)
   per_param.append({"lookback":params[0],"confirm":params[1],
    "heldout_coverage":test_metrics["coverage"],
    "heldout_median_error_days":test_metrics["median_abs_anchor_error_days"],
    "heldout_median_confirmation_delay_weeks":test_metrics["median_confirmation_delay_weeks"],
    "heldout_pivot_events":n,"heldout_pivots_per_52w":n/weeks*52,
    "anchor_details":details})
  cover=[x["heldout_coverage"] for x in per_param]
  errs=[x["heldout_median_error_days"] for x in per_param if x["heldout_median_error_days"] is not None]
  output.append({"cycle_id":cycle["id"],"cycle_type":cycle["kind"],
   "held_out_start":cycle["start"],"held_out_end":cycle["end"],
   "train_anchor_count":len(train),"training_best_score":{"matched":-best[0],"median_error_days":best[1]},
   "tied_best_parameter_sets":[[x["lookback"],x["confirm"]] for x in per_param],
   "tied_best_count":len(per_param),"heldout_anchor_count":len(held),
   "heldout_coverage_min":min(cover),"heldout_coverage_max":max(cover),
   "heldout_median_error_min_days":min(errs) if errs else None,
   "heldout_median_error_max_days":max(errs) if errs else None,
   "parameter_results":per_param})
 return output

def main():
 ap=argparse.ArgumentParser();ap.add_argument("--weekly",required=True);ap.add_argument("--out-json",required=True);ap.add_argument("--out-csv",required=True);args=ap.parse_args()
 rows=load_weekly(args.weekly);results=run(rows)
 payload={"status":"EXPLORATORY_LOCO_COMPLETE_NO_HELDOUT_METRIC_LEAKAGE",
  "weekly_rows":len(rows),"first_week":rows[0]["period"],"last_week":rows[-1]["period"],
  "parameter_grid":[{"lookback":l,"confirm":c} for l,c in GRID],
  "anchor_tolerance_days":28,"anchors_are_retrospective":True,"cycle_sample_independence":"ADJACENT_PEAK_TO_PEAK_CYCLES_SHARE_BOUNDARY_PEAKS",
  "training_selection_uses_only_training_anchor_coverage_and_timing_error":True,
  "tied_best_parameters_all_retained":True,"confirmation_delay_and_event_density_are_tradeoffs_not_selection_targets":True,"probabilities_calibrated":False,"results":results}
 Path(args.out_json).write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 fields=["cycle_id","cycle_type","held_out_start","held_out_end","train_anchor_count","training_best_matched","training_median_error_days","training_median_delay_weeks","tied_best_parameters","tied_best_count","heldout_anchor_count","heldout_coverage_min","heldout_coverage_max","heldout_median_error_min_days","heldout_median_error_max_days"]
 with Path(args.out_csv).open("w",encoding="utf-8",newline="") as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
  for x in results:
   w.writerow({"cycle_id":x["cycle_id"],"cycle_type":x["cycle_type"],"held_out_start":x["held_out_start"],"held_out_end":x["held_out_end"],"train_anchor_count":x["train_anchor_count"],"training_best_matched":x["training_best_score"]["matched"],"training_median_error_days":x["training_best_score"]["median_error_days"],"training_median_delay_weeks":"not_used_for_selection","tied_best_parameters":json.dumps(x["tied_best_parameter_sets"]), "tied_best_count":x["tied_best_count"],"heldout_anchor_count":x["heldout_anchor_count"],"heldout_coverage_min":x["heldout_coverage_min"],"heldout_coverage_max":x["heldout_coverage_max"],"heldout_median_error_min_days":x["heldout_median_error_min_days"],"heldout_median_error_max_days":x["heldout_median_error_max_days"]})
 print(json.dumps({"status":payload["status"],"weekly_rows":len(rows),"cycles":len(results),
  "tied_best_parameter_counts":[x["tied_best_count"] for x in results],
  "heldout_coverage_ranges":[[x["heldout_coverage_min"],x["heldout_coverage_max"]] for x in results],
  "probabilities_calibrated":False},ensure_ascii=False))
if __name__=="__main__":main()
