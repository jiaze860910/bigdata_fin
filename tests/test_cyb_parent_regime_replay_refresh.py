import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import cyb_parent_regime_replay_refresh as refresh

def fixture():
    pairs=[];bars={}
    for day in range(2,32):
        d=f"2026-12-{day:02d}";close=2000.0+day
        pairs.append({"date":d,"tencent_close":close,"eastmoney_close":close})
        bars[d]={"close":close}
    acceptance={
        "status":"PASS","scope":"REAL_PROVIDER_COMPLETE_WEEK_SHADOW_ONLY",
        "expected_week_end":"2026-12-31","generated_latest_week":"2026-12-28",
        "tracked_data_write_performed":False,"observed_at_utc":"2027-01-01T16:38:53+00:00",
        "provider_audit_snapshot":{"status":"PASS","recent_close_sessions":30,
            "audit_age_seconds":107.3,"probe_observed_at_utc":"2027-01-01T16:37:07+00:00"},
        "provider_cross_check":{"recent_close_match":True,"recent_close_max_abs_diff":0.0,
            "recent_close_pairs":pairs}
    }
    return acceptance,bars

class PriorAcceptanceTests(unittest.TestCase):
    def test_prior_dual_source_acceptance_revalidated(self):
        acceptance,bars=fixture()
        out=refresh.validate_prior_acceptance(acceptance,"2026-12-31",bars)
        self.assertEqual(out["status"],"PASS_PRIOR_V0_5_DUAL_SOURCE_AUDIT_REVALIDATED")
        self.assertEqual(out["sessions_rechecked_against_current_tencent"],30)
        self.assertEqual(out["max_current_tencent_vs_prior_tencent_close_diff"],0.0)

    def test_current_tencent_mismatch_rejected(self):
        acceptance,bars=fixture()
        bars["2026-12-31"]["close"]+=1
        with self.assertRaisesRegex(ValueError,"close mismatch"):
            refresh.validate_prior_acceptance(acceptance,"2026-12-31",bars)

    def test_nonpassing_acceptance_rejected(self):
        acceptance,bars=fixture()
        acceptance["status"]="FAIL"
        with self.assertRaisesRegex(ValueError,"not a passing"):
            refresh.validate_prior_acceptance(acceptance,"2026-12-31",bars)

    def test_missing_close_pair_rejected(self):
        acceptance,bars=fixture()
        acceptance["provider_cross_check"]["recent_close_pairs"].pop()
        with self.assertRaisesRegex(ValueError,"30 passing close pairs"):
            refresh.validate_prior_acceptance(acceptance,"2026-12-31",bars)

if __name__=="__main__":unittest.main()
