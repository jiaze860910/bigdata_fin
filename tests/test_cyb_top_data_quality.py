import unittest
from datetime import date, timedelta
from cyb_top_data_quality import volume_and_breadth_data_audit


class TopDataQualityAuditTests(unittest.TestCase):
    def test_normalized_volume_series_has_no_scale_break_and_has_unit_audit(self):
        rows = [(date(2026, 1, 1) + timedelta(days=i), 1, 1, 1, 1, 20_000_000_000 + i * 100_000)
                for i in range(35)]
        result = volume_and_breadth_data_audit(rows)
        self.assertEqual(result["version"], "1.6.4")
        self.assertEqual(result["volume"]["status"], "normalized_no_10x_break_detected")
        self.assertEqual(result["volume"]["unit"], "shares")
        self.assertEqual(result["volume"]["raw_to_canonical_multiplier"], 100)
        self.assertEqual(len(result["volume"]["reconciliation_samples"]), 5)
        self.assertIsNone(result["volume"]["first_detected_break"])

    def test_unresolved_large_jump_remains_flagged_after_normalization(self):
        rows = []
        start = date(2026, 3, 1)
        for i in range(25):
            rows.append((start + timedelta(days=i), 1, 1, 1, 1, 20_000_000_000))
        rows.append((start + timedelta(days=25), 1, 1, 1, 1, 200_000_000))
        result = volume_and_breadth_data_audit(rows)
        self.assertEqual(result["volume"]["status"], "break_remains_after_normalization")
        self.assertEqual(result["volume"]["first_detected_break"]["date"], "2026-03-26")

    def test_breadth_not_calculated_until_point_in_time_membership_is_complete(self):
        rows = [(date(2026, 1, 1) + timedelta(days=i), 1, 1, 1, 1, 1000) for i in range(30)]
        result = volume_and_breadth_data_audit(rows)
        breadth = result["market_breadth"]
        self.assertEqual(breadth["status"], "partial_membership_sources_found_not_yet_reconstructed")
        self.assertEqual(breadth["continuous_daily_observations"], 0)
        self.assertTrue(breadth["reconstruction_gaps"])


if __name__ == "__main__":
    unittest.main()
