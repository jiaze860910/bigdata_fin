#!/usr/bin/env python3
"""Causal swing-pivot and structure-break event primitives for 399006.

Pivots are dated at the candidate week but become usable only on confirmation.
No future information is exposed before first_available_week.
"""
from __future__ import annotations
import argparse,csv,json
from pathlib import Path

LOOKBACK=12
CONFIRM_WEEKS=2

def read_csv(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def write_csv(path,rows):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    fields=list(rows[0]) if rows else ["event_type","candidate_week","first_available_week","level","reference_week"]
    with p.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

def build_events(weekly):
    if len(weekly)<LOOKBACK+CONFIRM_WEEKS+1:
        raise ValueError("insufficient weekly history for causal pivot confirmation")
    dates=[r["period"] for r in weekly]
    if dates!=sorted(dates) or len(dates)!=len(set(dates)):
        raise ValueError("weekly dates must be unique and ascending")
    bars=[]
    for r in weekly:
        o,h,l,c=[float(r[k]) for k in ("open","high","low","close")]
        if min(o,h,l,c)<=0 or h<max(o,l,c) or l>min(o,h,c):
            raise ValueError("invalid OHLC at "+r["period"])
        bars.append((h,l,c))
    events=[]
    confirmed_high=None
    confirmed_low=None
    last_up_break_ref=None
    last_down_break_ref=None
    pending=None
    for i in range(LOOKBACK,len(bars)):
        hi,lo,cl=bars[i]
        # Confirm a candidate swing only after two subsequent bars fail to extend it.
        if pending:
            side,idx,level,count=pending
            h,l,_=bars[i]
            failed=(h<level) if side=="SWING_HIGH" else (l>level)
            if failed:
                count+=1
                if count>=CONFIRM_WEEKS:
                    ev={"event_type":side+"_CONFIRMED","candidate_week":dates[idx],
                        "first_available_week":dates[i],"level":f"{level:.6f}",
                        "reference_week":dates[idx],"confirmation_delay_weeks":i-idx,
                        "lookback_weeks":LOOKBACK,"confirm_weeks":CONFIRM_WEEKS}
                    events.append(ev)
                    if side=="SWING_HIGH": confirmed_high=(level,dates[idx],dates[i])
                    else: confirmed_low=(level,dates[idx],dates[i])
                    pending=None
                else: pending=(side,idx,level,count)
            else:
                pending=None
        if pending is None:
            prev_high=max(x[0] for x in bars[i-LOOKBACK:i])
            prev_low=min(x[1] for x in bars[i-LOOKBACK:i])
            if hi>prev_high:
                pending=("SWING_HIGH",i,hi,0)
            elif lo<prev_low:
                pending=("SWING_LOW",i,lo,0)
        # Breaks use only pivots already confirmed before this week's close.
        if i>0 and confirmed_high:
            level,ref,known=confirmed_high
            if dates[i]>known and bars[i-1][2]<=level<cl and last_up_break_ref!=ref:
                events.append({"event_type":"BREAKOUT_UP","candidate_week":dates[i],
                    "first_available_week":dates[i],"level":f"{level:.6f}",
                    "reference_week":ref,"confirmation_delay_weeks":0,
                    "lookback_weeks":LOOKBACK,"confirm_weeks":CONFIRM_WEEKS})
                last_up_break_ref=ref
        if i>0 and confirmed_low:
            level,ref,known=confirmed_low
            if dates[i]>known and bars[i-1][2]>=level>cl and last_down_break_ref!=ref:
                events.append({"event_type":"BREAKDOWN_DOWN","candidate_week":dates[i],
                    "first_available_week":dates[i],"level":f"{level:.6f}",
                    "reference_week":ref,"confirmation_delay_weeks":0,
                    "lookback_weeks":LOOKBACK,"confirm_weeks":CONFIRM_WEEKS})
                last_down_break_ref=ref
    events.sort(key=lambda x:(x["first_available_week"],x["event_type"],x["candidate_week"]))
    return events

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--weekly",required=True);ap.add_argument("--out",required=True)
    args=ap.parse_args()
    events=build_events(read_csv(args.weekly))
    write_csv(args.out,events)
    print(json.dumps({"status":"PASS_CAUSAL_PRIMITIVES","weekly_rows":len(read_csv(args.weekly)),
                      "event_rows":len(events),"lookback_weeks":LOOKBACK,
                      "confirmation_weeks":CONFIRM_WEEKS,
                      "thresholds_calibrated":False},ensure_ascii=False))
if __name__=="__main__":main()
