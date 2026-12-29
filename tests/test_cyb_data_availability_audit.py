import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import cyb_data_availability_audit as a

class AvailabilityAuditTests(unittest.TestCase):
    def test_manifest_separates_computation_and_first_availability(self):
        rows=[{"date":"2026-12-21"},{"date":"2026-12-28"}]
        m=a.build_stage_manifest("features",rows,"date","2026-12-29T00:00:00Z","abc","code")
        self.assertEqual(m["computed_at_utc"],"2026-12-29T00:00:00Z")
        self.assertEqual(m["first_available_at_utc"],"")
        self.assertEqual(m["availability_status"],"UNKNOWN_NOT_RECORDED")

    def test_record_decoration_keeps_first_seen_unknown(self):
        rows=a.decorate_records([{"week_date":"2026-12-21","state":"ACTIVE"}],
                                "week_date","2026-12-29T00:00:00Z","abc","code")
        self.assertEqual(rows[0]["period_date"],"2026-12-21")
        self.assertEqual(rows[0]["computed_at_utc"],"2026-12-29T00:00:00Z")
        self.assertEqual(rows[0]["first_available_at_utc"],"")

    def test_snapshot_unchanged(self):
        rows=[{"period":"2026-12-14","close":"10"}]
        self.assertEqual(a.compare_snapshots(rows,rows,"period")["status"],"UNCHANGED")

    def test_snapshot_numeric_string_and_float_are_equivalent(self):
        old=[{"period":"2026-12-14","close":"10.000"}]
        new=[{"period":"2026-12-14","close":10.0}]
        self.assertEqual(a.compare_snapshots(old,new,"period")["status"],"UNCHANGED")

    def test_snapshot_append_only(self):
        old=[{"period":"2026-12-14","close":"10"}]
        new=old+[{"period":"2026-12-21","close":"11"}]
        result=a.compare_snapshots(old,new,"period")
        self.assertEqual(result["status"],"APPENDED")
        self.assertEqual(result["appended_dates"],["2026-12-21"])

    def test_snapshot_revision_detected(self):
        old=[{"period":"2026-12-14","close":"10"}]
        new=[{"period":"2026-12-14","close":"9.9"}]
        self.assertEqual(a.compare_snapshots(old,new,"period")["status"],"REVISED_OR_REMOVED")

    def test_removed_period_detected(self):
        old=[{"period":"2026-12-14"},{"period":"2026-12-21"}]
        new=[{"period":"2026-12-21"}]
        self.assertEqual(a.compare_snapshots(old,new,"period")["removed_dates"],["2026-12-14"])

    def test_calendar_gap_flagged_not_assumed_missing_trading_week(self):
        rows=[{"period":"2026-12-07"},{"period":"2026-12-21"}]
        result=a.compare_snapshots(rows,rows,"period")
        self.assertEqual(len(result["calendar_gaps_requiring_calendar_review"]),1)

    def test_partial_week_rejected(self):
        rows=[{"date":"2026-12-28"},{"date":"2026-12-29"}]
        with self.assertRaises(ValueError):a.assert_no_unverified_partial_week(rows)

    def test_verified_holiday_short_week_accepted(self):
        rows=[{"date":"2026-12-28"},{"date":"2026-12-31"}]
        self.assertTrue(a.assert_no_unverified_partial_week(rows,"2026-12-31"))

    def test_unordered_axis_rejected(self):
        rows=[{"date":"2026-12-28"},{"date":"2026-12-21"}]
        with self.assertRaises(ValueError):a.build_stage_manifest("x",rows,"date")

if __name__=="__main__":unittest.main()
