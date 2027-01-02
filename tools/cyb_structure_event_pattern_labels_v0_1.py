#!/usr/bin/env python3
"""Retrospective multi-pivot structure labels for ChiNext 399006."""
from __future__ import annotations
import argparse,csv,json
from collections import Counter
from pathlib import Path

CONFIRM_HORIZON=26
MIN_INTERVENING_EXCURSION=0.08

def read_csv(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def validate(weekly):
    dates=[r["period"] for r in weekly]
    if dates!=sorted(dates) or len(dates)!=len(set(dates)):
        raise ValueError("weekly dates must be unique and ascending")
    ix={d:i for i,d in enumerate(dates)}
    bars=[]
    for r in weekly:
        o,h,l,c=[float(r[k]) for k in ("open","high","low","close")]
        if min(o,h,l,c)<=0 or h<max(o,l,c) or l>min(o,l,c):
            raise ValueError("invalid OHLC at "+r["period"])
        bars.append((h,l,c))
    return ix,bars

def pivots(events,side):
    return sorted([e for e in events if e["event_type"]=="SWING_"+side+"_CONFIRMED"],
                  key=lambda e:e["candidate_week"])

def detect_repeated_pivots(weekly,events,tolerance=0.03,min_gap=4,max_gap=52):
    ix,bars=validate(weekly);out=[]
    for side in ("LOW","HIGH"):
        ps=pivots(events,side);is_low=side=="LOW"
        for j,second in enumerate(ps):
            i2=ix[second["candidate_week"]];qualified=[]
            for first in ps[:j]:
                i1=ix[first["candidate_week"]];gap=i2-i1
                if gap<min_gap or gap>max_gap:continue
                p1=float(first["level"]);p2=float(second["level"])
                rel=abs(p2-p1)/min(p1,p2)
                if rel>tolerance:continue
                middle=bars[i1+1:i2]
                if not middle:continue
                excursion=((max(x[0] for x in middle)-min(p1,p2))/min(p1,p2)
                           if is_low else
                           (max(p1,p2)-min(x[1] for x in middle))/max(p1,p2))
                if excursion<MIN_INTERVENING_EXCURSION:continue
                qualified.append((rel,-excursion,first))
            if not qualified:continue
            qualified.sort(key=lambda x:(x[0],x[1]))
            first=qualified[0][2]
            band=[e for e in ps if i2-max_gap<=ix[e["candidate_week"]]<=i2 and
                  abs(float(e["level"])-float(second["level"]))/
                  min(float(e["level"]),float(second["level"]))<=tolerance]
            band=sorted({e["candidate_week"]:e for e in band}.values(),
                        key=lambda e:e["candidate_week"])
            selected=band[-3:] if len(band)>=3 else [first,second]
            start=ix[selected[0]["candidate_week"]];end=ix[selected[-1]["candidate_week"]]
            if is_low:
                neckline=max(x[0] for x in bars[start:end+1])
                event_type="MULTI_BOTTOM_FORMED" if len(selected)>=3 else "DOUBLE_BOTTOM_FORMED"
                trigger=lambda k:bars[k][2]>neckline
            else:
                neckline=min(x[1] for x in bars[start:end+1])
                event_type="MULTI_TOP_FORMED" if len(selected)>=3 else "DOUBLE_TOP_FORMED"
                trigger=lambda k:bars[k][2]<neckline
            known=max(e["first_available_week"] for e in selected)
            known_i=ix[known];confirm_week=""
            for k in range(known_i+1,min(len(bars),known_i+CONFIRM_HORIZON+1)):
                if trigger(k):
                    confirm_week=weekly[k]["period"];break
            out.append({"event_type":event_type,"formation_start_week":selected[0]["candidate_week"],
              "candidate_week":second["candidate_week"],"first_available_week":known,
              "confirmation_week":confirm_week,"pivot_count":len(selected),
              "pivot_weeks":";".join(e["candidate_week"] for e in selected),
              "price_level":f"{float(second['level']):.6f}",
              "relative_tolerance_pct":f"{tolerance*100:.2f}",
              "intervening_neckline":f"{neckline:.6f}",
              "post_formation_breakout_confirmed":int(bool(confirm_week)),
              "confirmation_horizon_weeks":CONFIRM_HORIZON,"retrospective_only":1})
    return out

def detect_failed_rebounds(weekly,events,max_weeks=12):
    ix,bars=validate(weekly);out=[];highs=pivots(events,"HIGH")
    for br in [e for e in events if e["event_type"]=="BREAKDOWN_DOWN"]:
        bi=ix[br["candidate_week"]];level=float(br["level"])
        candidates=[h for h in highs if bi<ix[h["candidate_week"]]<=min(len(bars)-1,bi+max_weeks)
                    and float(h["level"])<level]
        if not candidates:continue
        rebound=min(candidates,key=lambda h:ix[h["candidate_week"]])
        ri=ix[rebound["candidate_week"]];known_i=ix[rebound["first_available_week"]]
        prior_floor=min(x[1] for x in bars[bi:ri+1]);failed_week=""
        for k in range(known_i+1,min(len(bars),known_i+max_weeks+1)):
            if bars[k][2]<prior_floor:
                failed_week=weekly[k]["period"];break
        if failed_week:
            out.append({"event_type":"FAILED_REBOUND","candidate_week":rebound["candidate_week"],
              "first_available_week":failed_week,"breakdown_week":br["candidate_week"],
              "rebound_pivot_week":rebound["candidate_week"],"failure_week":failed_week,
              "reference_level":f"{prior_floor:.6f}","rebound_high":rebound["level"],
              "failure_close":f"{bars[ix[failed_week]][2]:.6f}",
              "max_rebound_to_failure_weeks":max_weeks,"retrospective_only":1})
    return out

def detect_break_outcome_labels(payload):
    out=[]
    for row in payload.get("event_outcomes",[]):
        if row["outcome"] not in ("FAILED_BREAKOUT","FAILED_BREAKDOWN","RETEST_HELD"):
            continue
        out.append({"event_type":row["outcome"],"candidate_week":row["candidate_week"],
          "first_available_week":row["outcome_week"],"formation_start_week":row["candidate_week"],
          "confirmation_week":row["outcome_week"],"pivot_count":0,"pivot_weeks":"",
          "price_level":row["level"],"relative_tolerance_pct":row["buffer_pct"],
          "intervening_neckline":"","post_formation_breakout_confirmed":0,
          "confirmation_horizon_weeks":row["horizon_weeks"],"retrospective_only":1,
          "source_event_type":row["event_type"]})
    return out

def summarize(rows):
    grouped={}
    for row in rows:
        typ=row["event_type"]
        grouped.setdefault(typ,[]).append(row)
    out=[]
    for typ,items in sorted(grouped.items()):
        keys=set()
        for row in items:
            if typ in ("FAILED_BREAKOUT","FAILED_BREAKDOWN","RETEST_HELD"):
                key=(row.get("source_event_type"),row.get("candidate_week"),row.get("price_level"))
            elif typ=="FAILED_REBOUND":
                key=(row.get("breakdown_week"),row.get("rebound_pivot_week"),row.get("failure_week"))
            else:
                key=(row.get("formation_start_week"),row.get("candidate_week"),row.get("pivot_weeks"))
            keys.add(key)
        out.append({"event_type":typ,"label_rows_parameter_grid":len(items),
          "unique_event_keys":len(keys),"retrospective_only":True,"probability_calibrated":False})
    return out

def run(weekly,events,outcomes=None):
    rows=[]
    for tolerance in (0.03,0.05):
        rows.extend(detect_repeated_pivots(weekly,events,tolerance=tolerance))
    rows.extend(detect_failed_rebounds(weekly,events))
    if outcomes is not None:
        rows.extend(detect_break_outcome_labels(outcomes))
    rows.sort(key=lambda x:(x["first_available_week"],x["event_type"],x["candidate_week"]))
    return rows

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--weekly",required=True);p.add_argument("--events",required=True)
    p.add_argument("--out-json",required=True);p.add_argument("--out-csv",required=True)
    p.add_argument("--outcomes");a=p.parse_args()
    weekly=read_csv(a.weekly);events=read_csv(a.events)
    outcomes=json.loads(Path(a.outcomes).read_text(encoding="utf-8")) if a.outcomes else None
    rows=run(weekly,events,outcomes);summary=summarize(rows)
    payload={"status":"RETROSPECTIVE_STRUCTURE_LABELS_EXPLORATORY",
      "weekly_rows":len(weekly),"input_pivot_and_break_events":len(events),
      "output_labels":len(rows),
      "definitions":{"pivot_gap_weeks":[4,52],"price_tolerance_grid_pct":[3,5],
       "minimum_intervening_excursion_pct":8,"confirmation_horizon_weeks":26,
       "failed_rebound_window_weeks":12,"break_outcome_labels_included":bool(outcomes)},
      "labels_are_retrospective_only":True,"real_time_signals":False,
      "probabilities_calibrated":False,"summary":summary,"events":rows}
    Path(a.out_json).write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    fields=list(rows[0]) if rows else ["event_type","candidate_week","first_available_week","retrospective_only"]
    with Path(a.out_csv).open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader();w.writerows(rows)
    print(json.dumps({"status":payload["status"],"weekly_rows":len(weekly),
      "output_labels":len(rows),"summary":summary,"probabilities_calibrated":False},
      ensure_ascii=False))
if __name__=="__main__":main()
