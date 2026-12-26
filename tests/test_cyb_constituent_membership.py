import unittest
from cyb_constituent_membership import (
    ADJUSTMENT_SOURCES, build_constituent_membership_audit,
)


class ConstituentMembershipAuditTests(unittest.TestCase):
    def test_source_records_are_unique_and_have_urls(self):
        keys = [(x["notice_date"], x["source"]) for x in ADJUSTMENT_SOURCES]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(all(x["url"].startswith("https://") for x in ADJUSTMENT_SOURCES))

    def test_effective_dates_are_not_fabricated(self):
        for row in ADJUSTMENT_SOURCES:
            if row["effective_date"] is not None:
                self.assertEqual(len(row["effective_date"]), 10)
                self.assertEqual(row["effective_date"][4], "-")
                self.assertEqual(row["effective_date"][7], "-")

    def test_incomplete_sources_never_emit_membership_or_breadth(self):
        audit = build_constituent_membership_audit()
        self.assertEqual(audit["membership_interval_count"], 0)
        self.assertEqual(audit["breadth_observations"], 0)
        self.assertEqual(audit["point_in_time_membership_coverage"], "not_established")
        self.assertIn("not_yet_reconstructed", audit["status"])

    def test_rule_frequency_change_is_explicitly_unresolved(self):
        audit = build_constituent_membership_audit()
        self.assertIsNone(audit["frequency_regime"]["transition_date"])
        self.assertIn("Do not assume", audit["frequency_regime"]["decision"])

    def test_all_records_have_provenance_fields(self):
        for row in ADJUSTMENT_SOURCES:
            if row["notice_date"] is not None:
                self.assertEqual(len(row["notice_date"]), 10)
                self.assertEqual(row["notice_date"][4], "-")
                self.assertEqual(row["notice_date"][7], "-")
            self.assertTrue(row["source"])
            self.assertTrue(row["evidence"])
            self.assertTrue(row["url"])


if __name__ == "__main__":
    unittest.main()
