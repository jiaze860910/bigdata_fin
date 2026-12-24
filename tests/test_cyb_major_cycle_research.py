import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from cyb_major_cycle_research import weekly_bars, retrospective_pivots, walk_forward, build_report


class MajorCycleResearchTests(unittest.TestCase):
    def test_weekly_uses_last_available_session(self):
        rows = [(date(2024, 1, 1), 100.0), (date(2024, 1, 3), 105.0),
                (date(2024, 1, 8), 110.0)]
        self.assertEqual(weekly_bars(rows), [(date(2024, 1, 3), 105.0),
                                             (date(2024, 1, 8), 110.0)])

    def test_zigzag_separates_pivot_date_and_confirmation_date(self):
        start = date(2020, 1, 6)
        values = [100, 110, 120, 115, 100, 90, 95, 110]
        weekly = [(start + timedelta(days=7*i), float(v)) for i, v in enumerate(values)]
        pivots = retrospective_pivots(weekly, 0.15)
        self.assertTrue(pivots)
        self.assertIn("date", pivots[0])
        self.assertIn("confirmed_date", pivots[0])
        self.assertGreaterEqual(pivots[0]["confirmed_date"], pivots[0]["date"])

    def test_walk_forward_has_no_future_length_dependency(self):
        start = date(2013, 1, 7)
        values = [100 + i for i in range(100)] + [200 - i for i in range(20)]
        weekly = [(start + timedelta(days=7*i), float(v)) for i, v in enumerate(values)]
        full = walk_forward(weekly)["weekly_states"]
        prefix = walk_forward(weekly[:80])["weekly_states"]
        self.assertEqual(full[79], prefix[-1])

    def test_report_contains_two_separate_tracks(self):
        start = date(2010, 1, 4)
        rows = [(start + timedelta(days=i), 100 + (i % 30)) for i in range(500)]
        report = build_report(rows)
        self.assertIn("retrospective_threshold_sensitivity", report)
        self.assertIn("walk_forward", report)
        self.assertTrue(report["limitations"])


if __name__ == "__main__":
    unittest.main()
