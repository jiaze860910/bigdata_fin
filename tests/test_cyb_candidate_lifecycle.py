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
        self.assertEqual(result["version"], "1.4.5")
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

    def test_current_snapshot_does_not_carry_inactive_candidate_as_active(self):
        months, signals = self.fixture()
        result = bottom_candidate_lifecycle_audit(months, signals, as_of_date="2020-08-31")
        current = result["current_snapshot"]
        self.assertEqual(current["monthly_context_date"], "2020-08-31")
        self.assertFalse(current["paths"])
        self.assertFalse(current["latest_episodes"]["v_shape_recovery"]["state_active"])
        self.assertEqual(current["latest_episodes"]["v_shape_recovery"]["candidate_start_date"], "2020-01-31")

    def test_slow_base_reactivation_is_distinguished_from_new_watch_window(self):
        dates = ["2020-01-31", "2020-02-28", "2020-03-31",
                 "2020-04-30", "2020-05-29", "2020-06-30", "2020-07-31"]
        states = [
            ("watch", None, True),
            ("candidate", "2020-02-28", False),
            ("inactive", None, False),
            ("candidate", "2020-04-30", False),
            ("watch", None, True),
            ("candidate", "2020-06-30", False),
            ("inactive", None, False),
        ]
        months = []
        for day, (status, start, watch) in zip(dates, states):
            months.append({
                "date": day, "ema_negative_slope_count": 0,
                "ema20_slope_3m_pct": 1.0, "price_vs_ema50_pct": 1.0,
                "paths": {
                    "v_shape_recovery": {"status": "inactive", "candidate_start_date": None, "watch": False},
                    "slow_base_formation": {"status": status, "candidate_start_date": start,
                                            "watch": watch},
                },
            })
        result = bottom_candidate_lifecycle_audit(months, [], as_of_date="2020-07-31")
        slow = [x for x in result["candidate_lifecycle"] if x["path"] == "slow_base_formation"]
        self.assertEqual(len(slow), 3)
        self.assertEqual(slow[1]["restart_type"], "reactivation_within_same_watch_window")
        self.assertEqual(slow[2]["restart_type"], "new_watch_window_restart")
        self.assertEqual(result["candidate_restart_summary"]["slow_base_formation"]["same_watch_window_reactivations"], 1)
        self.assertEqual(result["candidate_restart_summary"]["slow_base_formation"]["new_watch_window_restarts"], 1)
        self.assertEqual(slow[0]["watch_window_start_date"], "2020-01-31")
        self.assertEqual(slow[2]["watch_window_start_date"], "2020-05-29")

    def test_candidate_episode_inventory_starts_at_research_window(self):
        months, signals = self.fixture()
        months[0]["date"] = "2012-12-31"
        months[0]["paths"]["v_shape_recovery"] = {
            "status": "candidate", "candidate_start_date": "2012-12-31"
        }
        result = bottom_candidate_lifecycle_audit(months, signals, as_of_date="2020-08-31")
        self.assertTrue(all(x["candidate_start_date"] >= "2013-01-01"
                            for x in result["candidate_lifecycle"]))
        self.assertEqual(result["analysis_start"], "2013-01-01")

    def test_invalid_expiry_window_rejected(self):
        with self.assertRaises(ValueError):
            bottom_candidate_lifecycle_audit([], [], expiry_months=(3, 0))


if __name__ == "__main__":
    unittest.main()
