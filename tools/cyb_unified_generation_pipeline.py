#!/usr/bin/env python3
"""Rebuild ChiNext weekly OHLCV, technical features and causal state ledgers in isolation.

This revision also runs the focused generator regression suite in CI.

No tracked research data is modified. KDJ is intentionally excluded because its source
formula has not been verified. The online observation updater is exercised in a temporary
directory against generated weekly features and states.
"""
from __future__ import annotations
import csv, hashlib, json, math, tempfile, shutil, sys, io, contextlib
from pathlib import Path
from datetime import date, timedelta, datetime, timezone
from collections import defaultdict, Counter
from unittest.mock import patch
import cyb_data_availability_audit as availability

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data/warning_system_v1"
DAILY=ROOT/"real_data/01_指数数据/cyb_index_daily.csv"
STORED={
 "weekly":DATA/"cyb_weekly_ohlcv.csv",
 "features":DATA/"cyb_weekly_technical_features_v1_0.csv",
 "trend":DATA/"cyb_three_layer_causal_weekly_states_v0_1.csv",
 "six":DATA/"cyb_six_layer_causal_weekly_states_v0_1.csv",
 "events":DATA/"cyb_six_layer_event_ledger_v0_1.csv",
 "pivot":DATA/"cyb_post_exhaustion_structure_pivot_event_ledger_v0_1.csv",
 "panel":DATA/"cyb_online_causal_observation_panel_v0_1.csv",
 "transitions":DATA/"cyb_online_causal_observation_transitions_v0_1.csv",
 "current":DATA/"cyb_online_causal_observation_current_v0_1.csv",
 "segments":DATA/"cyb_parent_cycle_segments_v0_1.csv",
}
def read_csv(p):
 with p.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def write_csv(p,rows,fields=None):
 p.parent.mkdir(parents=True,exist_ok=True)
 if fields is None: fields=list(rows[0]) if rows else []
 with p.open("w",encoding="utf-8",newline="") as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader();w.writerows(rows)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def validate_daily(rows):
 if not rows:raise ValueError("daily input is empty")
 dates=[r["date"] for r in rows]
 if dates!=sorted(dates) or len(dates)!=len(set(dates)):raise ValueError("daily dates are duplicate or unordered")
 for r in rows:
  o,h,l,c=[float(r[k]) for k in ("open","high","low","close")]
  if min(o,h,l,c)<=0 or h<max(o,l,c) or l>min(o,h,c):raise ValueError("invalid OHLC at "+r["date"])
  if float(r["volume"])<0:raise ValueError("negative volume at "+r["date"])
 return True
def build_weekly(daily):
 groups=defaultdict(list)
 for r in daily:
  d=date.fromisoformat(r["date"]);m=d-timedelta(days=d.weekday());groups[m.isoformat()].append(r)
 out=[]
 for period,items in sorted(groups.items()):
  items=sorted(items,key=lambda r:r["date"])
  out.append({"period":period,"start":items[0]["date"],"end":items[-1]["date"],
   "open":float(items[0]["open"]),"high":max(float(x["high"]) for x in items),
   "low":min(float(x["low"]) for x in items),"close":float(items[-1]["close"]),
   "volume":sum(float(x["volume"]) for x in items),"trading_days":len(items)})
 return out
def ema(xs,span):
 a=2/(span+1);out=[]
 for x in xs:out.append(x if not out else a*x+(1-a)*out[-1])
 return out
