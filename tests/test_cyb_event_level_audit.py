import unittest
from datetime import date, timedelta

from cyb_event_level_audit import event_level_recovery_audit


class EventLevelRecoveryAuditTests(unittest.TestCase):
    def test_signals_are_deduplicated_and_forward_risk_is_reported(self):
        start = date(2020, 1, 3)
        bars = [(start + timedelta(days=7*i), 100.0 + i*0.5) for i in range(100)]
        signals = [
            {"date": bars[i][0].isoformat(), "phase": "major_bull_candidate",
             "monthly_context_date": "2020-01-31",
             "path_status": {"v_shape_recovery": "candidate" if i == 0 else "inactive",
                             "slow_base_formation": "inactive",
                             "bull_continuation": "watch" if i == 0 else "inactive"}}
            for i in (0, 4, 8, 40)
        ]
        confirmations = [{"date": bars[2][0].isoformat()}]
        audit = event_level_recovery_audit(
            bars, signals, confirmations, dedup_windows=(13, 26), horizons=(13, 26, 52))
        self.assertEqual(audit["version"], "1.4.1")
        self.assertEqual(audit["raw_signal_count"], 4)
        self.assertEqual(audit["by_window"]["13"]["deduplicated_event_count"], 2)
        first = audit["by_window"]["13"]["events"][0]
        self.assertEqual(first["raw_signal_count"], 3)
        self.assertTrue(first["bottom_path_active"])
        self.assertEqual(first["linked_weekly_confirmation"], bars[2][0].isoformat())
        self.assertEqual(first["forward_outcomes"]["13"]["status"], "complete")
        self.assertEqual(first["forward_outcomes"]["52"]["status"], "pending")

    def test_future_price_changes_do_not_rewrite_event_dates(self):
        start = date(2020, 1, 3)
        bars = [(start + timedelta(days=7*i), 100.0+i) for i in range(80)]
        signals = [{"date": bars[i][0].isoformat(), "phase": "unresolved", "path_status": {}}
                   for i in (2, 5, 30)]
        first = event_level_recovery_audit(bars, signals, dedup_windows=(13,))
        changed = list(bars)
        changed[-1] = (changed[-1][0], 1.0)
        second = event_level_recovery_audit(changed, signals, dedup_windows=(13,))
        self.assertEqual(first["by_window"]["13"]["deduplicated_event_count"],
                         second["by_window"]["13"]["deduplicated_event_count"])
        self.assertEqual(first["by_window"]["13"]["events"][0]["start_date"],
                         second["by_window"]["13"]["events"][0]["start_date"])

    def test_invalid_dedup_windows_are_rejected(self):
        with self.assertRaises(ValueError):
            event_level_recovery_audit([], [], dedup_windows=(13, 0))


if __name__ == "__main__":
    unittest.main()
