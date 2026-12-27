import unittest
from datetime import date
from cyb_direction_lock_start_sensitivity import direction_lock_start_date_sensitivity


class DirectionLockStartSensitivityTests(unittest.TestCase):
    def test_same_start_reproduces_full_history(self):
        weekly = [(date(2024, 1, 5), 100), (date(2024, 1, 12), 101),
                  (date(2024, 1, 19), 99)]
        rolling = {"weekly_states": [
            {"date": "2024-01-05", "bull_confirmed": True},
            {"date": "2024-01-12", "bull_confirmed": False},
            {"date": "2024-01-19", "bull_confirmed": False}]}
        bear = {"weekly_states": [
            {"date": "2024-01-05", "low_break_plus_strict": False},
            {"date": "2024-01-12", "low_break_plus_strict": False},
            {"date": "2024-01-19", "low_break_plus_strict": True}]}
        result = direction_lock_start_date_sensitivity(
            weekly, rolling, bear, start_dates=("2024-01-01",), warmup_weeks=2)
        row = result["start_date_scenarios"][0]
        self.assertTrue(row["reset_matches_baseline_future_dates"])
        self.assertTrue(row["warmup_matches_baseline_future_dates"])
        self.assertEqual(result["full_history_latest_direction"], "bear")

    def test_reset_after_prior_direction_can_create_initialization_transition(self):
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
        result = direction_lock_start_date_sensitivity(
            weekly, rolling, bear, start_dates=("2024-01-19",), warmup_weeks=2)
        row = result["start_date_scenarios"][0]
        self.assertEqual(row["baseline_direction_at_start"], "bull")
        self.assertEqual(row["reset_at_start"]["latest_direction"], "bear")
        self.assertEqual(row["warmup_40_weeks"]["warmup_initial_direction_at_start"], "bull")
        self.assertEqual(row["reset_extra_initialization_events"][0]["date"], "2024-01-26")
        self.assertTrue(row["warmup_direction_matches_baseline_at_start"])


if __name__ == "__main__":
    unittest.main()
