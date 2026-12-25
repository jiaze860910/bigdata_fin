import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from cyb_event_level_audit import bottom_candidate_lifecycle_audit


class BottomCandidateLifecycleAuditTests(unittest.TestCase):
    def fixture(self):
        months = []
        dates = ["2020-01-31", "2020-02-28", "2020-03-31",
                 "2020-04-30", "2020-05-29", "2020-06-30", "2020-07-31", "2020-08-31"]
        for i, day in enumerate(dates):
            status = "candidate" if i == 0 else "confirmed"
            start = "2020-01-31"
            if i >= 5:
                status, start = "watch", None
            bad = i in (2, 3, 4)
            months.append({
                "date": day, "ema_negative_slope_count": 6 if bad else 0,
                "ema20_slope_3m_pct": -1.0 if bad else 1.0,
                "price_vs_ema50_pct": -2.0 if bad else 2.0,
                "paths": {
                    "v_shape_recovery": {"status": status, "candidate_start_date": start},
                    "slow_base_formation": {"status": "inactive", "candidate_start_date": None}
                }
            })
        signals = [
            {"date": "2020-02-15", "phase": "major_bull_candidate", "state": "bull_watch"},
            {"date": "2020-05-20", "phase": "major_bull_candidate", "state": "bull_confirmed"},
            {"date": "2020-08-25", "phase": "major_bull_candidate", "state": "bull_confirmed"}
        ]
        return months, signals

    def test_expiry_and_structural_deterioration_are_separate(self):
        months, signals = self.fixture()
        result = bottom_candidate_lifecycle_audit(months, signals)
        self.assertEqual(result["version"], "1.4.3")
        self.assertEqual(result["event_count"], 3)
        first = result["events"][0]["latest_signal_snapshot"]["expiry"]
        self.assertTrue(first["3"]["pass_2m"])
        second = result["events"][1]["latest_signal_snapshot"]["expiry"]
        self.assertFalse(second["3"]["pass_2m"])
        self.assertTrue(second["6"]["pass_3m"])
        self.assertFalse(second["6"]["pass_2m"])

    def test_state_machine_watch_invalidates_old_candidate(self):
        months, signals = self.fixture()
        result = bottom_candidate_lifecycle_audit(months, signals)
        second = result["events"][1]["latest_signal_snapshot"]["expiry"]
        self.assertTrue(second["6"]["age_valid_paths"])
        self.assertFalse(second["6"]["pass_2m"])
        third = result["events"][2]["latest_signal_snapshot"]
        self.assertFalse(third["paths"])
        self.assertFalse(third["expiry"]["6"]["pass_2m"])

    def test_invalid_expiry_window_rejected(self):
        with self.assertRaises(ValueError):
            bottom_candidate_lifecycle_audit([], [], expiry_months=(3, 0))


if __name__ == "__main__":
    unittest.main()
