#!/usr/bin/env python3
"""Read-only lineage and freshness audit for the ChiNext causal observation inputs."""
import csv, json
from datetime import date, datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
D=ROOT/"data/warning_system_v1"
FILES={
 "daily":ROOT/"real_data/01_指数数据/cyb_index_daily.csv",
 "weekly_ohlcv":D/"cyb_weekly_ohlcv.csv",
 "technical":D/"cyb_weekly_technical_features_v1_0.csv",
 "trend":D/"cyb_three_layer_causal_weekly_states_v0_1.csv",
 "six_layer":D/"cyb_six_layer_causal_weekly_states_v0_1.csv",
 "pivot_events":D/"cyb_post_exhaustion_structure_pivot_event_ledger_v0_1.csv",
 "panel":D/"cyb_online_causal_observation_panel_v0_1.csv",
 "transitions":D/"cyb_online_causal_observation_transitions_v0_1.csv",
 "current":D/"cyb_online_causal_observation_current_v0_1.csv",
}
STATUS=ROOT/"docs/data/update_status.json"
OLD_WORKFLOW=ROOT/".github/workflows/cyb-cycle-check.yml"
QA_WORKFLOW=ROOT/".github/workflows/cyb-online-observation-qa.yml"

def rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

def main():
    missing=[k for k,p in FILES.items() if not p.exists()]
    if missing:raise SystemExit("Missing required lineage files: "+",".join(missing))
    data={k:rows(p) for k,p in FILES.items()}
    daily_latest=max(r["date"] for r in data["daily"])
    weekly_end=max(r["end"] for r in data["weekly_ohlcv"])
    latest={k:max(r["date"] if "date" in r else r["week_date"] for r in data[k])
            for k in ("technical","trend","six_layer","panel","transitions")}
    latest["pivot_events"]=max(r["first_available_week"] for r in data["pivot_events"])
    current_dates=[r["week_date"] for r in data["current"]]
    status=json.loads(STATUS.read_text(encoding="utf-8"))
    old=OLD_WORKFLOW.read_text(encoding="utf-8")
    qa=QA_WORKFLOW.read_text(encoding="utf-8")
    checks={
      "daily_status_matches_csv":status.get("latest_source_date")==daily_latest,
      "weekly_ohlcv_ends_at_daily_latest":weekly_end==daily_latest,
      "technical_matches_trend":latest["technical"]==latest["trend"],
      "technical_matches_six_layer":latest["technical"]==latest["six_layer"],
      "technical_matches_panel":latest["technical"]==latest["panel"],
      "current_snapshot_matches_panel":current_dates==[latest["panel"]],
      "pivot_events_available_no_later_than_panel":latest["pivot_events"]<=latest["panel"],
      "panel_data_asof_matches_week_date":all(r["data_asof"]==r["week_date"] for r in data["panel"]),
      "old_workflow_updates_daily_source": "tools/update_cyb_data.py" in old,
      "old_workflow_does_not_run_new_panel_updater": "cyb_online_causal_observation_update.py" not in old,
      "old_workflow_does_not_rebuild_weekly_derived_inputs": not any(
        name in old for name in ("cyb_weekly_technical_features_v1_0.csv",
          "cyb_three_layer_causal_weekly_states_v0_1.csv",
          "cyb_six_layer_causal_weekly_states_v0_1.csv")),
      "qa_workflow_has_no_schedule": "schedule:" not in qa,
    }
    unknown_known_at=sum(r.get("data_known_at")=="UNKNOWN_NOT_RECORDED" for r in data["panel"])
    unknown_transition_time=sum(r.get("known_at")=="UNKNOWN_NOT_RECORDED" for r in data["transitions"])
    provenance_fields=("source_published_at","source_retrieved_at","source_snapshot_id","source_content_hash")
    status_provenance={k:(k in status) for k in provenance_fields}
    report={
      "status":"PASS" if all(checks.values()) else "FAIL",
      "row_counts":{k:len(v) for k,v in data.items()},
      "dates":{"daily_latest":daily_latest,"weekly_ohlcv_latest_end":weekly_end,**latest,
               "current_snapshot_dates":current_dates},
      "update_status":{"checked_at":status.get("checked_at"),"gate_checked_at":status.get("gate_checked_at"),
                       "latest_source_date":status.get("latest_source_date"),
                       "source":status.get("source"),"freshness_status":status.get("freshness_status")},
      "checks":checks,
      "provenance_gaps":{
        "panel_data_known_at_unknown_rows":unknown_known_at,
        "panel_rows":len(data["panel"]),
        "transition_known_at_unknown_rows":unknown_transition_time,
        "transition_rows":len(data["transitions"]),
        "update_status_source_provenance_fields":status_provenance,
        "interpretation":"checked_at/gate_checked_at are workflow observation timestamps, not provider publication timestamps. Derived weekly files do not carry source snapshot IDs or generation timestamps in their row schemas."
      },
      "pipeline_boundary":{
        "daily_ingestion_in_legacy_workflow":True,
        "weekly_technical_and_state_rebuild_in_legacy_workflow":False,
        "new_observation_panel_update_in_legacy_workflow":False,
        "new_observation_qa_is_scheduled":False,
        "interpretation":"The scheduled legacy workflow updates the daily CSV and runs the legacy monitor. It does not regenerate the weekly technical/trend/six-layer CSVs or append the new causal observation panel."
      }
    }
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if report["status"]!="PASS":raise SystemExit(1)

if __name__=="__main__":main()
