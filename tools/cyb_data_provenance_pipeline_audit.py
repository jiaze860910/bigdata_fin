#!/usr/bin/env python3
"""Read-only source provenance and isolated end-to-end replay audit."""
import csv, hashlib, json, shutil, sys, tempfile, contextlib, io
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data/warning_system_v1"
FILES={
 "daily_raw":ROOT/"real_data/01_指数数据/cyb_index_daily.csv",
 "weekly_ohlcv":DATA/"cyb_weekly_ohlcv.csv",
 "weekly_features":DATA/"cyb_weekly_technical_features_v1_0.csv",
 "three_layer_states":DATA/"cyb_three_layer_causal_weekly_states_v0_1.csv",
 "six_layer_states":DATA/"cyb_six_layer_causal_weekly_states_v0_1.csv",
 "six_layer_events":DATA/"cyb_six_layer_event_ledger_v0_1.csv",
 "pivot_events":DATA/"cyb_post_exhaustion_structure_pivot_event_ledger_v0_1.csv",
 "observation_panel":DATA/"cyb_online_causal_observation_panel_v0_1.csv",
 "observation_transitions":DATA/"cyb_online_causal_observation_transitions_v0_1.csv",
 "observation_current":DATA/"cyb_online_causal_observation_current_v0_1.csv",
}
def read_csv(p):
 with p.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def date_key(name,rows):
 keys={"daily_raw":"date","weekly_ohlcv":"period","weekly_features":"date",
       "three_layer_states":"week_date","six_layer_states":"week_date",
       "six_layer_events":"date","pivot_events":"first_available_week",\n       "observation_panel":"week_date","observation_transitions":"week_date","observation_current":"week_date"}
 k=keys.get(name)
 return [r[k] for r in rows] if k and rows else []
def check_unique_order(name,dates):
 if not dates:return [name+": empty date series"]
 problems=[]
 if dates!=sorted(dates):problems.append(name+": dates are not ascending")
 if len(dates)!=len(set(dates)):problems.append(name+": duplicate dates")
 return problems
def validate(paths):
 rows={k:read_csv(v) for k,v in paths.items()}
 problems=[]
 for k in ("daily_raw","weekly_ohlcv","weekly_features","three_layer_states","six_layer_states","observation_panel"):
  problems.extend(check_unique_order(k,date_key(k,rows[k])))
 aligned=[date_key(k,rows[k]) for k in ("weekly_ohlcv","weekly_features","three_layer_states","six_layer_states")]
 if len(set(tuple(x) for x in aligned))!=1:problems.append("weekly upstream date axes are not identical")
 if date_key("observation_panel",rows["observation_panel"])!=aligned[0]:
  problems.append("observation panel does not cover the same weekly date axis")
 daily_last=rows["daily_raw"][-1]["date"] if rows["daily_raw"] else ""
 weekly_last=rows["weekly_ohlcv"][-1]["end"] if rows["weekly_ohlcv"] else ""
 if daily_last!=weekly_last:problems.append("latest daily trading date does not match latest weekly bar end")
 if rows["observation_current"]:
  if len(rows["observation_current"])!=1:problems.append("current snapshot must contain exactly one row")
  elif rows["observation_current"][0]["week_date"]!=aligned[0][-1]:
   problems.append("current snapshot date differs from latest weekly date")
 return rows,problems
def call_updater(paths,argv):
 sys.path.insert(0,str(ROOT/"tools"))
 import cyb_online_causal_observation_update as updater
 mapping={"TECH":"weekly_features","TREND":"three_layer_states","SIX":"six_layer_states",
          "EVENTS":"pivot_events","PANEL":"observation_panel",
          "TRANSITIONS":"observation_transitions","CURRENT":"observation_current"}
 patches=[patch.object(updater,k,paths[v]) for k,v in mapping.items()]
 output=io.StringIO()
 with contextlib.ExitStack() as stack:
  for p in patches:stack.enter_context(p)
  stack.enter_context(patch.object(sys,"argv",["updater"]+argv))
  stack.enter_context(contextlib.redirect_stdout(output))
  updater.main()
 return json.loads(output.getvalue())
