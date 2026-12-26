import unittest
from datetime import date, timedelta
from cyb_top_data_quality import volume_and_breadth_data_audit


class TopDataQualityAuditTests(unittest.TestCase):
    def test_detects_volume_scale_discontinuity_and_preserves_unknown_provenance(self):
        rows = []
        start = date(2026, 3, 1)
        for i in range(25):
            rows.append((start + timedelta(days=i), 1, 1, 1, 1, 20_000_000_000))
        rows.append((start + timedelta(days=25), 1, 1, 1, 1, 200_000_000))
        result = volume_and_breadth_data_audit(rows)
        self.assertEqual(result["volume"]["first_detected_break"]["date"], "2026-03-26")
        self.assertEqual(result["volume"]["status"], "discontinuous_source_or_unit_unverified")
        self.assertFalse(result["volume"]["source_lineage"]["historical_row_level_source_tags"])
        self.assertEqual(result["market_breadth"]["status"], "not_sufficient_for_longitudinal_research")
        self.assertIsNone(result["market_breadth"]["coverage_start"])

    def test_no_break_does_not_claim_verified_provider_lineage(self):
        rows = [(date(2026, 1, 1) + timedelta(days=i), 1, 1, 1, 1, 1000) for i in range(30)]
        result = volume_and_breadth_data_audit(rows)
        self.assertEqual(result["volume"]["status"], "no_10x_break_detected")
        self.assertIsNone(result["volume"]["source_lineage"]["historical_row_level_source_tags"])


if __name__ == "__main__":
    unittest.main()
