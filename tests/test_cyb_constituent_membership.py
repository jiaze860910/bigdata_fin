import unittest
from cyb_constituent_membership import (
    INITIAL_COMPOSITION, RULE_HISTORY, VERIFIED_ADJUSTMENT_EVENTS,
    STRUCTURED_CODE_LISTS, build_constituent_membership_audit,
)


class ConstituentMembershipAuditTests(unittest.TestCase):
    def test_rule_change_date_is_explicit_and_source_backed(self):
        self.assertEqual(RULE_HISTORY[0]["frequency"], "quarterly")
        self.assertEqual(RULE_HISTORY[1]["frequency"], "semiannual")
        self.assertEqual(RULE_HISTORY[1]["start_date"], "2019-03-01")
        audit = build_constituent_membership_audit()
        self.assertEqual(audit["rule_frequency_transition_date"], "2019-03-01")

    def test_launch_roster_count_is_not_misrepresented_as_extracted(self):
        self.assertEqual(INITIAL_COMPOSITION["constituent_count"], 78)
        self.assertEqual(INITIAL_COMPOSITION["codes_extracted"], 0)

    def test_event_register_provenance_and_date_order(self):
        dates = [x["notice_date"] for x in VERIFIED_ADJUSTMENT_EVENTS]
        self.assertEqual(dates, sorted(dates))
        self.assertEqual(len(dates), len(set(dates)))
        for event in VERIFIED_ADJUSTMENT_EVENTS:
            self.assertTrue(event["url"].startswith("https://"))
            self.assertTrue(event["row_extraction"])
            self.assertEqual(len(event["notice_date"]), 10)
            if event["effective_date"]:
                self.assertEqual(len(event["effective_date"]), 10)

    def test_partial_event_register_never_claims_complete_membership(self):
        audit = build_constituent_membership_audit()
        self.assertGreaterEqual(audit["adjustment_event_count"], 25)
        self.assertGreater(audit["events_with_verified_effective_date"], 0)
        self.assertEqual(audit["membership_interval_count"], 0)
        self.assertEqual(audit["breadth_observations"], 0)
        self.assertEqual(audit["point_in_time_membership_coverage"], "not_established")

    def test_v167_structured_official_code_lists_are_well_formed(self):
        audit = build_constituent_membership_audit()
        self.assertEqual(audit["version"], "1.6.7")
        self.assertGreaterEqual(audit["events_with_structured_code_lists"], 8)
        for notice_date, codes in STRUCTURED_CODE_LISTS.items():
            self.assertEqual(len(codes["adds"]), len(set(codes["adds"])))
            self.assertEqual(len(codes["removes"]), len(set(codes["removes"])))
            self.assertTrue(all(len(code) == 6 and code.isdigit() for code in codes["adds"] + codes["removes"]))
            self.assertFalse(set(codes["adds"]) & set(codes["removes"]))
            event = next(x for x in audit["adjustment_events"] if x["notice_date"] == notice_date)
            self.assertEqual(event["adds_count"], len(codes["adds"]))
            self.assertEqual(event["removes_count"], len(codes["removes"]))
            self.assertEqual(event["row_extraction"], "codes_structured_verified")

    def test_no_formal_strategy_changes(self):
        self.assertTrue(build_constituent_membership_audit()["formal_rules_changed"] is False)


if __name__ == "__main__":
    unittest.main()
