#!/usr/bin/env python3
"""Retrospective outcomes for causal break events; never real-time signals."""
from __future__ import annotations
import argparse,csv,json
from collections import Counter
from pathlib import Path
HORIZONS=(2,4,8,12)
BUFFERS=(0.0,0.01)
def read_csv(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def audit_break_outcomes(weekly,events,horizons=HORIZONS,buffers=BUFFERS):
    dates=[r["period"] for r in weekly]
    if dates!=sorted(dates) or len(dates)!=len(set(dates)):raise ValueError("weekly dates must be unique and ascending")
    ix={d:i for i,d in enumerate(dates)};bars=[]
    for r in weekly:
        o,h,l,c=[float(r[k]) for k in ("open","high","low","close")]
        if min(o,h,l,c)<=0 or h<max(o,l,c) or l>min(o,h,c):raise ValueError("invalid OHLC at "+r["period"])
        bars.append((h,l,c))
    out=[]
    for ev in events:
        typ=ev["event_type"]
        if typ not in ("BREAKOUT_UP","BREAKDOWN_DOWN"):continue
        if ev["candidate_week"] not in ix:raise ValueError("event candidate date missing from weekly data")
        start=ix[ev["candidate_week"]];level=float(ev["level"]);up=typ=="BREAKOUT_UP"
        for horizon in horizons:
            end=min(len(bars)-1,start+horizon);observed=end-start;censored=observed<horizon
            for buffer in buffers:
                outcome="NO_TRIGGER_WITHIN_HORIZON";when="";retest_week=""
                for j in range(start+1,end+1):
                    hi,lo,cl=bars[j]
                    failed=(cl<level*(1-buffer)) if up else (cl>level*(1+buffer))
                    retest=((lo<=level*(1+buffer) and cl>=level) if up else (hi>=level*(1-buffer) and cl<=level))
                    if failed:
                        outcome="FAILED_BREAKOUT" if up else "FAILED_BREAKDOWN";when=dates[j];break
                    if retest and not retest_week:
                        retest_week=dates[j]
                if outcome=="NO_TRIGGER_WITHIN_HORIZON" and retest_week:
                    outcome="RETEST_HELD";when=retest_week
                if censored and outcome=="NO_TRIGGER_WITHIN_HORIZON":outcome="RIGHT_CENSORED"
                out.append({"event_type":typ,"candidate_week":ev["candidate_week"],
                 "first_available_week":ev["first_available_week"],"reference_week":ev.get("reference_week",""),
                 "level":f"{level:.6f}","horizon_weeks":horizon,"buffer_pct":f"{buffer*100:.2f}",
                 "outcome":outcome,"outcome_week":when,"observed_forward_weeks":observed,"right_censored":int(censored)})
    return out
def summarize(rows):
    groups={}
    for r in rows:
        k=(r["event_type"],int(r["horizon_weeks"]),float(r["buffer_pct"]))
        groups.setdefault(k,Counter())[r["outcome"]]+=1
    out=[]
    for (typ,h,b),c in sorted(groups.items()):
        n=sum(c.values());failed=c.get("FAILED_BREAKOUT",0)+c.get("FAILED_BREAKDOWN",0)
        out.append({"event_type":typ,"horizon_weeks":h,"buffer_pct":f"{b:.2f}","n_events":n,
         "failed":failed,"retest_held":c.get("RETEST_HELD",0),"no_trigger":c.get("NO_TRIGGER_WITHIN_HORIZON",0),
         "right_censored":c.get("RIGHT_CENSORED",0),"failure_share_of_all_events":round(failed/n,6) if n else None,
         "calibrated_probability":False})
    return out
def main():
    p=argparse.ArgumentParser();p.add_argument("--weekly",required=True);p.add_argument("--events",required=True)
    p.add_argument("--out-json",required=True);p.add_argument("--out-csv",required=True);a=p.parse_args()
    weekly=read_csv(a.weekly);events=read_csv(a.events);rows=audit_break_outcomes(weekly,events);summary=summarize(rows)
    payload={"status":"RETROSPECTIVE_OUTCOME_AUDIT_EXPLORATORY","weekly_rows":len(weekly),
     "break_events":len({(x["event_type"],x["candidate_week"],x["reference_week"]) for x in rows}),
     "grid":{"horizons_weeks":list(HORIZONS),"buffers_pct":[x*100 for x in BUFFERS]},
     "labels_are_retrospective_only":True,"not_real_time_signals":True,"probabilities_calibrated":False,
     "event_outcomes":rows,"summary":summary}
    Path(a.out_json).write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    fields=list(summary[0]) if summary else ["event_type","horizon_weeks","buffer_pct","n_events","failed","retest_held","no_trigger","right_censored","failure_share_of_all_events","calibrated_probability"]
    with Path(a.out_csv).open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(summary)
    print(json.dumps({"status":payload["status"],"weekly_rows":len(weekly),"break_events":payload["break_events"],
      "summary_rows":len(summary),"probabilities_calibrated":False},ensure_ascii=False))
if __name__=="__main__":main()