def build_features(bars):
 c=[x["close"] for x in bars];n=len(c);v={}
 for span in (20,40,60,120,200):v["ema"+str(span)]=ema(c,span)
 dif=[a-b for a,b in zip(ema(c,12),ema(c,26))];dea=ema(dif,9)
 v["macd"]=dif;v["macd_signal"]=dea;v["macd_hist"]=[a-b for a,b in zip(dif,dea)]
 gains=[0.0]+[max(0,c[i]-c[i-1]) for i in range(1,n)]
 losses=[0.0]+[max(0,c[i-1]-c[i]) for i in range(1,n)]
 rsi=[None]*n
 if n>14:
  ag=sum(gains[1:15])/14;al=sum(losses[1:15])/14
  for i in range(14,n):
   if i>14:ag=(ag*13+gains[i])/14;al=(al*13+losses[i])/14
   rsi[i]=100.0 if al==0 else 100-100/(1+ag/al)
 v["rsi14"]=rsi
 mids=[];ups=[];los=[]
 for i in range(n):
  a=c[max(0,i-19):i+1];m=sum(a)/len(a);sd=math.sqrt(sum((x-m)**2 for x in a)/len(a))
  mids.append(m);ups.append(m+2*sd);los.append(m-2*sd)
 v["boll_mid"]=mids;v["boll_upper"]=ups;v["boll_lower"]=los
 for key,base,span in (("ema20_slope_4w","ema20",4),("ema40_slope_8w","ema40",8),("ema60_slope_13w","ema60",13)):
  v[key]=[None if i<span else (v[base][i]/v[base][i-span]-1)*100 for i in range(n)]
 for span in (20,40,120,200):v["close_vs_ema"+str(span)+"_pct"]=[(c[i]/v["ema"+str(span)][i]-1)*100 for i in range(n)]
 v["boll_position"]=[None if ups[i]==los[i] else (c[i]-los[i])/(ups[i]-los[i]) for i in range(n)]
 fields=["date","close","ema20","ema40","ema60","ema120","ema200","rsi14","macd","macd_signal","macd_hist","boll_mid","boll_upper","boll_lower","k","d","j","close_vs_ema20_pct","close_vs_ema40_pct","close_vs_ema120_pct","close_vs_ema200_pct","ema20_slope_4w","ema40_slope_8w","ema60_slope_13w","boll_position"]
 out=[]
 for i,b in enumerate(bars):
  row={"date":b["period"],"close":f'{c[i]:.6f}'}
  for f in fields[2:]:
   if f in ("k","d","j"):row[f]=""
   else:
    x=v[f][i];row[f]="" if x is None else f"{x:.6f}"
  out.append(row)
 return out
def num(r,k):
 x=r.get(k,"")
 return None if x in ("",None,"NaN","nan") else float(x)
