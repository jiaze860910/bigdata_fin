import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from cyb_weekly_monthly_cross_layer import weekly_monthly_cross_layer_audit

class WeeklyMonthlyCrossLayerTests(unittest.TestCase):
    def make_weekly(self,n=70):
        start=date(2020,1,3)
        return [{"date":(start+timedelta(days=7*i)).isoformat(),"close":100.0+i} for i in range(n)]
    def make_months(self):
        return [
          {"date":"2020-01-31","monthly_state":"bear_fan_contraction","fan_width_pct":20.0,
           "ema_positive_slope_count":1,"ema_negative_slope_count":6,"ema20_slope_3m_pct":-2.0,
           "price_vs_ema50_pct":-8.0,"paths":{"v_shape_recovery":{"status":"watch"},
           "slow_base_formation":{"status":"candidate","candidate_start_date":"2020-01-31"},
           "bull_continuation":{"status":"inactive"}}},
          {"date":"2020-02-28","monthly_state":"fan_compression","fan_width_pct":10.0,
           "ema_positive_slope_count":4,"ema_negative_slope_count":2,"ema20_slope_3m_pct":1.0,
           "price_vs_ema50_pct":-2.0,"paths":{"v_shape_recovery":{"status":"candidate","candidate_start_date":"2020-02-28"},
           "slow_base_formation":{"status":"candidate","candidate_start_date":"2020-01-31"},
           "bull_continuation":{"status":"watch"}}}]
    def test_links_confirmation_to_latest_completed_month_and_path_state(self):
        weekly=self.make_weekly(); day=weekly[10]["date"]
        result=weekly_monthly_cross_layer_audit(weekly,self.make_months(),
            strict_confirmation_path_audit=[{"date":day,"phase":"unresolved"}])
        event=result["events"][0]
        self.assertEqual(event["monthly_context_date"],"2020-02-28")
        self.assertTrue(event["bottom_path_coverage_at_confirmation"])
        self.assertEqual(event["active_bottom_paths"],["v_shape_recovery","slow_base_formation"])
        self.assertEqual(event["paths"]["slow_base_formation"]["candidate_lead_days"],
            (date.fromisoformat(day)-date(2020,1,31)).days)
        self.assertFalse(event["uses_future_data_for_features"])
    def test_future_price_changes_do_not_change_as_of_monthly_features(self):
        weekly=self.make_weekly(); day=weekly[10]["date"]
        first=weekly_monthly_cross_layer_audit(weekly,self.make_months(),strict_confirmation_path_audit=[{"date":day}])
        changed=[dict(x) for x in weekly]; changed[-1]["close"]=1.0
        second=weekly_monthly_cross_layer_audit(changed,self.make_months(),strict_confirmation_path_audit=[{"date":day}])
        self.assertEqual(first["events"][0]["paths"],second["events"][0]["paths"])
        self.assertEqual(first["events"][0]["monthly_context_date"],second["events"][0]["monthly_context_date"])
    def test_forward_outcomes_are_partial_until_horizon_complete(self):
        weekly=self.make_weekly(20); day=weekly[5]["date"]
        result=weekly_monthly_cross_layer_audit(weekly,self.make_months(),
            strict_confirmation_path_audit=[{"date":day}],horizons=(13,26))
        self.assertTrue(result["events"][0]["forward_outcomes"]["13"]["complete"])
        self.assertEqual(result["events"][0]["forward_outcomes"]["13"]["mae_pct"], 0.0)
        self.assertFalse(result["events"][0]["forward_outcomes"]["26"]["complete"])
        self.assertIsNone(result["events"][0]["forward_outcomes"]["26"]["return_pct"])
    def test_dedup_sensitivity_uses_weekly_index_distance(self):
        weekly=self.make_weekly(70); dates=[weekly[i]["date"] for i in (1,10,20,50)]
        result=weekly_monthly_cross_layer_audit(weekly,[],strict_confirmation_path_audit=[{"date":x} for x in dates],dedup_windows=(13,26))
        self.assertEqual(result["dedup_sensitivity"]["13"]["deduplicated_event_count"],3)
        self.assertEqual(result["dedup_sensitivity"]["26"]["deduplicated_event_count"],2)

    def test_cohort_outcomes_are_deduplicated_and_split_by_asof_monthly_path(self):
        weekly=self.make_weekly(70)
        months=[
          {"date":"2020-01-01","paths":{"v_shape_recovery":{"status":"candidate"},
           "slow_base_formation":{"status":"inactive"},"bull_continuation":{"status":"inactive"}}},
          {"date":"2020-02-28","paths":{"v_shape_recovery":{"status":"inactive"},
           "slow_base_formation":{"status":"inactive"},"bull_continuation":{"status":"watch"}}}
        ]
        days=[weekly[3]["date"],weekly[40]["date"]]
        result=weekly_monthly_cross_layer_audit(weekly,months,
            strict_confirmation_path_audit=[{"date":d} for d in days],
            horizons=(1,2),dedup_windows=(1,))
        summary=result["cohort_outcome_summary"]["1"]
        self.assertEqual(summary["selected_event_count"],2)
        self.assertEqual(summary["cohorts"]["bottom_path_candidate"]["event_count"],1)
        self.assertEqual(summary["cohorts"]["bull_continuation_only"]["event_count"],1)
        self.assertEqual(summary["cohorts"]["bottom_path_candidate"]["horizons"]["1"]["matured_event_count"],1)
        self.assertEqual(summary["cohorts"]["neither"]["event_count"],0)

    def test_missing_2021_case_is_explicitly_unverified(self):
        result=weekly_monthly_cross_layer_audit(self.make_weekly(),[],strict_confirmation_path_audit=[])
        self.assertEqual(result["case_diagnostics"]["2021_false_confirmation"]["match_status"],
            "not_found_as_first_confirmation_event")

    def test_2013_recovery_case_is_always_reported(self):
        result=weekly_monthly_cross_layer_audit(self.make_weekly(),[],strict_confirmation_path_audit=[])
        self.assertEqual(result["case_diagnostics"]["2013_recovery_confirmation"]["target_date"],"2013-03-22")
        self.assertEqual(result["case_diagnostics"]["2013_recovery_confirmation"]["match_status"],
            "not_found_as_first_confirmation_event")


    def test_inactive_or_watch_path_never_reuses_an_old_candidate_start(self):
        weekly=self.make_weekly(40)
        months=[
          {"date":"2020-01-31","paths":{"v_shape_recovery":{"status":"candidate","candidate_start_date":"2020-01-31"},
           "slow_base_formation":{"status":"candidate","candidate_start_date":"2020-01-31"},
           "bull_continuation":{"status":"inactive"}}},
          {"date":"2020-02-28","paths":{"v_shape_recovery":{"status":"watch","candidate_start_date":"2020-01-31"},
           "slow_base_formation":{"status":"inactive","candidate_start_date":"2020-01-31"},
           "bull_continuation":{"status":"watch"}}}
        ]
        day=weekly[9]["date"]
        result=weekly_monthly_cross_layer_audit(weekly,months,
            strict_confirmation_path_audit=[{"date":day}])
        event=result["events"][0]
        self.assertFalse(event["bottom_path_coverage_at_confirmation"])
        self.assertFalse(event["paths"]["v_shape_recovery"]["candidate_active_at_confirmation"])
        self.assertFalse(event["paths"]["slow_base_formation"]["candidate_active_at_confirmation"])
        self.assertIsNone(event["paths"]["v_shape_recovery"]["candidate_start_date"])
        self.assertIsNone(event["paths"]["slow_base_formation"]["candidate_start_date"])

    def test_new_watch_window_restart_uses_new_candidate_start_date(self):
        weekly=self.make_weekly(40)
        months=[
          {"date":"2020-01-31","paths":{"v_shape_recovery":{"status":"candidate","candidate_start_date":"2020-01-31"},
           "slow_base_formation":{"status":"inactive"},"bull_continuation":{"status":"inactive"}}},
          {"date":"2020-02-28","paths":{"v_shape_recovery":{"status":"inactive","candidate_start_date":"2020-01-31"},
           "slow_base_formation":{"status":"inactive"},"bull_continuation":{"status":"inactive"}}},
          {"date":"2020-03-31","paths":{"v_shape_recovery":{"status":"candidate","candidate_start_date":"2020-03-31"},
           "slow_base_formation":{"status":"inactive"},"bull_continuation":{"status":"inactive"}}}
        ]
        day=weekly[13]["date"]
        result=weekly_monthly_cross_layer_audit(weekly,months,
            strict_confirmation_path_audit=[{"date":day}])
        event=result["events"][0]
        self.assertTrue(event["bottom_path_coverage_at_confirmation"])
        self.assertEqual(event["paths"]["v_shape_recovery"]["candidate_start_date"],"2020-03-31")
        self.assertEqual(event["paths"]["v_shape_recovery"]["candidate_lead_days"],
            (date.fromisoformat(day)-date(2020,3,31)).days)
\nif __name__=="__main__": unittest.main()
