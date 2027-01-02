#!/usr/bin/env python3
"""Retrospective multi-pivot structure labels for ChiNext 399006.

These labels are research annotations. Formation dates and first-known dates
are kept separate; no hindsight label is emitted as a real-time signal.
"""
from __future__ import annotations
import argparse,csv,json
from collections import Counter
from datetime import date
from pathlib import Path

BOTTOM_GAP=(4,52); TOP_GAP=(4,52)
BOTTOM_TOLERANCE=(0.03,0.05); TOP_TOLERANCE=(0.03,0.05)
MIN_INTERVENING_RALLY=0.08
CONFIRM_HORIZON=26

def read_csv(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

def _validate(weekly):
    dates=[r["period"] for r in weekly]
    if dates!=sorted(dates) or len(dates)!=len(set(dates)):raise ValueError("weekly dates must be unique and ascending")
    for r in weekly:
        o,h,l,c=[float(r[k]) for k in ("open","high","low","close")]
        if min(o,h,l,c)<=0 or h<max(o,l,c) or l>min(o,l,c):raise ValueError("invalid OHLC at "+r["period"])
    return {d:i for i,d in enumerate(dates)}

def _pivots(events,side):
    typ="SWING_"+side+"_CONFIRMED"
    return sorted([e for e in events if e["event_type"]==typ],key=lambda e:e["candidate_week"])

def detect_repeated_pivots(weekly,events,tolerance=0.03,min_gap=4,max_gap=52):
    ix=_validate(weekly);bars=[(float(r["high"]),float(r["low"]),float(r["close"])) for r in weekly]
    out=[]
    for side in ("LOW","HIGH"):
        ps=_pivots(events,side);is_low=side=="LOW"
        for j,second in enumerate(ps):
            i2=ix[second["candidate_week"]];candidates=[]
            for first in ps[:j]:
                i1=ix[first["candidate_week"]];gap=i2-i1
                if gap<min_gap or gap>max_gap:continue
                p1=float(first["level"]);p2=float(second["level"])
                rel=abs(p2-p1)/min(p1,p2)
                if rel>tolerance:continue
                middle=bars[i1+1:i2]
                if not middle:continue
                rally=(max(x[0] for x in middle)-min(p1,p2))/min(p1,p2) if is_low else (max(p1,p2)-min(x[1] for x in middle))/max(p1,p2)
                if rally<MIN_INTERVENING_RALLY:continue
                candidates.append((rel,-rally,first))
            if not candidates:continue
            candidates.sort(key=lambda x:(x[0],x[1]))
            first=candidates[0][2]
            # Count same-side pivots in the same price band and time window.
            band=[e for e in ps if i2-max_gap<=ix[e["candidate_week"]]<=i2 and
                  abs(float(e["level"])-float(second["level"]))/min(float(e["level"]),float(second["level"]))<=max(tolerance,0.05)]
            band=sorted({e["candidate_week"]:e for e in band}.values(),key=lambda e:e["candidate_week"])
            selected=band[-3:] if len(band)>=3 else [first,second]
            formation=selected[0]["candidate_week"]
            known=max(e["first_available_week"] for e in selected)
            level=float(second["level"])
            if is_low:
                start=ix[selected[0]["candidate_week"]];end=ix[selected[-1]["candidate_week"]]
                neckline=max(x[0] for x in bars[start:end+1])
                event_type="MULTI_BOTTOM_FORMED" if len(selected)>=3 else "DOUBLE_BOTTOM_FORMED"
                trigger=lambda k:bars[k][2]>neckline
            else:
                start=ix[selected[0]["candidate_week"]];end=ix[selected[-1]["candidate_week"]]
                neckline=min(x[1] for x in bars[start:end+1])
                event_type="MULTI_TOP_FORMED" if len(selected)>=3 else "DOUBLE_TOP_FORMED"
                trigger=lambda k:bars[k][2]<neckline
            confirm_week=""
            for k in range(ix[known]+1,min(len(bars),ix[known]+CONFIRM_HORIZON+1)):
                if trigger(k):confirm_week=weekly[k]["period"];break
            out.append({"event_type":event_type,"formation_start_week":formation,
              "candidate_week":second["candidate_week"],"first_available_week":known,
              "confirmation_week":confirm_week,"pivot_count":len(selected),
              "pivot_weeks":";".join(e["candidate_week"] for e in selected),
              "price_level":f"{level:.6f}","relative_tolerance_pct":f"{tolerance*100:.2f}",
              "intervening_neckline":f"{neckline:.6f}",
              "post_formation_breakout_confirmed":int(bool(confirm_week)),
              "confirmation_horizon_weeks":CONFIRM_HORIZON,"retrospective_only":1})
    return out

def detect_failed_rebounds(weekly,events,max_weeks=12):
    ix=_validate(weekly);bars=[(float(r["high"]),float(r["low"]),float(r["close"])) for r in weekly];out=[]
    lows=_pivots(events,"LOW");highs=_pivots(events,"HIGH")
    for br in [e for e in events if e["event_type"]=="BREAKDOWN_DOWN"]:
        bi=ix[br["candidate_week"]];level=float(br["level"])
        candidates=[h for h in highs if bi<ix[h["candidate_week"]]<=min(len(bars)-1,bi+max_weeks)
                    and float(h["level"])<level]
        if not candidates:continue
        rebound=min(candidates,key=lambda h:ix[h["candidate_week"]])
        ri=ix[rebound["candidate_week"]]
        later=[l for l in lows if ix[l["candidate_week"]]>ri and ix[l["candidate_week"]]<=min(len(bars)-1,ri+max_weeks)]
        failed=None
        for low in later:
            li=ix[low["candidate_week"]]
            if bars[li][2]<float(low["level"]):
                failed=low;break
        if failed:
            out.append({"event_type":"FAILED_REBOUND","candidate_week":rebound["candidate_week"],
              "first_available_week":failed["first_available_week"],"breakdown_week":br["candidate_week"],
              "rebound_pivot_week":rebound["candidate_week"],"failure_week":failed["candidate_week"],
              "reference_level":br["level"],"rebound_high":rebound["level"],
              "failure_low":failed["level"],"max_rebound_to_failure_weeks":max_weeks,
              "retrospective_only":1})
    return out

def summarize(rows):
    c=Counter(x["event_type"] for x in rows)
    return [{"event_type":k,"event_count":v,"retrospective_only":True,"probability_calibrated":False} for k,v in sorted(c.items())]

def run(weekly,events):
    rows=[]
    for tol in BOTTOM_TOLERANCE:
        rows.extend(detect_repeated_pivots(weekly,events,tolerance=tol))
    rows.extend(detect_failed_rebounds(weekly,events))
    rows.sort(key=lambda x:(x["first_available_week"],x["event_type"],x["candidate_week"]))
    return rows

def main():
    p=argparse.ArgumentParser();p.add_argument("--weekly",required=True);p.add_argument("--events",required=True);p.add_argument("--out-json",required=True);p.add_argument("--out-csv",required=True);a=p.parse_args()
    weekly=read_csv(a.weekly);events=read_csv(a.events);rows=run(weekly,events);summary=summarize(rows)
    payload={"status":"RETROSPECTIVE_STRUCTURE_LABELS_EXPLORATORY","weekly_rows":len(weekly),
      "input_pivot_and_break_events":len(events),"output_labels":len(rows),
      "definitions":{"pivot_gap_weeks":[4,52],"price_tolerance_grid_pct":[3,5],
       "minimum_intervening_excursion_pct":8,"confirmation_horizon_weeks":26,
       "failed_rebound_window_weeks":12},
      "labels_are_retrospective_only":True,"real_time_signals":False,"probabilities_calibrated":False,
      "summary":summary,"events":rows}
    Path(a.out_json).write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    fields=list(rows[0]) if rows else ["event_type","candidate_week","first_available_week","retrospective_only"]
    with Path(a.out_csv).open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    print(json.dumps({"status":payload["status"],"weekly_rows":len(weekly),"output_labels":len(rows),"summary":summary,"probabilities_calibrated":False},ensure_ascii=False))
if __name__=="__main__":main()