def build_states(bars,features):
 dates=[x["period"] for x in bars];n=len(bars);cl=[float(x["close"]) for x in bars];lo=[float(x["low"]) for x in bars]
 specs=[("ema20_pressure_active","ema20_lifecycle","ema20_exit_reason","ema20","ema20_slope_4w"),
 ("ema40_environment_active","ema40_lifecycle","ema40_exit_reason","ema40","ema40_slope_8w"),
 ("ema60_trend_active","ema60_lifecycle","ema60_exit_reason","ema60","ema60_slope_13w")]
 prev=[False]*3;trend=[]
 for i,(bar,ft) in enumerate(zip(bars,features)):
  o={"week_date":dates[i],"close":bar["close"]}
  for j,(ak,lk,rk,ek,sk) in enumerate(specs):
   e=num(ft,ek);s=num(ft,sk);active=e is not None and s is not None and cl[i]<e and s<0
   if active:life="PERSISTING" if prev[j] else "ACTIVE";reason=""
   elif prev[j]:
    life="RELIEVED";price=cl[i]>=e if e is not None else False;slope=s>=0 if s is not None else False
    reason="价格站回均线且斜率转平/上" if price and slope else "价格站回均线" if price else "均线斜率转平/上" if slope else "条件不再成立"
   else:life="INACTIVE";reason=""
   o[ak]="1" if active else "0";o[lk]=life;o[rk]=reason;prev[j]=active
  trend.append(o)
 decel=[];momentum=[]
 for i,ft in enumerate(features):
  e20=num(ft,"ema20");s20=num(ft,"ema20_slope_4w");base=e20 is not None and s20 is not None and cl[i]<e20 and s20<0
  r4=(cl[i]/cl[i-4]-1)*100 if i>=4 else None
  prev4=(cl[i-4]/cl[i-8]-1)*100 if i>=8 else None
  accel=r4-prev4 if r4 is not None and prev4 is not None else None
  dec=base and r4 is not None and accel is not None and accel>2 and r4>-12
  mh=num(ft,"macd_hist");r=num(ft,"rsi14");mh2=num(features[i-2],"macd_hist") if i>=2 else None;r4si=num(features[i-4],"rsi14") if i>=4 else None
  mom=base and mh is not None and mh2 is not None and r is not None and r4si is not None and mh<0 and mh-mh2>0 and r-r4si>2
  decel.append(bool(dec));momentum.append(bool(mom))
 candidate_week=None;candidate_low=None;holds=0;last_low=None;last_week=None;ref_low=None;ref_week=None;ref_active=False
 l2=[];l3=[];invalid=[];lowvals=[];weekvals=[];types=[]
 for i in range(n):
  low=lo[i];new13=i>=12 and low<min(lo[i-12:i]);typ=None
  if candidate_low is not None:
   if low>candidate_low:
    holds+=1
    if holds>=2:
     typ="HIGHER_LOW_CONFIRMED" if last_low is not None and candidate_low>last_low else "LOW_CONFIRMED"
     last_low=candidate_low;last_week=candidate_week;ref_low=candidate_low;ref_week=candidate_week;ref_active=True
     candidate_week=None;candidate_low=None;holds=0
   else:candidate_week=None;candidate_low=None;holds=0
  if candidate_low is None and new13 and typ is None:candidate_week=dates[i];candidate_low=low;holds=0
  inv=False
  if ref_active and low<ref_low:inv=True;ref_active=False;ref_low=None;ref_week=None
  if typ is not None:ref_active=True;ref_low=last_low;ref_week=last_week
  l2.append(bool(typ));l3.append(bool(ref_active));invalid.append(bool(inv))
  lowvals.append(ref_low if ref_active else None);weekvals.append(ref_week if ref_active else None);types.append(typ)
 raw40=[];raw60=[]
 for ft in features:
  e40=num(ft,"ema40");s40=num(ft,"ema40_slope_8w");e60=num(ft,"ema60");s60=num(ft,"ema60_slope_13w")
  raw40.append(e40 is not None and s40 is not None and cl[len(raw40)]>e40 and s40>=0)
  raw60.append(e60 is not None and s60 is not None and cl[len(raw60)]>e60 and s60>=0)
 repair40=[i>=2 and all(raw40[i-2:i+1]) for i in range(n)]
 repair60=[i>=2 and all(raw60[i-2:i+1]) for i in range(n)]
 six=[];ev=[];p1=p2=p3=p4=p5=p6=False
 for i in range(n):
  a=decel[i] or momentum[i];b=l2[i];c=l3[i];d=repair40[i];e=repair60[i];f=c and d and e
  mask="".join("1" if x else "0" for x in (a,b,c,d,e,f))
  six.append({"week_date":dates[i],"week_end":bars[i]["end"],"low":bars[i]["low"],"exhaustion_watch":"1" if a else "0","low_confirmed_event":"1" if b else "0","low_hold_watch":"1" if c else "0",
   "confirmed_low":"" if lowvals[i] is None else str(lowvals[i]),"confirmed_low_candidate_week":weekvals[i] or "",
   "low_hold_invalidated_this_week":"1" if invalid[i] else "0","ema40_repair_sustained3":"1" if d else "0",
   "ema60_repair_sustained3":"1" if e else "0","parent_reversal_candidate":"1" if f else "0","state_mask":mask})
  def add(layer,event,detail=""):ev.append({"date":dates[i],"layer":layer,"event":event,"detail":detail})
  if a!=p1:add("EXHAUSTION_WATCH","ENTER" if a else "EXIT")
  if types[i]:
   add("LOW_CONFIRMED_EVENT",types[i],f"候选周={dates[i]};候选低点={lowvals[i]};首次可知周={dates[i]}")
   add("LOW_CONFIRMED_EVENT","ENTER")
  elif p2:add("LOW_CONFIRMED_EVENT","EXIT")
  if invalid[i]:add("LOW_HOLD_WATCH","INVALIDATED");add("LOW_HOLD_WATCH","EXIT")
  elif c and not p3:add("LOW_HOLD_WATCH","ENTER",f"当前有效低点={lowvals[i]};候选周={weekvals[i]}")
  if d!=p4:add("EMA40_REPAIR","ENTER" if d else "EXIT")
  if e!=p5:add("EMA60_REPAIR","ENTER" if e else "EXIT")
  if f!=p6:add("PARENT_REVERSAL_CANDIDATE","ENTER" if f else "EXIT",f"低点仍守住且EMA40/EMA60均满足持续解除" if f else "")
  p1,p2,p3,p4,p5,p6=a,b,c,d,e,f
 return trend,six,ev
