import unittest
from datetime import date, timedelta

from tools.cyb_dual_path_cycle import dual_path_cycle_audit


def make_rows(count=100):
    rows = []
    for i in range(count):
        day = date(2020, 1, 3) + timedelta(days=7 * i)
        rows.append({
            "date": day.isoformat(), "close": 100.0 + i, "rolling_26w_low_close": 100.0 + i,
            "downside_exhaustion_candidate": False,
            "bottom_base_candidate": False,
            "trend_reversal_watch": False,
            "bull_trend_confirmed": False,
            "strict_bull_structure": False,
            "ma40": 90.0 + i,
        })
    return rows


class DualPathCycleAuditTests(unittest.TestCase):
    def test_direct_recovery_and_base_retest_share_confirmation_endpoint(self):
        rows = make_rows()
        rows[1]["downside_exhaustion_candidate"] = True
        rows[4]["bottom_base_candidate"] = True
        rows[6]["trend_reversal_watch"] = True
        rows[7]["bull_trend_confirmed"] = True
        rows[7]["strict_bull_structure"] = True
        event = {
            "base_candidate_date": rows[4]["date"],
            "anchor_low": 104.0, "base_candidate_close": 104.0,
            "retest_defended": True,
            "retest_confirm_date": rows[5]["date"],
            "reversal_watch_date": rows[6]["date"],
            "bull_confirmation_date": rows[7]["date"],
            "status": "bull_confirmed",
        }
        result = dual_path_cycle_audit(rows, {"events": [event]})
        self.assertEqual(result["episode_count"], 1)
        item = result["episodes"][0]
        self.assertEqual(item["path"], "base_retest_defended")
        self.assertEqual(item["shared_strict_bull_confirmation_date"], rows[7]["date"])
        self.assertTrue(item["path_classification_retrospective_only"])

    def test_exhaustion_only_uses_direct_recovery_path(self):
        rows = make_rows()
        rows[2]["downside_exhaustion_candidate"] = True
        rows[5]["trend_reversal_watch"] = True
        rows[6]["bull_trend_confirmed"] = True
        result = dual_path_cycle_audit(rows)
        self.assertEqual(result["episode_count"], 1)
        item = result["episodes"][0]
        self.assertEqual(item["path"], "early_exhaustion_direct_recovery")
        self.assertEqual(item["shared_strict_bull_confirmation_date"], rows[6]["date"])

    def test_contiguous_candidate_weeks_are_one_episode(self):
        rows = make_rows()
        for i in (2, 3, 4):
            rows[i]["downside_exhaustion_candidate"] = True
        result = dual_path_cycle_audit(rows)
        self.assertEqual(result["episode_count"], 1)
        self.assertEqual(result["episodes"][0]["episode_start_date"], rows[2]["date"])

    def test_gap_sensitivity_changes_episode_count_without_future_signal_leak(self):
        rows = make_rows()
        rows[1]["downside_exhaustion_candidate"] = True
        rows[20]["bottom_base_candidate"] = True
        result = dual_path_cycle_audit(rows, merge_windows=(13, 26, 39))
        self.assertEqual(result["merge_window_sensitivity_episode_counts"]["13"], 2)
        self.assertEqual(result["merge_window_sensitivity_episode_counts"]["26"], 1)
        self.assertEqual(result["merge_window_sensitivity_episode_counts"]["39"], 1)
        self.assertTrue(result["candidate_signal_generation_is_causal"])
        self.assertTrue(result["path_grouping_and_path_classification_are_retrospective"])

    def test_forward_horizon_is_not_extrapolated(self):
        rows = make_rows(20)
        rows[1]["downside_exhaustion_candidate"] = True
        rows[3]["trend_reversal_watch"] = True
        rows[4]["bull_trend_confirmed"] = True
        result = dual_path_cycle_audit(rows, horizons=(13, 26, 52))
        audit = result["episodes"][0]["confirmation_forward_audit"]
        self.assertTrue(audit["13"]["complete"])
        self.assertFalse(audit["26"]["complete"])
        self.assertIsNone(audit["26"]["return_pct"])
        self.assertFalse(audit["52"]["complete"])


    def test_excludes_candidate_far_above_observable_26_week_low(self):
        rows = make_rows()
        rows[2]["downside_exhaustion_candidate"] = True
        rows[2]["rolling_26w_low_close"] = 100.0
        rows[2]["close"] = 130.0
        result = dual_path_cycle_audit(rows)
        self.assertEqual(result["episode_count"], 0)
        self.assertEqual(result["excluded_candidate_count"], 1)
        self.assertEqual(result["excluded_candidates"][0]["reason"],
                         "candidate_too_far_above_rolling_26w_low")

    def test_one_contiguous_bull_confirmation_episode_is_not_counted_twice(self):
        rows = make_rows()
        rows[1]["downside_exhaustion_candidate"] = True
        rows[5]["trend_reversal_watch"] = True
        rows[20]["downside_exhaustion_candidate"] = True
        rows[22]["trend_reversal_watch"] = True
        for i in (25, 26, 27):
            rows[i]["bull_trend_confirmed"] = True
            rows[i]["strict_bull_structure"] = True
        result = dual_path_cycle_audit(rows, merge_windows=(13,))
        self.assertEqual(result["episode_count"], 2)
        self.assertEqual(result["confirmed_episode_count"], 1)
    def test_shared_repair_milestone_is_not_reused_by_later_candidate(self):
        rows = make_rows()
        rows[1]["downside_exhaustion_candidate"] = True
        rows[20]["downside_exhaustion_candidate"] = True
        rows[25]["trend_reversal_watch"] = True
        for i in (26, 27, 28):
            rows[i]["bull_trend_confirmed"] = True
            rows[i]["strict_bull_structure"] = True
        result = dual_path_cycle_audit(rows, merge_windows=(13,))
        self.assertEqual(result["episode_count"], 2)
        self.assertEqual(result["confirmed_episode_count"], 1)
        self.assertTrue(result["episodes"][1]["trend_repair_already_attributed"])

    def test_invalid_windows_rejected(self):
        with self.assertRaises(ValueError):
            dual_path_cycle_audit(make_rows(), merge_windows=(0, 26, 39))


    def test_causal_replay_is_prefix_invariant_and_confirmation_unique(self):
        rows = make_rows(40)
        rows[2]["downside_exhaustion_candidate"] = True
        rows[5]["trend_reversal_watch"] = True
        for i in (8, 9, 10):
            rows[i]["bull_trend_confirmed"] = True
        from tools.cyb_dual_path_cycle import causal_dual_path_replay
        full = causal_dual_path_replay(rows)
        prefix = causal_dual_path_replay(rows[:12])
        self.assertEqual(full["weekly_snapshots"][:12], prefix["weekly_snapshots"])
        self.assertEqual(full["unique_confirmation_count"], 1)
        self.assertEqual(full["confirmations"][0]["date"], rows[8]["date"])
        self.assertTrue(all(not x["uses_future_data"] for x in full["weekly_snapshots"]))

    def test_causal_replay_does_not_backfill_future_repair(self):
        rows = make_rows(20)
        rows[2]["downside_exhaustion_candidate"] = True
        rows[8]["trend_reversal_watch"] = True
        from tools.cyb_dual_path_cycle import causal_dual_path_replay
        prefix = causal_dual_path_replay(rows[:5])
        self.assertEqual(prefix["weekly_snapshots"][-1]["path_a_state"], "exhaustion_watch")
        self.assertFalse(any(x["date"] == rows[8]["date"] for x in prefix["transitions"]))


    def test_confirmation_quality_uses_asof_features_and_retrospective_only_labels(self):
        rows = make_rows(80)
        for i in (10, 11, 12, 40, 41, 42):
            rows[i]["bull_trend_confirmed"] = True
            rows[i]["strict_bull_structure"] = True
        rows[10]["ma40"] = 110.0
        rows[10]["ma60"] = 100.0
        rows[10]["drawdown_from_52w_high_pct"] = -8.0
        rows[10]["volatility_ratio"] = 0.8
        from tools.cyb_dual_path_cycle import confirmation_quality_audit
        audit = confirmation_quality_audit(rows)
        self.assertEqual(audit["confirmation_event_count"], 2)
        self.assertEqual(audit["events"][0]["confirmation_date"], rows[10]["date"])
        self.assertEqual(audit["events"][0]["as_of_features"]["ma40_to_ma60_spread_pct"], 10.0)
        self.assertTrue(audit["events"][0]["feature_snapshot_uses_only_confirmation_week_and_prior"])
        self.assertFalse(audit["future_data_used_for_features"])
        self.assertTrue(audit["future_data_used_for_outcome_labels_only"])

    def test_confirmation_quality_does_not_label_incomplete_52_week_horizon(self):
        rows = make_rows(30)
        rows[10]["bull_trend_confirmed"] = True
        from tools.cyb_dual_path_cycle import confirmation_quality_audit
        audit = confirmation_quality_audit(rows)
        event = audit["events"][0]
        self.assertEqual(event["52w_outcome_label_retrospective_only"], "pending_52w")
        self.assertFalse(event["forward_outcomes"]["52"]["complete"])

    def test_confirmation_quality_deduplicates_contiguous_confirmation_weeks(self):
        rows = make_rows(100)
        for i in (10, 11, 12, 40, 41):
            rows[i]["bull_trend_confirmed"] = True
        from tools.cyb_dual_path_cycle import confirmation_quality_audit
        audit = confirmation_quality_audit(rows, dedup_windows=(13, 26, 39))
        self.assertEqual(audit["confirmation_event_count"], 2)
        self.assertEqual(audit["dedup_sensitivity"]["13"], 2)
        self.assertEqual(audit["dedup_sensitivity"]["26"], 1)

if __name__ == "__main__":
    unittest.main()
