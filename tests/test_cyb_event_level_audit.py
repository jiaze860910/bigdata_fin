import unittest
from datetime import date, timedelta

from cyb_event_level_audit import event_level_recovery_audit, bottom_candidate_exit_classification_audit, bottom_candidate_exit_robustness_audit


class EventLevelRecoveryAuditTests(unittest.TestCase):
    def test_signals_are_deduplicated_and_forward_risk_is_reported(self):
        start = date(2020, 1, 3)
        bars = [(start + timedelta(days=7*i), 100.0 + i*0.5) for i in range(50)]
        signals = [
            {"date": bars[i][0].isoformat(), "phase": "major_bull_candidate",
             "monthly_context_date": "2020-01-31",
             "path_status": {"v_shape_recovery": "candidate" if i == 0 else "inactive",
                             "slow_base_formation": "inactive",
                             "bull_continuation": "watch" if i == 0 else "inactive"}}
            for i in (0, 4, 8, 40)
        ]
        confirmations = [{"date": bars[2][0].isoformat()}]
        audit = event_level_recovery_audit(
            bars, signals, confirmations, dedup_windows=(13, 26), horizons=(13, 26, 52))
        self.assertEqual(audit["version"], "1.4.1")
        self.assertEqual(audit["raw_signal_count"], 4)
        self.assertEqual(audit["by_window"]["13"]["deduplicated_event_count"], 2)
        first = audit["by_window"]["13"]["events"][0]
        self.assertEqual(first["raw_signal_count"], 3)
        self.assertTrue(first["bottom_path_active"])
        self.assertEqual(first["linked_weekly_confirmation"], bars[2][0].isoformat())
        self.assertEqual(first["forward_outcomes"]["13"]["status"], "complete")
        self.assertEqual(first["forward_outcomes"]["52"]["status"], "pending")

    def test_future_price_changes_do_not_rewrite_event_dates(self):
        start = date(2020, 1, 3)
        bars = [(start + timedelta(days=7*i), 100.0+i) for i in range(80)]
        signals = [{"date": bars[i][0].isoformat(), "phase": "unresolved", "path_status": {}}
                   for i in (2, 5, 30)]
        first = event_level_recovery_audit(bars, signals, dedup_windows=(13,))
        changed = list(bars)
        changed[-1] = (changed[-1][0], 1.0)
        second = event_level_recovery_audit(changed, signals, dedup_windows=(13,))
        self.assertEqual(first["by_window"]["13"]["deduplicated_event_count"],
                         second["by_window"]["13"]["deduplicated_event_count"])
        self.assertEqual(first["by_window"]["13"]["events"][0]["start_date"],
                         second["by_window"]["13"]["events"][0]["start_date"])

    def test_invalid_dedup_windows_are_rejected(self):
        with self.assertRaises(ValueError):
            event_level_recovery_audit([], [], dedup_windows=(13, 0))


    def test_candidate_exit_classifies_trend_progression_from_post_exit_months(self):
        months = []
        for i in range(8):
            months.append({
                "date": date(2020, i + 1, 28).isoformat(), "close": 100.0 + i,
                "ema": {"20": 99.0 + i}, "ema20_slope_3m_pct": 1.0,
                "ema_negative_slope_count": 0, "price_vs_ema50_pct": 2.0,
                "bull_order": True,
                "paths": {
                    "v_shape_recovery": {"status": "candidate" if i < 2 else "watch",
                                         "candidate_start_date": "2020-01-28"},
                    "slow_base_formation": {"status": "inactive"},
                    "bull_continuation": {"status": "candidate" if i == 3 else "inactive"}
                }
            })
        audit = bottom_candidate_exit_classification_audit(months, horizons=(2, 3))
        self.assertEqual(audit["version"], "1.4.5")
        self.assertEqual(audit["candidate_exit_count"], 1)
        self.assertEqual(audit["events"][0]["classification"], "trend_progression")
        self.assertEqual(audit["events"][0]["exit_month"], months[2]["date"])

    def test_candidate_exit_pending_without_post_exit_month(self):
        months = [{"date": "2020-01-28", "close": 100.0,
                   "paths": {"v_shape_recovery": {"status": "candidate",
                                                   "candidate_start_date": "2020-01-28"}}}]
        audit = bottom_candidate_exit_classification_audit(months)
        self.assertEqual(audit["classification_counts"]["pending"], 1)


    def test_exit_classification_window_starts_after_exit_and_is_bounded(self):
        months = []
        for i in range(8):
            months.append({
                "date": date(2020, i + 1, 28).isoformat(), "close": 100.0 + i,
                "ema": {"20": 99.0 + i}, "ema20_slope_3m_pct": 1.0,
                "ema_positive_slope_count": 6, "ema_negative_slope_count": 0,
                "price_vs_ema50_pct": 2.0,
                "paths": {
                    "v_shape_recovery": {"status": "candidate" if i == 0 else "watch",
                                         "candidate_start_date": "2020-01-28"},
                    "slow_base_formation": {"status": "inactive"},
                    "bull_continuation": {"status": "inactive"}
                }
            })
        audit = bottom_candidate_exit_classification_audit(
            months, horizons=(2,), classification_window_months=3)
        event = audit["events"][0]
        self.assertEqual(event["exit_month"], months[1]["date"])
        self.assertEqual(event["classification_window_months"], 3)
        self.assertEqual(event["classification"], "trend_progression")

    def test_exit_robustness_grid_reports_sensitivity_not_probability(self):
        months = []
        for i in range(8):
            months.append({
                "date": date(2020, i + 1, 28).isoformat(), "close": 100.0 + i,
                "ema": {"20": 99.0 + i}, "ema20_slope_3m_pct": 1.0,
                "ema_positive_slope_count": 6, "ema_negative_slope_count": 0,
                "price_vs_ema50_pct": 2.0,
                "paths": {
                    "v_shape_recovery": {"status": "candidate" if i == 0 else "watch",
                                         "candidate_start_date": "2020-01-28"},
                    "slow_base_formation": {"status": "inactive"},
                    "bull_continuation": {"status": "inactive"}
                }
            })
        audit = bottom_candidate_exit_robustness_audit(months)
        self.assertEqual(audit["configuration_count"], 54)
        self.assertEqual(len(audit["event_stability"]), 1)
        self.assertIn("dominant_share_pct", audit["event_stability"][0])
        self.assertIn("不是市场概率", audit["interpretation"])


if __name__ == "__main__":
    unittest.main()
