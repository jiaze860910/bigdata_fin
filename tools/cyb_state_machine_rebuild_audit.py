#!/usr/bin/env python3
"""Read-only independent rebuild of the ChiNext three- and six-layer weekly states."""
import csv, json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
D=ROOT/"data/warning_system_v1"
FILES={
 "ohlcv":D/"cyb_weekly_ohlcv.csv",
 "features":D/"cyb_weekly_technical_features_v1_0.csv",
 "bottom_replay":D/"cyb_bottom_early_structure_weekly_replay_v0_1.csv",
 "trend":D/"cyb_three_layer_causal_weekly_states_v0_1.csv",
 "six":D/"cyb_six_layer_causal_weekly_states_v0_1.csv",
 "events":D/"cyb_six_layer_event_ledger_v0_1.csv",
}

def read(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def num(row,key):
    x=row.get(key,"")
    return None if x in ("",None,"NaN","nan") else float(x)

def close_enough(a,b,tol=1e-5):
    if a is None or b is None:return a is None and b is None
    return abs(float(a)-float(b))<=tol

def compare_rows(expected,stored,fields,numeric=()):
    mismatches=[]
    for i,(a,b) in enumerate(zip(expected,stored)):
        for field in fields:
            av=a.get(field,"");bv=b.get(field,"")
            ok=close_enough(av or None,bv or None) if field in numeric else av==bv
            if not ok:
                mismatches.append({"row":i,"date":a.get("week_date",a.get("date")),
                                   "field":field,"rebuilt":av,"stored":bv})
                if len(mismatches)>=20:return {"mismatch_count_at_least":len(mismatches),"examples":mismatches}
    return {"mismatch_count":len(mismatches),"examples":mismatches}

def main():
    ohlcv=read(FILES["ohlcv"]);feat=read(FILES["features"])
    bottom=read(FILES["bottom_replay"]);trend=read(FILES["trend"])
    six=read(FILES["six"]);events=read(FILES["events"])
    n=len(ohlcv)
    assert all(len(x)==n for x in (feat,bottom,trend,six)), "Input row counts differ"
    dates=[r["period"] for r in ohlcv]
    assert dates==[r["date"] for r in feat]==[r["week_date"] for r in trend]==[r["week_date"] for r in six]
    # Layer 1: independently derive pressure states from verified weekly features.
    trend_expected=[]
    previous=[False,False,False]
    trend_specs=[
      ("ema20_pressure_active","ema20_lifecycle","ema20_exit_reason","ema20","ema20_slope_4w"),
      ("ema40_environment_active","ema40_lifecycle","ema40_exit_reason","ema40","ema40_slope_8w"),
      ("ema60_trend_active","ema60_lifecycle","ema60_exit_reason","ema60","ema60_slope_13w"),
    ]
    for i,(bar,ft) in enumerate(zip(ohlcv,feat)):
        c=float(bar["close"]);out={"week_date":dates[i],"close":bar["close"]}
        for j,(active_key,life_key,reason_key,ema_key,slope_key) in enumerate(trend_specs):
            e=num(ft,ema_key);s=num(ft,slope_key)
            active=e is not None and s is not None and c<e and s<0
            if active:life="PERSISTING" if previous[j] else "ACTIVE";reason=""
            elif previous[j]:
                life="RELIEVED"
                price=c>=e if e is not None else False
                slope=s>=0 if s is not None else False
                if price and slope:reason="价格站回均线且斜率转平/上"
                elif price:reason="价格站回均线"
                elif slope:reason="均线斜率转平/上"
                else:reason="条件不再成立"
            else:life="INACTIVE";reason=""
            out[active_key]="1" if active else "0";out[life_key]=life;out[reason_key]=reason
            previous[j]=active
        trend_expected.append(out)
    trend_cmp=compare_rows(trend_expected,trend,
      [x for spec in trend_specs for x in spec[:3]],numeric=("ema20_pressure_active","ema40_environment_active","ema60_trend_active"))
    # Rebuild the two exhaustion inputs using the published causal rule definitions.
    closes=[float(x["close"]) for x in ohlcv]
    lows=[float(x["low"]) for x in ohlcv]
    decel=[];momentum=[];signal_checks={"DECEL":0,"MOMENTUM":0}
    for i,ft in enumerate(feat):
        e20=num(ft,"ema20");s20=num(ft,"ema20_slope_4w")
        base=e20 is not None and s20 is not None and closes[i]<e20 and s20<0
        r4=(closes[i]/closes[i-4]-1)*100 if i>=4 else None
        prev4=(closes[i-4]/closes[i-8]-1)*100 if i>=8 else None
        accel=r4-prev4 if r4 is not None and prev4 is not None else None
        dec=base and r4 is not None and accel is not None and accel>2 and r4>-12
        mh=num(ft,"macd_hist");rsi=num(ft,"rsi14")
        mh2=num(feat[i-2],"macd_hist") if i>=2 else None
        rsi4=num(feat[i-4],"rsi14") if i>=4 else None
        mom=base and mh is not None and mh2 is not None and rsi is not None and rsi4 is not None and mh<0 and mh-mh2>0 and rsi-rsi4>2
        decel.append(bool(dec));momentum.append(bool(mom))
        signal_checks["DECEL"]+=int(bool(dec)==(bottom[i]["signal_DECEL"]=="1"))
        signal_checks["MOMENTUM"]+=int(bool(mom)==(bottom[i]["signal_MOMENTUM"]=="1"))
    # L2: online 13-week low candidate; confirmation only after two later complete weeks hold above it.
    confirmed=[];candidate_week=None;candidate_low=None;hold_count=0
    last_confirmed_low=None;last_confirmed_week=None
    ref_low=None;ref_week=None;ref_active=False
    l2_flags=[];l3=[];invalidated=[];low_values=[];candidate_values=[];candidate_low_values=[]
    low_event_types=[]
    for i in range(n):
        low=lows[i]
        new13=i>=12 and low<min(lows[i-12:i])
        confirm_type=None
        if candidate_low is not None:
            if low>candidate_low:
                hold_count+=1
                if hold_count>=2:
                    confirm_type="HIGHER_LOW_CONFIRMED" if last_confirmed_low is not None and candidate_low>last_confirmed_low else "LOW_CONFIRMED"
                    last_confirmed_low=candidate_low;last_confirmed_week=candidate_week
                    ref_low=candidate_low;ref_week=candidate_week;ref_active=True
                    candidate_week=None;candidate_low=None;hold_count=0
            else:
                candidate_week=None;candidate_low=None;hold_count=0
        if candidate_low is None and new13 and confirm_type is None:
            candidate_week=dates[i];candidate_low=low;hold_count=0
        inv=False
        if ref_active and low<ref_low:
            inv=True;ref_active=False;ref_low=None;ref_week=None
        # A confirmation on this week establishes the new reference after any old reference breach.
        if confirm_type is not None:
            ref_active=True
            ref_low=last_confirmed_low if last_confirmed_week==candidate_week else ref_low
        # Track the exact just-confirmed candidate values separately.
        if confirm_type is not None:
            confirmed_low=last_confirmed_low
            confirmed_candidate_week=last_confirmed_week
        else:
            confirmed_low=ref_low if ref_active else None
            confirmed_candidate_week=ref_week if ref_active else None
        l2_flags.append(bool(confirm_type));l3.append(bool(ref_active));invalidated.append(bool(inv))
        low_values.append(confirmed_low);candidate_values.append(confirmed_candidate_week)
        candidate_low_values.append(candidate_low)
        low_event_types.append(confirm_type)
    # L4/L5: raw reclaim condition must hold for three consecutive complete weeks.
    raw40=[];raw60=[]
    for i,ft in enumerate(feat):
        e40=num(ft,"ema40");s40=num(ft,"ema40_slope_8w")
        e60=num(ft,"ema60");s60=num(ft,"ema60_slope_13w")
        raw40.append(e40 is not None and s40 is not None and closes[i]>e40 and s40>=0)
        raw60.append(e60 is not None and s60 is not None and closes[i]>e60 and s60>=0)
    repair40=[i>=2 and all(raw40[i-2:i+1]) for i in range(n)]
    repair60=[i>=2 and all(raw60[i-2:i+1]) for i in range(n)]
    six_expected=[];expected_events=[];prev_l1=False;prev_l4=False;prev_l5=False;prev_l6=False;prev_l2=False;prev_l3=False
    labels={
      "000000":"无上述状态","100000":"耗竭观察","010000":"局部低点确认事件",
      "001000":"局部低点守住观察","000100":"EMA40结构修复","000010":"EMA60中慢期修复",
      "000001":"父级反转候选",
    }
    for i in range(n):
        l1=decel[i] or momentum[i];l2=l2_flags[i];l3_state=l3[i];l4=repair40[i];l5=repair60[i];l6=l3_state and l4 and l5
        mask="".join("1" if x else "0" for x in (l1,l2,l3_state,l4,l5,l6))
        out={"week_date":dates[i],"exhaustion_watch":"1" if l1 else "0",
             "low_confirmed_event":"1" if l2 else "0","low_hold_watch":"1" if l3_state else "0",
             "confirmed_low":"" if low_values[i] is None else str(low_values[i]),
             "confirmed_low_candidate_week":low_values[i] and candidate_values[i] or "",
             "low_hold_invalidated_this_week":"1" if invalidated[i] else "0",
             "ema40_repair_sustained3":"1" if l4 else "0",
             "ema60_repair_sustained3":"1" if l5 else "0",
             "parent_reversal_candidate":"1" if l6 else "0","state_mask":mask}
        six_expected.append(out)
        # Rebuild transition events from the state path.
        if l1!=prev_l1:expected_events.append((dates[i],"EXHAUSTION_WATCH","ENTER" if l1 else "EXIT"))
        if low_event_types[i]:
            detail_type=low_event_types[i]
            expected_events.append((dates[i],"LOW_CONFIRMED_EVENT",detail_type))
            expected_events.append((dates[i],"LOW_CONFIRMED_EVENT","ENTER"))
        elif prev_l2:
            expected_events.append((dates[i],"LOW_CONFIRMED_EVENT","EXIT"))
        if invalidated[i]:
            expected_events.append((dates[i],"LOW_HOLD_WATCH","INVALIDATED"))
            expected_events.append((dates[i],"LOW_HOLD_WATCH","EXIT"))
        elif l3_state and not prev_l3:
            expected_events.append((dates[i],"LOW_HOLD_WATCH","ENTER"))
        if l4!=prev_l4:expected_events.append((dates[i],"EMA40_REPAIR","ENTER" if l4 else "EXIT"))
        if l5!=prev_l5:expected_events.append((dates[i],"EMA60_REPAIR","ENTER" if l5 else "EXIT"))
        if l6!=prev_l6:expected_events.append((dates[i],"PARENT_REVERSAL_CANDIDATE","ENTER" if l6 else "EXIT"))
        prev_l1=l1;prev_l2=l2;prev_l3=l3_state;prev_l4=l4;prev_l5=l5;prev_l6=l6
    six_fields=["exhaustion_watch","low_confirmed_event","low_hold_watch","confirmed_low",
      "confirmed_low_candidate_week","low_hold_invalidated_this_week","ema40_repair_sustained3",
      "ema60_repair_sustained3","parent_reversal_candidate","state_mask"]
    six_numeric=["exhaustion_watch","low_confirmed_event","low_hold_watch","confirmed_low",
      "low_hold_invalidated_this_week","ema40_repair_sustained3","ema60_repair_sustained3","parent_reversal_candidate"]
    six_cmp=compare_rows(six_expected,six,six_fields,numeric=six_numeric)
    actual_events=[(r["date"],r["layer"],r["event"]) for r in events]
    from collections import Counter
    ec=Counter(expected_events);ac=Counter(actual_events)
    missing=list((ec-ac).elements());extra=list((ac-ec).elements())
    event_cmp={"expected_event_rows":len(expected_events),"stored_event_rows":len(actual_events),
      "missing_count":len(missing),"extra_count":len(extra),"missing_examples":missing[:12],"extra_examples":extra[:12]}
    report={
      "status":"PASS" if trend_cmp.get("mismatch_count")==0 and six_cmp.get("mismatch_count")==0 and not missing and not extra and all(v==n for v in signal_checks.values()) else "DIAGNOSTIC_MISMATCH",
      "weekly_rows":n,"date_range":[dates[0],dates[-1]],
      "three_layer":{"mismatch_count":trend_cmp.get("mismatch_count"),"examples":trend_cmp.get("examples",[])},
      "exhaustion_input_rebuild":{"rows":n,"DECEL_matches_bottom_replay":signal_checks["DECEL"],"MOMENTUM_matches_bottom_replay":signal_checks["MOMENTUM"]},
      "six_layer":{"mismatch_count":six_cmp.get("mismatch_count"),"examples":six_cmp.get("examples",[])},
      "event_ledger":event_cmp,
      "write_performed":False,
      "limitations":["This is a candidate independent reconstruction, not a frozen rule approval.",
        "KDJ is not used by the reconstructed state rules; its three source fields remain unverified.",
        "Historical first-known timestamps are compared as week-level dates only; provider publication/availability time remains unverified."]
    }
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if report["status"]!="PASS":raise SystemExit(1)

if __name__=="__main__":main()
