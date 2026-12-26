import sys
import unittest
from datetime import date
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from cyb_top_auxiliary_factors import monthly_ohlcv, causal_auxiliary_top_risk_audit


class AuxiliaryTopRiskTests(unittest.TestCase):
    def daily(self, y, m, d, close, high, low, volume):
        return (date(y, m, d), close, high, low, close, volume)

    def test_monthly_aggregation_uses_completed_months_and_volume_sum(self):
        rows = [
            self.daily(2020, 1, 30, 100, 105, 95, 10),
            self.daily(2020, 1, 31, 98, 110, 90, 20),
            self.daily(2020, 2, 28, 95, 100, 92, 15),
            self.daily(2020, 3, 20, 90, 95, 85, 12),
        ]
        bars = monthly_ohlcv(rows)
        self.assertEqual(len(bars), 2)
        self.assertEqual(bars[0]["volume"], 30)
        self.assertEqual(bars[0]["high"], 110)
        self.assertEqual(bars[0]["low"], 90)
        self.assertEqual(bars[0]["close"], 98)

    def test_peak_labels_only_select_event_and_pre_peak_month_is_used(self):
        rows = []
        # Establish six months of normal volume, then a high-volume down month.
        for m, close, volume in [(1,100,100),(2,102,100),(3,104,100),
            (4,105,100),(5,103,100),(6,102,100),(7,96,200),(8,90,100)]:
            rows.append(self.daily(2020,m,28,close,close*1.02,close*.98,volume))
        labels = {"cycles": [{"cycle_type":"major_bull_candidate",
            "start_trough_date":"2019-01-04","peak_date":"2020-08-15"}]}
        out = causal_auxiliary_top_risk_audit(rows, labels)
        event = out["events"][0]
        self.assertEqual(event["last_available_month_before_peak"], "2020-07-28")
        self.assertTrue(event["pre_peak_features"]["signals"]["high_volume_down_month"])

    def test_controls_and_major_peaks_are_separated(self):
        rows = []
        y, m = 2018, 12
        while (y, m) <= (2021, 3):
            close = 100 + m
            rows.append(self.daily(y, m, 28, close, close+2, close-2, 100))
            m += 1
            if m == 13:
                y, m = y + 1, 1
        labels = {"cycles": [
            {"cycle_type":"major_bull_candidate","start_trough_date":"2012-11-30","peak_date":"2019-06-12"},
            {"cycle_type":"unresolved","start_trough_date":"2019-01-04","peak_date":"2019-04-04"},
            {"cycle_type":"unresolved","start_trough_date":"2019-06-06","peak_date":"2021-02-10"}]}
        out = causal_auxiliary_top_risk_audit(rows, labels)
        self.assertEqual(out["group_comparison"]["major_bull_peak_candidate"]["events"], 1)
        self.assertEqual(out["group_comparison"]["internal_peak_control"]["events"], 2)

    def test_volume_scale_break_is_quarantined_for_six_full_months(self):
        from datetime import timedelta
        rows = []
        start = date(2020, 1, 1)
        for i in range(20):
            d = start + timedelta(days=i)
            rows.append((d, 100, 102, 98, 100, 1000))
        feb = date(2020, 2, 1)
        for i in range(20):
            d = feb + timedelta(days=i)
            rows.append((d, 100, 102, 98, 100, 10))
        rows.append((date(2020, 2, 28), 100, 102, 98, 100, 10))
        for m in range(3, 10):
            rows.append((date(2020, m, 28), 100, 102, 98, 100, 10))
        bars = monthly_ohlcv(rows)
        feb_bar = next(x for x in bars if x["date"] == "2020-02-28")
        self.assertTrue(feb_bar["volume_scale_break"])
        self.assertFalse(feb_bar["volume_comparable"])
        labels = {"cycles": [{"cycle_type":"major_bull_candidate",
            "start_trough_date":"2019-01-04","peak_date":"2020-08-15"}]}
        out = causal_auxiliary_top_risk_audit(rows, labels)
        event = out["events"][0]
        self.assertEqual(event["last_available_month_before_peak"], "2020-07-28")
        self.assertEqual(event["pre_peak_features"]["volume_quality_status"], "scale_break_quarantine")
        self.assertIsNone(event["pre_peak_features"]["signals"]["high_volume_down_month"])
        self.assertIsNone(event["pre_peak_features"]["signals"]["volume_dryup_after_decline"])

    def test_no_volume_is_not_fabricated(self):
        rows = [self.daily(2020,m,28,100,101,99,0) for m in range(1,8)]
        out = causal_auxiliary_top_risk_audit(rows, {"cycles":[]})
        self.assertEqual(out["data_months"], 7)
        self.assertEqual(out["events"], [])


if __name__ == "__main__":
    unittest.main()
