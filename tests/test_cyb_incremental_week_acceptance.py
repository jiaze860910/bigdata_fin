import sys,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import cyb_incremental_week_acceptance as inc

def row(d,close="100"):
    return {"date":d,"open":close,"high":str(float(close)+1),
            "low":str(float(close)-1),"close":close,"volume":"1000"}

class IncrementalWeekAcceptanceTests(unittest.TestCase):
    def provider_audit_fixture(self):
        pairs=[]
        bars={}
        for day in range(2,32):
            d=f"2026-12-{day:02d}"
            close=100.0+day
            pairs.append({"date":d,"tencent_close":close,"eastmoney_close":close})
            bars[d]={"close":close}
        audit={
            "probe_observed_at_utc":datetime.now(timezone.utc).isoformat(),
            "audit_status":"PASS",
            "providers":{
                "tencent":{"latest_bar_date":"2026-12-31"},
                "eastmoney":{"latest_bar_date":"2026-12-31"}
            },
            "cross_source_close_check":{
                "recent_close_match":True,"recent_close_sessions":30,
                "recent_close_max_abs_diff":0.0,"recent_close_pairs":pairs
            }
        }
        return audit,bars

    def test_fresh_provider_audit_artifact_passes(self):
        audit,bars=self.provider_audit_fixture()
        result=inc.validate_provider_audit(audit,bars,"2026-12-31")
        self.assertEqual(result["status"],"PASS")
        self.assertEqual(result["recent_close_sessions"],30)
        self.assertEqual(result["recent_close_end"],"2026-12-31")

    def test_stale_provider_audit_artifact_rejected(self):
        audit,bars=self.provider_audit_fixture()
        audit["probe_observed_at_utc"]=(datetime.now(timezone.utc)-timedelta(hours=1)).isoformat()
        with self.assertRaisesRegex(ValueError,"freshness"):
            inc.validate_provider_audit(audit,bars,"2026-12-31")

    def test_provider_audit_must_match_current_tencent_snapshot(self):
        audit,bars=self.provider_audit_fixture()
        bars["2026-12-31"]["close"]+=1.0
        with self.assertRaisesRegex(ValueError,"agree with current Tencent"):
            inc.validate_provider_audit(audit,bars,"2026-12-31")

    def test_bounded_provider_history_merges_with_local_baseline(self):
        previous=[row("2010-06-01"),row("2024-05-13"),row("2026-12-25")]
        provider=[row("2024-05-14"),row("2026-12-25"),row("2026-12-28")]
        merged=inc.merge_provider_with_baseline(previous,provider)
        self.assertEqual(len(merged),5)
        self.assertEqual(merged[0]["date"],"2010-06-01")
        self.assertEqual(merged[-1]["date"],"2026-12-28")

    def test_provider_history_deletion_inside_returned_window_rejected(self):
        previous=[row("2010-06-01"),row("2024-05-14"),row("2024-05-15"),row("2026-12-25")]
        provider=[row("2024-05-14"),row("2026-12-25"),row("2026-12-28")]
        with self.assertRaisesRegex(ValueError,"omitted historical dates"):
            inc.validate_provider_window(previous,provider)

    def test_provider_bounded_window_does_not_flag_older_baseline(self):
        previous=[row("2010-06-01"),row("2024-05-13"),row("2024-05-14"),row("2026-12-25")]
        provider=[row("2024-05-14"),row("2026-12-25"),row("2026-12-28")]
        result=inc.validate_provider_window(previous,provider)
        self.assertEqual(result["provider_window_start"],"2024-05-14")
        self.assertEqual(result["missing_baseline_sessions"],[])

    def test_complete_2027_week_passes(self):
        previous=[row("2026-12-31")]
        current=previous+[row(d) for d in
            ["2027-01-04","2027-01-05","2027-01-06","2027-01-07","2027-01-08"]]
        result=inc.validate_complete_increment(previous,current,"2027-01-08")
        self.assertEqual(result["status"],"APPENDED_COMPLETE_WEEK")
        self.assertEqual(len(result["week_sessions"]),5)

    def test_incomplete_week_rejected(self):
        previous=[row("2026-12-31")]
        current=previous+[row(d) for d in
            ["2027-01-04","2027-01-05","2027-01-06","2027-01-07"]]
        with self.assertRaisesRegex(ValueError,"has not reached"):
            inc.validate_complete_increment(previous,current,"2027-01-08")

    def test_missing_session_rejected(self):
        previous=[row("2026-12-31")]
        current=previous+[row(d) for d in
            ["2027-01-04","2027-01-05","2027-01-07","2027-01-08"]]
        with self.assertRaisesRegex(ValueError,"incomplete"):
            inc.validate_complete_increment(previous,current,"2027-01-08")

    def test_historical_revision_rejected(self):
        previous=[row("2026-12-31","100")]
        current=[row("2026-12-31","99")]+[row(d) for d in
            ["2027-01-04","2027-01-05","2027-01-06","2027-01-07","2027-01-08"]]
        with self.assertRaisesRegex(ValueError,"revised"):
            inc.validate_complete_increment(previous,current,"2027-01-08")

    def test_two_decimal_provider_rounding_is_not_a_revision(self):
        previous=[{
            "date":"2026-12-31","open":"100.005","high":"101.005",
            "low":"99.005","close":"100.005","volume":"1000"
        }]
        rounded=[{
            "date":"2026-12-31","open":"100.01","high":"101.01",
            "low":"99.01","close":"100.01","volume":"1000"
        }]
        current=rounded+[row(d) for d in
            ["2027-01-04","2027-01-05","2027-01-06","2027-01-07","2027-01-08"]]
        result=inc.validate_complete_increment(previous,current,"2027-01-08")
        self.assertEqual(result["revised_dates"],[])
        self.assertEqual(result["ohlc_revision_tolerance_points"],0.01)

    def test_historical_revision_above_precision_tolerance_rejected(self):
        previous=[row("2026-12-31","100")]
        current=[row("2026-12-31","100.02")]+[row(d) for d in
            ["2027-01-04","2027-01-05","2027-01-06","2027-01-07","2027-01-08"]]
        with self.assertRaisesRegex(ValueError,"revised"):
            inc.validate_complete_increment(previous,current,"2027-01-08")

    def test_removed_history_rejected(self):
        previous=[row("2026-12-30"),row("2026-12-31")]
        current=[row("2026-12-31")]+[row(d) for d in
            ["2027-01-04","2027-01-05","2027-01-06","2027-01-07","2027-01-08"]]
        with self.assertRaisesRegex(ValueError,"revised/removed"):
            inc.validate_complete_increment(previous,current,"2027-01-08")

    def test_non_session_week_end_rejected(self):
        previous=[row("2026-12-31")]
        current=previous+[row("2027-01-04"),row("2027-01-05")]
        with self.assertRaisesRegex(ValueError,"not an official"):
            inc.validate_complete_increment(previous,current,"2027-01-03")

    def test_official_short_holiday_week_passes(self):
        previous=[row("2026-12-25")]
        current=previous+[row(d) for d in
            ["2026-12-28","2026-12-29","2026-12-30","2026-12-31"]]
        result=inc.validate_complete_increment(previous,current,"2026-12-31")
        self.assertEqual(result["week_sessions"],
                         ["2026-12-28","2026-12-29","2026-12-30","2026-12-31"])

if __name__=="__main__":unittest.main()

# Controlled real-week acceptance trigger: provider preflight verified 2026-12-31 data.
