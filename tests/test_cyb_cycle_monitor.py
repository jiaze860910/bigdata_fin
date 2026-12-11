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

if __name__ == "__main__":
    unittest.main()
