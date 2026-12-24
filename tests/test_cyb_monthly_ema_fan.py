import unittest
from datetime import date

from cyb_monthly_ema_fan import monthly_closes, monthly_ema_fan_audit, monthly_ema_fan_states


class MonthlyEmaFanTests(unittest.TestCase):
    def test_excludes_incomplete_latest_calendar_month(self):
        rows = [
            (date(2026, 10, 30), 100),
            (date(2026, 11, 30), 90),
            (date(2026, 12, 24), 85),
        ]
        months = monthly_closes(rows)
        self.assertEqual([x["date"] for x in months], ["2026-10-30", "2026-11-30"])

    def test_includes_month_when_last_data_date_is_month_end(self):
        rows = [
            (date(2026, 10, 30), 100),
            (date(2026, 11, 30), 90),
            (date(2026, 12, 31), 85),
        ]
        months = monthly_closes(rows)
        self.assertEqual(months[-1]["date"], "2026-12-31")

    def test_states_are_causal_and_do_not_use_future_rows(self):
        rows = []
        value = 1000.0
        for month in range(1, 61):
            if month < 30:
                value *= 0.97
            else:
                value *= 1.025
            rows.append((date(2020 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        full = monthly_ema_fan_states(rows)
        partial = monthly_ema_fan_states(rows[:40])
        self.assertEqual(full[39], partial[-1])
        self.assertEqual(full[39]["date"], rows[39][0].isoformat())

    def test_audit_separates_retrospective_labels(self):
        rows = []
        value = 1000.0
        for month in range(1, 85):
            value *= 0.98 if month < 36 else 1.02
            rows.append((date(2020 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        audit = monthly_ema_fan_audit(
            rows, {"cycles": [{
                "cycle_type": "major_bull_candidate", "start_trough_date": "2022-12-28",
                "peak_date": "2023-12-28", "rise_pct_range": [50, 60],
            }]}, "2026-12-28"
        )
        self.assertTrue(audit["research_only"])
        self.assertTrue(audit["historical_phase_comparison"][0]["retrospective_label_only"])
        self.assertEqual(audit["version"], "1.2.4")


    def test_fan_width_records_sharp_convergence(self):
        rows = []
        value = 1000.0
        for month in range(1, 85):
            if month <= 48:
                value *= 0.97
            else:
                value *= 1.04
            rows.append((date(2020 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        states = monthly_ema_fan_states(rows)
        self.assertTrue(all("fan_width_pct" in x for x in states))
        self.assertTrue(all("fan_convergence_event" in x for x in states))


if __name__ == "__main__":
    unittest.main()
