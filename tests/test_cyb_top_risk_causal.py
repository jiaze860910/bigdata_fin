import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from cyb_top_risk_causal import causal_top_risk_replay


def row(day, score=0, structural=False):
    return {
        "date": day, "close": 90 if score >= 2 else 110,
        "ema": {"3": 100, "5": 101, "8": 102, "10": 105, "20": 100, "50": 95},
        "ema_slopes_3m_pct": {
            "3": -1 if score >= 3 else 1, "5": -1 if score >= 3 else 1,
            "8": -1 if score >= 3 else 1, "10": -1 if score >= 2 else 1,
            "20": -1 if structural else 1},
        "ema_negative_slope_count": 3 if score >= 2 else 0,
        "fan_contraction_streak_months": 2 if score >= 3 else 0,
        "price_vs_ema50_pct": -2 if structural else 10,
        "ema50_slope_3m_pct": -1 if structural else 1}


class CausalTopRiskTests(unittest.TestCase):
    def test_only_months_before_peak_are_eligible(self):
        rows = [row("2020-01-31"), row("2020-02-28", 2),
                row("2020-03-31", 3), row("2020-04-30", 0), row("2020-05-29", 0)]
        labels = {"cycles": [{"cycle_type": "major_bull_candidate",
            "start_trough_date": "2019-01-04", "peak_date": "2020-03-15"}]}
        ev = causal_top_risk_replay(rows, labels)["event_score"][0]
        self.assertEqual(ev["last_available_month_before_peak"], "2020-02-28")
        self.assertTrue(ev["pre_peak_alert_active"])
        self.assertEqual(ev["alert_start_date"], "2020-02-28")
        self.assertFalse(ev["high_risk_before_peak"])
        self.assertTrue(ev["fresh_alert_within_3m"])
        self.assertTrue(ev["fresh_alert_within_6m"])

    def test_stale_active_alert_is_not_fresh(self):
        import calendar
        y, m = 2016, 2
        rows = []
        while (y, m) <= (2019, 2):
            last = calendar.monthrange(y, m)[1]
            rows.append(row(f"{y:04d}-{m:02d}-{last:02d}", 2))
            m += 1
            if m == 13:
                y, m = y + 1, 1
        rows.append(row("2019-03-29", 0))
        labels = {"cycles": [{"cycle_type": "unresolved",
            "start_trough_date": "2019-01-04", "peak_date": "2019-04-04"}]}
        ev = causal_top_risk_replay(rows, labels)["event_score"][0]
        self.assertTrue(ev["pre_peak_alert_active"])
        self.assertEqual(ev["alert_age_months"], 38)
        self.assertFalse(ev["fresh_alert_within_6m"])
        self.assertFalse(ev["fresh_alert_within_12m"])

    def test_alert_revoked_after_two_low_score_months(self):
        rows = [row("2020-01-31", 2), row("2020-02-28", 0),
                row("2020-03-31", 0), row("2020-04-30", 2)]
        out = causal_top_risk_replay(rows, {"cycles": []})
        self.assertEqual(out["episode_count"], 2)
        self.assertEqual(out["episodes"][0]["revoked_date"], "2020-03-31")
        self.assertEqual(out["episodes"][1]["start_date"], "2020-04-30")

    def test_high_risk_and_structural_confirmation_are_separate(self):
        out = causal_top_risk_replay([row("2020-01-31", 3, True)], {"cycles": []})
        self.assertEqual(out["episodes"][0]["first_high_risk_date"], "2020-01-31")
        self.assertEqual(out["episodes"][0]["first_structural_confirmation_date"], "2020-01-31")

    def test_internal_peaks_are_controls(self):
        labels = {"cycles": [
            {"cycle_type": "major_bull_candidate", "start_trough_date": "2012-11-30", "peak_date": "2015-06-12"},
            {"cycle_type": "unresolved", "start_trough_date": "2019-01-04", "peak_date": "2019-04-04"},
            {"cycle_type": "unresolved", "start_trough_date": "2019-06-06", "peak_date": "2021-02-10"}]}
        out = causal_top_risk_replay([row("2019-03-29", 2), row("2021-01-29", 0)], labels)
        self.assertEqual(out["group_comparison"]["major_bull_peak_candidate"]["events"], 1)
        self.assertEqual(out["group_comparison"]["internal_peak_control"]["events"], 2)

    def test_invalid_parameters_rejected(self):
        with self.assertRaises(ValueError):
            causal_top_risk_replay([], {}, alert_score=4, high_risk_score=3)


if __name__ == "__main__":
    unittest.main()
