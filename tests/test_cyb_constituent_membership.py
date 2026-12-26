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
        self.assertEqual(INITIAL_COMPOSITION["codes_extracted"], 78)
        self.assertEqual(len(INITIAL_COMPOSITION["codes"]), 78)
        self.assertNotIn("300060", INITIAL_COMPOSITION["codes"])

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
        self.assertGreater(audit["membership_interval_count"], 100)
        self.assertEqual(audit["breadth_observations"], 0)
        self.assertEqual(audit["point_in_time_membership_coverage"], "partial_verified_2010-06-01_to_2012-10-07")

    def test_v167_structured_official_code_lists_are_well_formed(self):
        audit = build_constituent_membership_audit()
        self.assertEqual(audit["version"], "1.7.4")
        self.assertGreaterEqual(audit["events_with_structured_code_lists"], 25)
        for notice_date, codes in STRUCTURED_CODE_LISTS.items():
            self.assertEqual(len(codes["adds"]), len(set(codes["adds"])))
            self.assertEqual(len(codes["removes"]), len(set(codes["removes"])))
            self.assertTrue(all(len(code) == 6 and code.isdigit() for code in codes["adds"] + codes["removes"]))
            self.assertFalse(set(codes["adds"]) & set(codes["removes"]))
            event = next(x for x in audit["adjustment_events"] if x["notice_date"] == notice_date)
            self.assertEqual(event["adds_count"], len(codes["adds"]))
            self.assertEqual(event["removes_count"], len(codes["removes"]))
            self.assertIn(event["row_extraction"], ("codes_structured_verified", "codes_structured_crossreferenced"))

    def test_v168_early_event_reconstruction_and_effective_dates(self):
        audit = build_constituent_membership_audit()
        events = {x["notice_date"]: x for x in audit["adjustment_events"]}
        expected = {
            "2010-12-13": ("2011-01-04", 8),
            "2011-03-14": ("2011-04-01", 10),
            "2011-06-20": ("2011-07-01", 9),
            "2011-09-19": ("2011-10-10", 5),
            "2011-12-13": ("2012-01-04", 2),
            "2012-03-12": ("2012-04-05", 8),
            "2012-06-15": ("2012-07-02", 3),
            "2012-09-10": ("2012-10-08", 5),
        }
        for notice_date, (effective_date, count) in expected.items():
            self.assertEqual(events[notice_date]["effective_date"], effective_date)
            self.assertEqual(events[notice_date]["adds_count"], count)
            self.assertEqual(events[notice_date]["removes_count"], count)
            self.assertIn(notice_date, STRUCTURED_CODE_LISTS)
        self.assertGreater(audit["membership_interval_count"], 100)
        self.assertEqual(audit["breadth_observations"], 0)

    def test_v170_official_2013_to_2018_event_code_lists_and_dates(self):
        audit = build_constituent_membership_audit()
        events = {x["notice_date"]: x for x in audit["adjustment_events"]}
        expected = {
            "2013-03-18": ("2013-04-01", 7),
            "2013-06-17": ("2013-07-01", 8),
            "2014-09-15": ("2014-10-08", 6),
            "2014-12-15": ("2015-01-05", 5),
            "2015-09-14": ("2015-10-08", 8),
            "2017-03-13": ("2017-04-05", 6),
            "2017-09-11": ("2017-10-09", 5),
            "2018-09-10": ("2018-10-08", 7),
            "2018-12-10": ("2019-01-02", 5),
        }
        for notice_date, (effective_date, count) in expected.items():
            event = events[notice_date]
            self.assertEqual(event["effective_date"], effective_date)
            self.assertEqual(event["adds_count"], count)
            self.assertEqual(event["removes_count"], count)
            self.assertEqual(event["row_extraction"], "codes_structured_verified")
            self.assertTrue(event["code_list_source_url"].startswith("https://"))
        self.assertEqual(audit["event_register_expansion"]["newly_structured_event_count"], 15)
        self.assertEqual(audit["event_register_expansion"]["newly_structured_addition_codes"], 95)
        self.assertEqual(audit["event_register_expansion"]["newly_structured_removal_codes"], 95)

    def test_v172_official_2013_and_2016_code_lists(self):
        audit = build_constituent_membership_audit()
        events = {x["notice_date"]: x for x in audit["adjustment_events"]}
        expected = {
            "2013-12-09": ("2014-01-02",
                ["300056","300075","300148","300205","300244","300253","300336"],
                ["300021","300102","300103","300136","300175","300181","300267"]),
            "2016-06-20": ("2016-07-01",
                ["300009","300014","300098","300152","300205","300364","300496"],
                ["300004","300012","300039","300266","300359","300276","300413"]),
        }
        for notice, (effective, adds, removes) in expected.items():
            event = events[notice]
            self.assertEqual(event["effective_date"], effective)
            self.assertEqual(event["adds_codes"], adds)
            self.assertEqual(event["removes_codes"], removes)
            self.assertEqual(event["row_extraction"], "codes_structured_verified")
            self.assertEqual(event["adds_count"], 7)
            self.assertEqual(event["removes_count"], 7)
            self.assertEqual(event["code_list_source_url"].startswith("https://"), True)
        expansion = audit["event_register_expansion"]
        self.assertEqual(expansion["newly_structured_event_count"], 15)
        self.assertEqual(expansion["newly_structured_addition_codes"], 95)
        self.assertEqual(expansion["newly_structured_removal_codes"], 95)
        self.assertEqual(audit["membership_replay"]["coverage_end_inclusive"], "2012-10-07")
        self.assertEqual(audit["breadth_observations"], 0)

    def test_v174_constituent_reconstruction_is_parked_and_non_blocking(self):
        audit = build_constituent_membership_audit()
        self.assertEqual(audit["version"], "1.7.4")
        self.assertEqual(audit["status"], "parked_auxiliary_research_not_a_cycle_engine_dependency")
        self.assertEqual(audit["blocking_gaps"], [])
        self.assertEqual(audit["next_required_steps"], [])
        self.assertEqual(audit["research_priority"], "parked_low_priority")
        self.assertFalse(audit["cycle_engine_dependency"])
        self.assertEqual(audit["membership_replay"]["coverage_end_inclusive"], "2012-10-07")
        self.assertEqual(audit["breadth_observations"], 0)
        self.assertTrue(audit["deferred_limitations"])

    def test_v173_official_2014_and_2018_code_lists(self):
        audit = build_constituent_membership_audit()
        events = {x["notice_date"]: x for x in audit["adjustment_events"]}
        expected = {
            "2014-06-16": ("2014-07-01",
                ["300181","300203","300223","300267","300297","300307"],
                ["300048","300110","300119","300135","300172","300229"]),
            "2018-06-11": ("2018-07-02",
                ["300101","300188","300226","300373","300601"],
                ["300077","300118","300148","300257","300284"]),
        }
        for notice, (effective, adds, removes) in expected.items():
            event = events[notice]
            self.assertEqual(event["effective_date"], effective)
            self.assertEqual(event["adds_codes"], adds)
            self.assertEqual(event["removes_codes"], removes)
            self.assertEqual(event["row_extraction"], "codes_structured_verified")
            self.assertEqual(event["adds_count"], len(adds))
            self.assertEqual(event["removes_count"], len(removes))
            self.assertTrue(event["code_list_source_url"].startswith("https://"))
        expansion = audit["event_register_expansion"]
        self.assertEqual(expansion["newly_structured_notice_dates"], ["2013-03-18","2013-06-17","2013-12-09","2014-06-16","2014-09-15","2014-12-15","2015-03-09","2015-06-08","2015-09-14","2016-06-20","2017-03-13","2017-09-11","2018-06-11","2018-09-10","2018-12-10"])
        self.assertEqual(expansion["newly_structured_event_count"], 15)
        self.assertEqual(expansion["newly_structured_addition_codes"], 95)
        self.assertEqual(expansion["newly_structured_removal_codes"], 95)
        self.assertEqual(audit["membership_replay"]["coverage_end_inclusive"], "2012-10-07")
        self.assertEqual(audit["breadth_observations"], 0)

    def test_v171_crossreferenced_2015_event_code_lists(self):
        audit = build_constituent_membership_audit()
        events = {x["notice_date"]: x for x in audit["adjustment_events"]}
        expected = {
            "2015-03-09": ("2015-04-01", ["300010","300033","300085","300178","300271","300386"],
                           ["300128","300187","300215","300245","300303","300307"]),
            "2015-06-08": ("2015-07-01", ["300009","300045","300065","300129","300181","300298","300336"],
                           ["300032","300156","300166","300324","300367","300408","300433"]),
        }
        for notice, (effective, adds, removes) in expected.items():
            event = events[notice]
            self.assertEqual(event["effective_date"], effective)
            self.assertEqual(event["adds_codes"], adds)
            self.assertEqual(event["removes_codes"], removes)
            self.assertEqual(event["row_extraction"], "codes_structured_crossreferenced")
            self.assertEqual(event["adds_count"], len(adds))
            self.assertEqual(event["removes_count"], len(removes))
        expansion = audit["event_register_expansion"]
        self.assertEqual(expansion["newly_structured_event_count"], 15)
        self.assertEqual(expansion["newly_structured_addition_codes"], 95)
        self.assertEqual(expansion["newly_structured_removal_codes"], 95)
        self.assertEqual(audit["membership_replay"]["coverage_end_inclusive"], "2012-10-07")
        self.assertEqual(audit["breadth_observations"], 0)

    def test_v170_keeps_membership_coverage_partial_despite_more_events(self):
        audit = build_constituent_membership_audit()
        self.assertEqual(audit["membership_replay"]["coverage_end_inclusive"], "2012-10-07")
        self.assertEqual(audit["point_in_time_membership_coverage"], "partial_verified_2010-06-01_to_2012-10-07")
        self.assertEqual(audit["breadth_observations"], 0)
        self.assertGreater(audit["events_with_structured_code_lists"], 16)

    def test_v169_initial_roster_and_22_automatic_additions_reconcile_to_100(self):
        audit = build_constituent_membership_audit()
        self.assertEqual(len(INITIAL_COMPOSITION["codes"]), 78)
        self.assertEqual(len(set(INITIAL_COMPOSITION["codes"])), 78)
        self.assertEqual(len(audit["automatic_additions"]), 22)
        self.assertEqual(len({x["code"] for x in audit["automatic_additions"]}), 22)
        self.assertFalse(set(INITIAL_COMPOSITION["codes"]) & {x["code"] for x in audit["automatic_additions"]})
        self.assertEqual(audit["launch_to_cap_reconciliation"]["total_at_lock"], 100)
        self.assertEqual(audit["launch_to_cap_reconciliation"]["lock_date"], "2010-08-20")
        last_group = audit["automatic_inclusion_groups"][-1]
        self.assertEqual(last_group["effective_date"], "2010-08-20")
        self.assertEqual(last_group["codes"], ["300099", "300100", "300101"])
        self.assertEqual(last_group["count_after_inclusion"], 100)

    def test_v169_partial_membership_replay_has_exact_coverage_and_snapshots(self):
        audit = build_constituent_membership_audit()
        intervals = audit["membership_intervals"]
        self.assertEqual(audit["membership_interval_count"], len(intervals))
        self.assertEqual(audit["membership_replay"]["quarterly_events_replayed"], 7)
        self.assertEqual(audit["membership_replay"]["coverage_end_inclusive"], "2012-10-07")
        self.assertEqual(audit["membership_replay"]["active_constituents_at_coverage_end"], 100)
        for item in intervals:
            self.assertEqual(len(item["code"]), 6)
            self.assertLess(item["start_date"], item["end_date_exclusive"])
        def active_count(day):
            return sum(x["start_date"] <= day < x["end_date_exclusive"] for x in intervals)
        self.assertEqual(active_count("2010-06-01"), 78)
        self.assertEqual(active_count("2010-06-03"), 82)
        self.assertEqual(active_count("2010-06-09"), 86)
        self.assertEqual(active_count("2010-08-20"), 100)
        self.assertEqual(active_count("2012-10-07"), 100)
        self.assertEqual(active_count("2012-10-08"), 0)

    def test_no_formal_strategy_changes(self):
        self.assertTrue(build_constituent_membership_audit()["formal_rules_changed"] is False)


if __name__ == "__main__":
    unittest.main()
