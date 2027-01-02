#!/usr/bin/env python3
"""Build an as-of weekly state panel for ChiNext 399006.

Only contemporaneously available parent-regime, feature and causal primitive
fields enter the panel. Retrospective pattern labels and forward outcomes are
written to separate audit files and never feed the state assignment.
"""
from __future__ import annotations
import argparse,csv,json
from pathlib import Path

def read_csv(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def write_csv(path,rows,fields=None):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    if fields is None:
        fields=[]
        for r in rows:
            for k in r:
                if k not in fields: fields.append(k)
    with p.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader();w.writerows(rows)

def num(row,key):
    v=row.get(key,"")
    return None if v in ("",None,"NaN","nan") else float(v)

def validate_axis(rows,key,name):
    ds=[r[key] for r in rows]
    if not ds or ds!=sorted(ds) or len(ds)!=len(set(ds)):
        raise ValueError(name+" dates must be nonempty, unique and ascending")
    return ds

def build_panel(weekly,features,parent,causal_events,retrospective_labels):
    dates=validate_axis(weekly,"period","weekly")
    if validate_axis(features,"date","features")!=dates:
        raise ValueError("weekly/features date axes misaligned")
    if validate_axis(parent,"week_date","parent")!=dates:
        raise ValueError("weekly/parent date axes misaligned")
    bars={r["period"]:r for r in weekly}
    fts={r["date"]:r for r in features}
    prs={r["week_date"]:r for r in parent}
    event_map={d:[] for d in dates}
    for e in causal_events:
        d=e.get("first_available_week","")
        if d not in event_map: raise ValueError("causal event known date outside weekly axis")
        typ=e.get("event_type","")
        if typ not in ("SWING_LOW_CONFIRMED","SWING_HIGH_CONFIRMED","BREAKOUT_UP","BREAKDOWN_DOWN"):
            raise ValueError("non-causal or unsupported primitive in causal event input: "+typ)
        event_map[d].append(e)
    # Retrospective labels are counted for a separate leakage audit only.
    retro_dates={}
    for e in retrospective_labels:
        d=e.get("first_available_week","")
        if d:
            retro_dates[d]=retro_dates.get(d,0)+1
    closes=[float(bars[d]["close"]) for d in dates]
    panel=[];outcomes=[]
    for i,d in enumerate(dates):
        b=bars[d];ft=fts[d];pr=prs[d];close=closes[i]
        ema200=num(ft,"ema200")
        dd_high=max(closes[max(0,i-103):i+1])
        dd=(close/dd_high-1)*100 if dd_high else None
        vs200=(close/ema200-1)*100 if ema200 else None
        ema120=num(ft,"ema120")
        ema120_slope=((ema120/num(fts[dates[i-13]],"ema120")-1)*100
                      if i>=13 and ema120 is not None and num(fts[dates[i-13]],"ema120") else None)
        regime=pr.get("confirmed_parent_regime","UNCONFIRMED")
        if regime=="BEAR_REGIME" and ((dd is not None and dd<=-30) or (vs200 is not None and vs200<=-20)):
            coarse="BEAR_DEEP_DRAWDOWN"
        elif regime=="TOP_TRANSITION": coarse="TOP_TRANSITION"
        elif regime=="BULL_REGIME": coarse="BULL_ENVIRONMENT"
        elif regime=="BEAR_REGIME": coarse="BEAR_ENVIRONMENT"
        elif regime=="NEUTRAL": coarse="NEUTRAL_CANDIDATE"
        else: coarse="UNCONFIRMED_OR_INSUFFICIENT"
        evs=event_map[d]
        types=sorted({e["event_type"] for e in evs})
        panel.append({
          "week_date":d,"week_end":b.get("end",""),"weekly_close":f"{close:.6f}",
          "asof_data_cutoff":b.get("end",d),"asof_timestamp_basis":"WEEK_END_CLOSE","parent_candidate_environment":pr.get("candidate_environment",""),
          "parent_candidate_streak_weeks":pr.get("candidate_streak_weeks",""),
          "confirmed_parent_regime":regime,"parent_episode_id":pr.get("parent_episode_id",""),
          "parent_episode_start":pr.get("parent_episode_start",""),
          "coarse_combined_state_descriptive_only":coarse,
          "drawdown_104w_pct":"" if dd is None else f"{dd:.6f}",
          "close_vs_ema200_pct":"" if vs200 is None else f"{vs200:.6f}",
          "close_vs_ema20_pct":ft.get("close_vs_ema20_pct",""),
          "close_vs_ema40_pct":ft.get("close_vs_ema40_pct",""),
          "close_vs_ema120_pct":ft.get("close_vs_ema120_pct",""),
          "ema20_slope_4w_pct":ft.get("ema20_slope_4w",""),
          "ema40_slope_8w_pct":ft.get("ema40_slope_8w",""),
          "ema60_slope_13w_pct":ft.get("ema60_slope_13w",""),
          "ema120_slope_13w_pct":"" if ema120_slope is None else f"{ema120_slope:.6f}",
          "ema_stack_20_40_60_120":("BULL_STACK" if all(num(ft,k) is not None for k in ("ema20","ema40","ema60","ema120")) and num(ft,"ema20")>num(ft,"ema40")>num(ft,"ema60")>num(ft,"ema120") else
             "BEAR_STACK" if all(num(ft,k) is not None for k in ("ema20","ema40","ema60","ema120")) and num(ft,"ema20")<num(ft,"ema40")<num(ft,"ema60")<num(ft,"ema120") else "MIXED_OR_INSUFFICIENT"),
          "causal_event_types":";".join(types),
          "causal_event_count":len(evs),
          "causal_event_details":json.dumps(evs,ensure_ascii=False,separators=(",",":")),
          "retrospective_label_count_excluded":retro_dates.get(d,0),
          "retrospective_labels_used_as_features":False,
          "future_data_used_for_state":False,
          "status":"AS_OF_DESCRIPTIVE_NOT_CALIBRATED"
        })
        for h in (4,13,26,52):
            j=i+h;complete=j<len(dates)
            future=weekly[i+1:j+1] if complete else weekly[i+1:]
            outcomes.append({
              "week_date":d,"horizon_weeks":h,
              "forward_return_pct":f"{(closes[j]/close-1)*100:.6f}" if complete else "",
              "observed_weeks":min(h,len(dates)-1-i),"right_censored":not complete,
              "mfe_pct":f"{(max(float(x['high']) for x in future)/close-1)*100:.6f}" if future else "",
              "mae_pct":f"{(min(float(x['low']) for x in future)/close-1)*100:.6f}" if future else "",
              "label_is_future_outcome_not_feature":True
            })
    # Retrospective labels remain in their own file with an explicit exclusion marker.
    retro=[]
    for e in retrospective_labels:
        x=dict(e);x["retrospective_only"]=True;x["eligible_for_live_state_features"]=False
        retro.append(x)
    return panel,outcomes,retro

def main():
    p=argparse.ArgumentParser()
    for a in ("weekly","features","parent","causal-events","retrospective-labels","out-panel","outcomes","out-retrospective"):
        p.add_argument("--"+a,required=True)
    a=p.parse_args()
    panel,outcomes,retro=build_panel(read_csv(a.weekly),read_csv(a.features),read_csv(a.parent),
      read_csv(a.causal_events),read_csv(a.retrospective_labels))
    write_csv(a.out_panel,panel);write_csv(a.outcomes,outcomes);write_csv(a.out_retrospective,retro)
    print(json.dumps({"status":"PASS_ASOF_PANEL_NO_FUTURE_FEATURE_LEAKAGE",
      "weekly_rows":len(panel),"causal_event_rows":sum(int(x["causal_event_count"]) for x in panel),
      "retrospective_labels_quarantined":len(retro),"forward_outcome_rows":len(outcomes),
      "future_data_used_for_state":False,"retrospective_labels_used_as_features":False,
      "probabilities_calibrated":False},ensure_ascii=False))
if __name__=="__main__":main()
