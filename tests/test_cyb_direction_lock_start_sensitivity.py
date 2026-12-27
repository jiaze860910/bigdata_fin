import unittest
from datetime import date
from cyb_direction_lock_start_sensitivity import direction_lock_start_date_sensitivity


class DirectionLockStartSensitivityTests(unittest.TestCase):
    def _sample(self):
        weekly = [(date(2024, 1, 5), 100), (date(2024, 1, 12), 101),
                  (date(2024, 1, 19), 99), (date(2024, 1, 26), 98)]
        rolling = {"weekly_states": [
            {"date": "2024-01-05", "bull_confirmed": True},
            {"date": "2024-01-12", "bull_confirmed": False},
            {"date": "2024-01-19", "bull_confirmed": False},
            {"date": "2024-01-26", "bull_confirmed": False}]}
        bear = {"weekly_states": [
            {"date": "2024-01-05", "low_break_plus_strict": False},
            {"date": "2024-01-12", "low_break_plus_strict": False},
            {"date": "2024-01-19", "low_break_plus_strict": False},
            {"date": "2024-01-26", "low_break_plus_strict": True}]}
        return weekly, rolling, bear

    def test_same_start_reproduces_full_history(self):
        weekly, rolling, bear = self._sample()
        result = direction_lock_start_date_sensitivity(
            weekly, rolling, bear, start_dates=("2024-01-01",), warmup_windows=(0, 1, 2))
        row = result["start_date_scenarios"][0]
        self.assertTrue(row["reset_matches_baseline_future_dates"])
        self.assertTrue(row["warmup_window_results"]["2"]["future_transition_dates_match"])
        self.assertEqual(result["full_history_latest_direction"], "bear")

    def test_short_warmup_can_miss_previous_direction(self):
        weekly, rolling, bear = self._sample()
        result = direction_lock_start_date_sensitivity(
            weekly, rolling, bear, start_dates=("2024-01-19",), warmup_windows=(1, 2))
        row = result["start_date_scenarios"][0]
        self.assertEqual(row["baseline_direction_at_start"], "bull")
        self.assertIsNone(row["warmup_window_results"]["1"]["direction_at_start"])
        self.assertEqual(row["warmup_window_results"]["2"]["direction_at_start"], "bull")
        self.assertFalse(row["warmup_window_results"]["1"]["direction_matches_baseline_at_start"])
        self.assertTrue(row["warmup_window_results"]["2"]["direction_matches_baseline_at_start"])

    def test_summary_counts_all_scenarios_and_windows(self):
        weekly, rolling, bear = self._sample()
        result = direction_lock_start_date_sensitivity(
            weekly, rolling, bear, start_dates=("2024-01-01", "2024-01-19"),
            warmup_windows=(1, 2))
        self.assertEqual(result["scenario_count"], 2)
        self.assertEqual(result["warmup_window_summary"]["1"]["scenario_count"], 2)
        self.assertEqual(result["tested_warmup_windows_weeks"], [1, 2])


    def test_dense_audit_checks_every_weekly_start(self):
        from cyb_direction_lock_start_sensitivity import dense_rolling_start_date_audit
        weekly, rolling, bear = self._sample()
        result = dense_rolling_start_date_audit(weekly, rolling, bear, warmup_windows=(1, 2))
        self.assertEqual(result["start_dates_tested"], 4)
        self.assertEqual(result["warmup_window_summary"]["1"]["start_dates_tested"], 4)
        self.assertEqual(result["tested_warmup_windows_weeks"], [1, 2])


if __name__ == "__main__":
    unittest.main()