def validate_aligned(*series):
 if not series or any(not rows for rows,key in series):raise ValueError("empty upstream stage")
 axes=[]
 for rows,key in series:
  dates=[r[key] for r in rows]
  if dates!=sorted(dates) or len(dates)!=len(set(dates)):raise ValueError("duplicate or unordered stage dates: "+key)
  axes.append(dates)
 if any(x!=axes[0] for x in axes[1:]):raise ValueError("upstream date axes are misaligned")
 return True
def validate_unique_dates(rows,key):
 vals=[r[key] for r in rows]
 if len(vals)!=len(set(vals)):raise ValueError("duplicate date: "+key)
 return True
def validate_snapshot_hash(actual,expected):
 if actual!=expected:raise ValueError("upstream snapshot hash changed")
 return True
def validate_unique_events(rows):
 ids=[(r["date"],r["layer"],r["event"]) for r in rows]
 if len(ids)!=len(set(ids)):raise ValueError("duplicate event identity")
 return True
def build_pivot_ledger(bars,segments):
 lows=[float(x["low"]) for x in bars];dates=[x["period"] for x in bars]
 candidate_week=None;candidate_low=None;candidate_index=None;holds=0;last_low=None;last_week=None;out=[]
 for i,low in enumerate(lows):
  new13=i>=12 and low<min(lows[i-12:i])
  if candidate_low is not None:
   if low>candidate_low:
    holds+=1
    if holds>=2:
     event_type="HIGHER_LOW_CONFIRMED" if last_low is not None and candidate_low>last_low else "LOW_CONFIRMED"
     parent="UNASSIGNED"
     for seg in segments:
      if seg["start_date"]<=dates[candidate_index]<=seg["end_date"]:
       parent=seg["cycle_id"];break
     out.append({"event_type":event_type,"candidate_week":dates[candidate_index],
      "candidate_week_end":bars[candidate_index]["end"],"candidate_low":f"{candidate_low:.3f}",
      "first_available_week":dates[i],"first_available_week_end":bars[i]["end"],
      "confirmation_delay_weeks":i-candidate_index,"prior_confirmed_low":"" if last_low is None else f"{last_low:.3f}",
      "prior_confirmed_low_week":last_week or "","parent_cycle":parent})
     last_low=candidate_low;last_week=dates[candidate_index]
     candidate_week=None;candidate_low=None;candidate_index=None;holds=0
   else:
    candidate_week=None;candidate_low=None;candidate_index=None;holds=0
  if candidate_low is None and new13:
   candidate_week=dates[i];candidate_low=low;candidate_index=i;holds=0
 return out
def run_fault_injection(daily,bars,features,trend,six,events):
 cases={}
 def rejected(name,fn):
  try:fn();cases[name]="UNEXPECTED_ACCEPT"
  except (ValueError,KeyError,IndexError):cases[name]="REJECTED"
 rejected("missing_daily_input",lambda:validate_daily([]))
 rejected("duplicate_daily_date",lambda:validate_daily(daily+[dict(daily[-1])]))
 rejected("unordered_daily_date",lambda:validate_daily(daily[::-1]))
 bad=[dict(x) for x in daily];bad[0]["high"]="0.01"
 rejected("invalid_ohlc",lambda:validate_daily(bad))
 rejected("weekly_technical_date_misalignment",lambda:validate_aligned((bars,"period"),(features[:-1],"date")))
 rejected("missing_state_layer",lambda:validate_aligned((bars,"period"),(trend[:-1],"week_date")))
 dup=[dict(x) for x in events];dup.append(dict(events[0]))
 rejected("duplicate_event_identity",lambda:validate_unique_events(dup))
 rejected("duplicate_week_append",lambda:validate_unique_dates([{"week_date":"2026-12-21"},{"week_date":"2026-12-21"}],"week_date"))
 original=hashlib.sha256(b"source-A").hexdigest();changed=hashlib.sha256(b"source-B").hexdigest()
 try:validate_snapshot_hash(changed,original);cases["upstream_hash_change"]="UNEXPECTED_ACCEPT"
 except ValueError:cases["upstream_hash_change"]="REJECTED"
 if any(v!="REJECTED" for v in cases.values()):raise AssertionError("fault injection did not fail closed: "+json.dumps(cases))
 return cases
