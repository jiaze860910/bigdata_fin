import unittest
from datetime import date
from cyb_four_scheme_ablation import four_scheme_incremental_ablation


class FourSchemeAblationTests(unittest.TestCase):
    def test_monthly_gate_admits_signal_when_candidate_appears_later_in_same_episode(self):
        weekly = [(date(2024, 1, 5), 100), (date(2024, 1, 12), 101),
                  (date(2024, 1, 19), 102)]
        rolling = {"weekly_states": [
            {"date": "2024-01-05", "bull_confirmed": True},
            {"date": "2024-01-12", "bull_confirmed": True},
            {"date": "2024-01-19", "bull_confirmed": True}], "phases": []}
        bear = {"weekly_states": [
            {"date": x[0].isoformat(), "low_break_plus_strict": False} for x in weekly]}
        months = [{"date": "2023-12-31", "paths": {}},
                  {"date": "2024-01-31", "paths": {"slow_base_formation": {"status": "candidate"}}}]
        # No completed January month is available during the January weekly episode.
        locked = {"transitions": []}
        combined = {"transitions": [], "blocked_new_cycle_unlocks": []}
        result = four_scheme_incremental_ablation(weekly, rolling, bear, months, locked, combined)
        self.assertEqual(result["scenarios"]["monthly_gate_only"]["bull_event_count"], 0)

    def test_scenarios_keep_direction_lock_and_combined_dates_comparable(self):
        weekly = [(date(2024, 2, 2), 100)]
        rolling = {"weekly_states": [{"date": "2024-02-02", "bull_confirmed": True}], "phases": []}
        bear = {"weekly_states": [{"date": "2024-02-02", "low_break_plus_strict": False}]}
        months = [{"date": "2024-01-31", "paths": {"v_shape_recovery": {"status": "candidate"}}}]
        locked = {"transitions": [{"date": "2024-02-02", "from": "bear", "to": "bull"}]}
        combined = {"transitions": [{"date": "2024-02-02", "from": "bear", "to": "bull"}],
                    "blocked_new_cycle_unlocks": []}
        result = four_scheme_incremental_ablation(weekly, rolling, bear, months, locked, combined)
        self.assertTrue(result["incremental_monthly_vs_lock"]["same_transition_dates"])
        self.assertEqual(result["scenarios"]["raw_weekly"]["bull_event_count"], 1)
        self.assertEqual(result["scenarios"]["monthly_gate_only"]["bull_event_count"], 1)


if __name__ == "__main__":
    unittest.main()
