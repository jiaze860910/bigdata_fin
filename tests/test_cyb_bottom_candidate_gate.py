import unittest
import sys
from pathlib import Path
from datetime import date, timedelta

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from cyb_event_level_audit import bottom_candidate_precondition_audit


class BottomCandidatePreconditionAuditTests(unittest.TestCase):
    def fixture(self):
        start = date(2019, 1, 4)
        weekly = [(start + timedelta(days=7*i), 100.0 + i) for i in range(90)]
        months = [
            {"date": "2019-01-31", "paths": {
                "v_shape_recovery": {"status": "candidate"},
                "slow_base_formation": {"status": "inactive"}}},
            {"date": "2019-07-31", "paths": {
                "v_shape_recovery": {"status": "inactive"},
                "slow_base_formation": {"status": "candidate"}}},
            {"date": "2020-01-31", "paths": {
                "v_shape_recovery": {"status": "inactive"},
                "slow_base_formation": {"status": "inactive"}}}
        ]
        signals = [
            {"date": "2019-02-01", "state": "bull_watch"},
            {"date": "2019-02-15", "state": "bull_confirmed"},
            {"date": "2020-02-07", "state": "bull_watch"}
        ]
        confirms = [{"date": "2019-02-15"}]
        cycles = {"cycles": [{"cycle_type": "major_bull_candidate",
            "start_trough_date": "2019-01-04", "peak_date": "2020-12-31",
            "threshold_support_count": 2}]}
        return weekly, months, signals, confirms, cycles

    def test_gate_uses_only_completed_months_and_reports_window_sensitivity(self):
        weekly, months, signals, confirms, cycles = self.fixture()
        result = bottom_candidate_precondition_audit(weekly, months, signals, confirms, cycles,
            lookback_months=(6, 12, 18), horizons=(13, 26, 52))
        self.assertEqual(result["version"], "1.4.2")
        self.assertEqual(result["raw_weekly_signal_count"], 3)
        event = result["by_lookback"]["12"]["events_detail"][0]
        self.assertTrue(event["lookback_gate"]["12"]["pass"])
        self.assertEqual(event["lookback_gate"]["12"]["latest_candidate_date"], "2019-01-31")
        self.assertFalse(result["by_lookback"]["6"]["events_detail"][1]["lookback_gate"]["6"]["pass"])

    def test_future_data_does_not_change_historical_gate(self):
        weekly, months, signals, confirms, cycles = self.fixture()
        first = bottom_candidate_precondition_audit(weekly, months, signals, confirms, cycles)
        altered_months = [dict(x) for x in months]
        altered_months[-1] = {"date": "2020-01-31", "paths": {
            "v_shape_recovery": {"status": "candidate"},
            "slow_base_formation": {"status": "inactive"}}}
        second = bottom_candidate_precondition_audit(weekly, altered_months, signals, confirms, cycles)
        self.assertEqual(first["by_lookback"]["12"]["events_detail"][0]["lookback_gate"],
                         second["by_lookback"]["12"]["events_detail"][0]["lookback_gate"])

    def test_invalid_windows_are_rejected(self):
        with self.assertRaises(ValueError):
            bottom_candidate_precondition_audit([], [], [], lookback_months=(6, 0))


if __name__ == "__main__":
    unittest.main()
