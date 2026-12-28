#!/usr/bin/env python3
"""Read-only independent consistency audit for the historical causal observation panel."""
import csv, json, math
from pathlib import Path
from datetime import date
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/"data/warning_system_v1"
FILES={
 "panel":D/"cyb_online_causal_observation_panel_v0_1.csv",
 "tech":D/"cyb_weekly_technical_features_v1_0.csv",
 "trend":D/"cyb_three_layer_causal_weekly_states_v0_1.csv",
 "six":D/"cyb_six_layer_causal_weekly_states_v0_1.csv",
 "events":D/"cyb_post_exhaustion_structure_pivot_event_ledger_v0_1.csv",
}
def load(path):
 with path.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def f(v):
 try:return float(v) if v not in ("",None) else None
 except (TypeError,ValueError):return None
def flag(v):return int(str(v or "0").strip() in ("1","1.0","True","true"))
def eq(a,b,tol=1e-5):
 if a is None or b is None:return a is None and b is None
 return math.isclose(a,b,rel_tol=tol,abs_tol=tol)
def main():
 p,t,tr,s,e=[load(FILES[k]) for k in ("panel","tech","trend","six","events")]
 tm={x["date"]:x for x in t}; trm={x["week_date"]:x for x in tr}; sm={x["week_date"]:x for x in s}
 em={}
 for x in e: em.setdefault(x["first_available_week"],[]).append(x)
 errs=[]; checked=0
 def check(ok,week,field,expected,actual):
  if not ok and len(errs)<100:errs.append({"week":week,"field":field,"expected":expected,"actual":actual})
 prev=None
 for r in p:
  w=r["week_date"]; checked+=1
  if w not in tm or w not in trm or w not in sm:
   check(False,w,"source_week","present in all three inputs", "missing");continue
  a,b,c=tm[w],trm[w],sm[w]
  for field,expected in [("weekly_close",f(a["close"])),("week_low",f(c["low"])),
    ("rsi14",f(a["rsi14"])),("macd_hist",f(a["macd_hist"])),
    ("ema20_pressure_active",flag(b["ema20_pressure_active"])),
    ("ema40_environment_active",flag(b["ema40_environment_active"])),
    ("ema60_trend_active",flag(b["ema60_trend_active"])),
    ("ema40_repair_sustained3",flag(c["ema40_repair_sustained3"])),
    ("ema60_repair_sustained3",flag(c["ema60_repair_sustained3"])),
    ("parent_reversal_candidate",flag(c["parent_reversal_candidate"]))]:
   actual=f(r.get(field)) if field not in ("weekly_close","week_low","rsi14","macd_hist") else f(r.get(field))
   check(eq(actual,expected) if isinstance(expected,float) or expected is None else actual==expected,w,field,expected,actual)
  breadth=sum(flag(b[k]) for k in ("ema20_pressure_active","ema40_environment_active","ema60_trend_active"))
  check(f(r["trend_pressure_layer_count"])==breadth,w,"trend_pressure_layer_count",breadth,r["trend_pressure_layer_count"])
  eligible=[x for x in e if x["first_available_week"]<=w]
  ref=max(eligible,key=lambda x:x["first_available_week"]) if eligible else None
  for field,expected in [
   ("reference_candidate_week",ref["candidate_week"] if ref else ""),
   ("reference_available_week",ref["first_available_week"] if ref else ""),
   ("reference_low",f(ref["candidate_low"]) if ref else None),
   ("reference_type",ref["event_type"] if ref else "")]:
   actual=r.get(field,"")
   if isinstance(expected,float) or expected is None:check(eq(f(actual),expected),w,field,expected,f(actual))
   else:check(actual==expected,w,field,expected,actual)
  if ref:
   age=(date.fromisoformat(w)-date.fromisoformat(ref["first_available_week"])).days//7
   check(f(r["reference_age_weeks"])==age,w,"reference_age_weeks",age,r["reference_age_weeks"])
   low=f(c["low"]);ref_low=f(ref["candidate_low"])
   lb=(low/ref_low-1)*100 if low is not None and ref_low else None
   closebuf=(f(a["close"])/ref_low-1)*100 if f(a["close"]) is not None and ref_low else None
   check(eq(f(r["low_buffer_pct"]),lb),w,"low_buffer_pct",lb,f(r["low_buffer_pct"]))
   check(eq(f(r["close_buffer_pct"]),closebuf),w,"close_buffer_pct",closebuf,f(r["close_buffer_pct"]))
   band=int(lb is not None and 0<=lb<=2)
   check(f(r["within_2pct_band"])==band,w,"within_2pct_band",band,r["within_2pct_band"])
  else:
   check(r["reference_status"]=="NO_REFERENCE",w,"reference_status","NO_REFERENCE",r["reference_status"])
  if prev:
   expected_lowlower=int(f(c["low"]) is not None and f(prev["week_low"]) is not None and f(c["low"])<f(prev["week_low"]))
   check(f(r["lower_low_vs_prior_week"])==expected_lowlower,w,"lower_low_vs_prior_week",expected_lowlower,r["lower_low_vs_prior_week"])
   rd=f(a["rsi14"])-f(tm[prev["week_date"]]["rsi14"]) if f(a["rsi14"]) is not None and f(tm[prev["week_date"]]["rsi14"]) is not None else None
   md=f(a["macd_hist"])-f(tm[prev["week_date"]]["macd_hist"]) if f(a["macd_hist"]) is not None and f(tm[prev["week_date"]]["macd_hist"]) is not None else None
   check(eq(f(r["rsi_change_1w"]),rd),w,"rsi_change_1w",rd,f(r["rsi_change_1w"]))
   check(eq(f(r["macd_hist_change_1w"]),md),w,"macd_hist_change_1w",md,f(r["macd_hist_change_1w"]))
  prev=r
 dates=[r["week_date"] for r in p]
 check_all=dates==sorted(dates) and len(dates)==len(set(dates))
 result={"status":"PASS" if not errs and check_all else "FAIL","rows_checked":checked,
  "source_rows":{"technical":len(t),"trend":len(tr),"six_layer":len(s),"pivot_events":len(e)},
  "panel_range":[dates[0],dates[-1]] if dates else [],"dates_ordered_unique":check_all,
  "mismatch_count":len(errs),"first_mismatches":errs[:30]}
 print(json.dumps(result,ensure_ascii=False,indent=2))
 if result["status"]!="PASS":raise SystemExit(1)
if __name__=="__main__":main()
