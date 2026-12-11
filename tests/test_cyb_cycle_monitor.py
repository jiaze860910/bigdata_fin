import importlib.util
import unittest
from datetime import date, timedelta
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("cyb", Path("tools/cyb_cycle_monitor.py"))
cyb = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cyb)

def series(values):
    start = date(2020, 1, 1)
    return [(start + timedelta(days=i), float(v)) for i, v in enumerate(values)]

class CycleMonitorTests(unittest.TestCase):
    def test_insufficient_rows_rejected_by_loader_not_engine(self):
        with self.assertRaises(ValueError):
            cyb.run([])

    def test_rebound_breaking_trough_is_failed(self):
        # 252 sessions, then 80% drawdown, new low, 20% rebound, then trough break.
        values = [100.0] * 251 + [80.0, 70.0, 84.0, 69.0]
        result = cyb.run(series(values))
        self.assertGreaterEqual(result["failed_count"], 1)
        self.assertEqual(result["events"][-1]["result"], "候选谷底被跌破")

    def test_pullback_new_low_clears_old_recovery_signal(self):
        # Enter deep phase at 80, trough 70, rebound to 84.
        # 10% pullback, recover 75%, then a lower pullback low must clear signal.
        values = [100.0] * 251 + [80.0, 70.0, 84.0, 75.0, 82.0, 74.0]
        result = cyb.run(series(values))
        self.assertEqual(result["state"], "回撤修复")
        self.assertIsNone(result["current"]["recovery75_date"])


    def test_frozen_baseline_on_real_chinext_history(self):
        data_path = Path("real_data/01_指数数据/cyb_index_daily.csv")
        result = cyb.run(cyb.load_rows(data_path))
        self.assertEqual(result["data_start"], "2010-06-01")
        self.assertEqual(result["data_end"], "2026-03-31")
        self.assertEqual(result["trading_days"], 3843)
        self.assertEqual(result["rebound_no"], 13)
        self.assertEqual(result["confirmed_count"], 5)
        self.assertEqual(result["failed_count"], 8)
        self.assertEqual(result["recovery75_count"], 5)
        self.assertEqual(result["state"], "确认后跟踪")
        self.assertEqual(result["current"]["confirmation_date"], "2025-08-18")
        self.assertEqual(result["current"]["post_confirmation_high"]["date"], "2026-01-12")
        self.assertAlmostEqual(result["current"]["post_confirmation_high"]["close"], 3388.341, places=3)

if __name__ == "__main__":
    unittest.main()
