import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from cyb_monthly_direction_lock import monthly_candidate_direction_lock_replay


class MonthlyCandidateDirectionLockTests(unittest.TestCase):
    def setUp(self):
        self.days = [date(2020, 1, 3) + timedelta(days=7*i) for i in range(6)]
        self.weekly = [(d, 100.0+i) for i, d in enumerate(self.days)]

    def run_replay(self, bull_indices, bear_indices, months, baseline=None):
        rolling = {"weekly_states": [
            {"date": d.isoformat(), "bull_confirmed": i in bull_indices}
            for i, d in enumerate(self.days)
        ], "phases": [], "as_of_date": self.days[-1].isoformat()}
        bear = {"weekly_states": [
            {"date": d.isoformat(), "low_break_plus_strict": i in bear_indices}
            for i, d in enumerate(self.days)
        ]}
        return monthly_candidate_direction_lock_replay(
            self.weekly, rolling, bear, months,
            baseline or {"transitions": []})

    def inactive_month(self):
        return {"date": "2020-01-31", "paths": {
            "v_shape_recovery": {"status": "inactive"},
            "slow_base_formation": {"status": "watch"},
        }}

    def active_month(self):
        return {"date": "2020-01-31", "paths": {
            "v_shape_recovery": {"status": "candidate", "candidate_start_date": "2020-01-31"},
            "slow_base_formation": {"status": "inactive"},
        }}

    def test_new_bull_unlock_is_blocked_without_active_monthly_candidate(self):
        result = self.run_replay({1}, set(), [self.inactive_month()])
        self.assertEqual(result["blocked_new_cycle_unlock_count"], 1)
        self.assertEqual(result["gated_transition_count"], 0)
        self.assertEqual(result["bull_confirmation_events"][0]["classification"],
                         "new_cycle_unlock_blocked")

    def test_existing_bull_continuation_is_not_blocked_by_missing_candidate(self):
        months = [
            {"date": "2019-12-31", "paths": {
                "v_shape_recovery": {"status": "candidate", "candidate_start_date": "2019-12-31"},
                "slow_base_formation": {"status": "inactive"},
            }},
            self.inactive_month(),
        ]
        baseline = {"transitions": [
            {"date": self.days[0].isoformat(), "from": None, "to": "bull"},
        ]}
        result = self.run_replay({0, 1, 2}, set(), months, baseline)
        self.assertEqual(result["bull_confirmation_event_count"], 3)
        self.assertEqual(result["accepted_new_cycle_unlock_count"], 1)
        self.assertEqual(result["bull_continuation_event_count"], 2)
        self.assertEqual(result["blocked_new_cycle_unlock_count"], 0)

    def test_bear_to_bull_unlock_waits_for_completed_month_candidate(self):
        result = self.run_replay({2, 4}, {1}, [self.active_month()])
        self.assertEqual(result["blocked_new_cycle_unlock_count"], 1)
        self.assertEqual(result["accepted_new_cycle_unlock_count"], 1)
        self.assertEqual(result["transitions"][-1]["date"], self.days[4].isoformat())
        self.assertEqual(result["transitions"][-1]["monthly_context_date"], "2020-01-31")
        self.assertEqual(result["latest_direction"], "bull")

    def test_future_month_is_never_used_for_earlier_week(self):
        months = [{
            "date": "2020-02-28",
            "paths": {"v_shape_recovery": {"status": "candidate",
                     "candidate_start_date": "2020-02-28"}}
        }]
        result = self.run_replay({2}, set(), months)
        event = result["bull_confirmation_events"][0]
        self.assertFalse(event["bottom_candidate_active"])
        self.assertIsNone(event["monthly_context_date"])
        self.assertEqual(result["blocked_new_cycle_unlock_count"], 1)


if __name__ == "__main__":
    unittest.main()