def main():
 missing=[k for k,p in FILES.items() if not p.exists()]
 if missing:raise SystemExit("MISSING_INPUTS: "+",".join(missing))
 rows,problems=validate(FILES)
 if problems:raise SystemExit("SOURCE_VALIDATION_FAILED: "+"; ".join(problems))
 latest=rows["weekly_ohlcv"][-1]["period"]
 manifest=[]
 for name,p in FILES.items():
  rs=rows[name];dates=date_key(name,rs)
  manifest.append({"source":name,"path":str(p.relative_to(ROOT)),"sha256":sha(p),
    "rows":len(rs),"first_date":dates[0] if dates else None,"last_date":dates[-1] if dates else None,
    "release_timestamp":"UNKNOWN_NOT_RECORDED"})
 snapshot_payload=json.dumps(manifest,sort_keys=True,separators=(",",":")).encode()
 snapshot_id=hashlib.sha256(snapshot_payload).hexdigest()
 # Isolated replay: roll the panel back one genuine completed week and replay the latest real week.
 with tempfile.TemporaryDirectory(prefix="cyb_pipeline_") as td:
  td=Path(td);isolated={}
  for name,p in FILES.items():
   q=td/(name+".csv");shutil.copy2(p,q);isolated[name]=q
  panel=read_csv(isolated["observation_panel"])
  transitions=read_csv(isolated["observation_transitions"])
  if len(panel)<2:raise SystemExit("INSUFFICIENT_PANEL_HISTORY_FOR_REPLAY")
  panel_latest=panel[-1]["week_date"]
  replay_week=panel[-1]
  if panel_latest!=latest:raise SystemExit("PANEL_LATEST_MISMATCH")
  # Restore a prior snapshot consistently; this is an isolated replay, not a fabricated market week.
  with isolated["observation_panel"].open("w",encoding="utf-8",newline="") as f:
   w=csv.DictWriter(f,fieldnames=list(panel[0]));w.writeheader();w.writerows(panel[:-1])
  with isolated["observation_transitions"].open("w",encoding="utf-8",newline="") as f:
   w=csv.DictWriter(f,fieldnames=list(transitions[0]) if transitions else []);w.writeheader()
   w.writerows([r for r in transitions if r["week_date"]<latest])
  before={k:sha(p) for k,p in isolated.items()}
  dry=call_updater(isolated,["--dry-run"])
  after_dry={k:sha(p) for k,p in isolated.items()}
  if dry.get("status")!="DRY_RUN_VALIDATED" or before!=after_dry:
   raise SystemExit("ISOLATED_DRY_RUN_FAILED")
  appended=call_updater(isolated,[])
  panel_after=read_csv(isolated["observation_panel"])
  if appended.get("status")!="APPENDED" or len(panel_after)!=len(panel) or panel_after[-1]["week_date"]!=latest:
   raise SystemExit("ISOLATED_REPLAY_APPEND_FAILED")
  post_append={k:sha(p) for k,p in isolated.items()}
  noop=call_updater(isolated,[])
  if noop.get("status")!="IDEMPOTENT_NOOP" or post_append!={k:sha(p) for k,p in isolated.items()}:
   raise SystemExit("ISOLATED_IDEMPOTENCY_FAILED")
  replay={"status":"PASS","replayed_week":latest,"dry_run":dry["status"],
          "isolated_append":appended["status"],"panel_rows_before":len(panel)-1,
          "panel_rows_after":len(panel_after),"idempotent_repeat":noop["status"],
          "tracked_source_files_unchanged":True}
  # Fault injection: a misaligned upstream date must stop without changing any isolated files.
  fault=td/"fault_six.csv";shutil.copy2(isolated["six_layer_states"],fault)
  fault_rows=read_csv(fault);last=fault_rows[-1]
  last["week_date"]=fault_rows[-2]["week_date"]
  with fault.open("w",encoding="utf-8",newline="") as f:
   w=csv.DictWriter(f,fieldnames=list(fault_rows[0]));w.writeheader();w.writerows(fault_rows)
  fault_paths=dict(isolated);fault_paths["six_layer_states"]=fault
  fault_before={k:sha(p) for k,p in fault_paths.items()}
  try:
   _,fault_problems=validate(fault_paths)
   if not fault_problems:raise SystemExit("FAULT_INJECTION_NOT_DETECTED")
  except Exception as e:
   raise
  if fault_before!={k:sha(p) for k,p in fault_paths.items()}:raise SystemExit("FAULT_TEST_MUTATED_INPUTS")
  replay["misaligned_date_fault"]="REJECTED_BEFORE_UPDATE"
 # Verify the tracked repository inputs were not modified by this audit.
 final_hashes={name:sha(p) for name,p in FILES.items()}
 if final_hashes!={x["source"]:x["sha256"] for x in manifest}:raise SystemExit("SOURCE_HASH_CHANGED_DURING_AUDIT")
 report={"status":"PASS","scope":"READ_ONLY_SOURCE_PROVENANCE_AND_ISOLATED_REPLAY",
  "observed_at_utc":datetime.now(timezone.utc).isoformat(),"snapshot_id_sha256":snapshot_id,
  "weekly_rows":len(rows["weekly_ohlcv"]),"daily_rows":len(rows["daily_raw"]),
  "daily_last_trading_date":rows["daily_raw"][-1]["date"],"latest_week":latest,
  "latest_week_end":rows["weekly_ohlcv"][-1]["end"],
  "provider_release_time":"UNKNOWN_NOT_RECORDED","data_first_available_time":"UNKNOWN_NOT_RECORDED",
  "sources":manifest,"isolated_pipeline":replay,"repository_inputs_unchanged":True,
  "limitations":["The current stored weekly technical/state files are independently audited in their dedicated rebuild checks; this script does not replace their source generators.",
  "Provider publication and historical first-available timestamps remain unverified.",
  "No future week was fabricated; replay uses the latest genuine completed week in the repository snapshot.",
  "No repository data file was written or appended."]}
 print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