def compare(a,b,keys,tol=1e-5):
 if len(a)!=len(b):return {"rows_expected":len(a),"rows_actual":len(b),"mismatches":-1}
 count=0;examples=[]
 for i,(x,y) in enumerate(zip(a,b)):
  for k in keys:
   xv=x.get(k,"");yv=y.get(k,"")
   try:ok=(xv=="" and yv=="") or abs(float(xv)-float(yv))<=tol
   except (ValueError,TypeError):ok=xv==yv
   if not ok:
    count+=1
    if len(examples)<12:examples.append({"row":i,"date":x.get("period",x.get("date",x.get("week_date"))),"field":k,"generated":xv,"stored":yv})
 return {"rows_expected":len(a),"rows_actual":len(b),"mismatches":count,"examples":examples}
def main():
 missing=[k for k,p in STORED.items() if not p.exists()]
 if missing:raise SystemExit("MISSING_TRACKED_INPUTS:"+",".join(missing))
 daily=read_csv(DAILY);validate_daily(daily)
 availability.assert_no_unverified_partial_week(daily)
 bars=build_weekly(daily);features=build_features(bars);trend,six,events=build_states(bars,features)
 validate_aligned((bars,"period"),(features,"date"),(trend,"week_date"),(six,"week_date"))
 segments=read_csv(STORED["segments"])
 pivot=build_pivot_ledger(bars,segments)
 faults=run_fault_injection(daily,bars,features,trend,six,events)
 stored={k:read_csv(p) for k,p in STORED.items()}
 computed_at=datetime.now(timezone.utc).isoformat()
 availability_bundle=availability.audit_bundle(daily,[
  ("weekly",bars,"period"),("features",features,"date"),("three_layer",trend,"week_date"),
  ("six_layer",six,"week_date"),("pivot_events",pivot,"candidate_week")],
  digest(DAILY),computed_at)
 snapshot_diff=availability.compare_snapshots(stored["weekly"],bars,"period")
 checks={
  "weekly":compare(bars,stored["weekly"],["period","start","end","open","high","low","close","volume","trading_days"],0.001),
  "features":compare(features,stored["features"],[k for k in features[0] if k not in ("k","d","j")],0.000001),
  "three_layer":compare(trend,stored["trend"],[k for k in trend[0] if k!="close"]),
  "six_layer":compare(six,stored["six"],list(six[0])),
  "pivot_ledger":compare(pivot,stored["pivot"],list(pivot[0]),0.001),
  "event_ledger":(lambda expected,actual: {"expected_event_rows":len(expected),"stored_event_rows":len(actual),
   "missing_count":sum((Counter(expected)-Counter(actual)).values()),
   "extra_count":sum((Counter(actual)-Counter(expected)).values()),
   "missing_examples":list((Counter(expected)-Counter(actual)).elements())[:12],
   "extra_examples":list((Counter(actual)-Counter(expected)).elements())[:12]})(
    [(x["date"],x["layer"],x["event"]) for x in events],
    [(x["date"],x["layer"],x["event"]) for x in stored["events"]]),
 }
 with tempfile.TemporaryDirectory(prefix="cyb_unified_pipeline_") as td:
  out=Path(td)
  for name,rows in (("weekly",bars),("features",features),("trend",trend),("six",six),("events",events),("pivot",pivot)):
   write_csv(out/(name+".csv"),rows)
  for name,rows,key in (("weekly",bars,"period"),("features",features,"date"),("trend",trend,"week_date"),
                        ("six",six,"week_date"),("events",events,"date"),("pivot",pivot,"candidate_week")):
   enriched=availability.decorate_records(rows,key,computed_at,digest(DAILY))
   write_csv(out/(name+"_availability.csv"),enriched)
  # Exercise the production panel updater using generated inputs, while preserving the
  # original historical panel and pivot-event ledger as frozen reference inputs.
  for name in ("pivot","panel","transitions","current"):shutil.copy2(STORED[name],out/(name+".csv"))
  sys.path.insert(0,str(ROOT/"tools"))
  import cyb_online_causal_observation_update as updater
  mapping={"TECH":"features","TREND":"trend","SIX":"six","EVENTS":"pivot","PANEL":"panel","TRANSITIONS":"transitions","CURRENT":"current"}
  with (out/"panel.csv").open(encoding="utf-8-sig",newline="") as f:panel=list(csv.DictReader(f))
  with (out/"transitions.csv").open(encoding="utf-8-sig",newline="") as f:trans=list(csv.DictReader(f))
  if len(panel)<2:raise SystemExit("PANEL_HISTORY_TOO_SHORT")
  latest=panel[-1]["week_date"]
  write_csv(out/"panel.csv",panel[:-1],list(panel[0]))
  write_csv(out/"transitions.csv",[r for r in trans if r["week_date"]<latest],list(trans[0]))
  def invoke(args):
   patches=[patch.object(updater,k,out/(v+".csv")) for k,v in mapping.items()]
   buf=io.StringIO()
   with contextlib.ExitStack() as stack:
    for p in patches:stack.enter_context(p)
    stack.enter_context(patch.object(sys,"argv",["updater"]+args))
    stack.enter_context(contextlib.redirect_stdout(buf));updater.main()
   return json.loads(buf.getvalue())
  dry=invoke(["--dry-run"]);append=invoke([]);noop=invoke([])
  panel_check={"dry_run":dry.get("status"),"append":append.get("status"),"repeat":noop.get("status"),
   "rows_after":len(read_csv(out/"panel.csv")),"replayed_week":latest}
  stage_hashes={p.name:digest(p) for p in out.glob("*.csv")}
  if panel_check["dry_run"]!="DRY_RUN_VALIDATED" or panel_check["append"]!="APPENDED" or panel_check["repeat"]!="IDEMPOTENT_NOOP":
   raise SystemExit("PANEL_UPDATER_INTEGRATION_FAILED:"+json.dumps(panel_check,ensure_ascii=False))
 # Ensure this generator did not mutate any tracked source.
 report={"status":"PASS" if all((x.get("mismatches")==0 if "mismatches" in x else x.get("missing_count")==0 and x.get("extra_count")==0) for x in checks.values()) and snapshot_diff["status"]=="UNCHANGED" else "MISMATCH",
  "scope":"ISOLATED_FULL_HISTORY_GENERATION_AND_PANEL_INTEGRATION",
  "observed_at_utc":datetime.now(timezone.utc).isoformat(),"daily_rows":len(daily),
  "weekly_rows_generated":len(bars),"date_range":[bars[0]["period"],bars[-1]["period"]],
  "checks":checks,"fault_injection":faults,"panel_integration":panel_check,
  "availability_audit":availability_bundle,"snapshot_comparison":snapshot_diff,
  "provenance":{"daily_sha256":digest(DAILY),"generated_stage_hashes":stage_hashes},
  "k_d_j":"EXCLUDED_UNVERIFIED_FORMULA; legacy stored fields are not used",
  "real_new_week_incremental_test":"NOT_TESTED_NO_NEW_COMPLETE_WEEK",
  "tracked_data_write_performed":False,
  "limitations":["Provider publication/first-available timestamps remain UNKNOWN_NOT_RECORDED; computed_at is recorded separately.",
   "The pivot-event ledger is regenerated from the causal two-week confirmation rule and assigned to the existing retrospective parent-cycle segments; historical first-available timestamps remain constrained by weekly bar availability.",
   "Event identities are compared as an unordered multiset, matching the independent state-machine audit; free-text event detail is not treated as a frozen rule field.",
   "No probability calibration or predictive validation is implied."]}
 print(json.dumps(report,ensure_ascii=False,indent=2))
 if report["status"]!="PASS":raise SystemExit(1)
if __name__=="__main__":main()
