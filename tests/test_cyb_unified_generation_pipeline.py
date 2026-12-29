import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import cyb_unified_generation_pipeline as p

class UnifiedGenerationPipelineTests(unittest.TestCase):
    def test_daily_rejects_duplicate_dates(self):
        rows=[
            {"date":"2026-01-05","open":"10","high":"11","low":"9","close":"10","volume":"100"},
            {"date":"2026-01-05","open":"10","high":"11","low":"9","close":"10","volume":"100"},
        ]
        with self.assertRaises(ValueError):
            p.validate_daily(rows)

    def test_daily_rejects_invalid_ohlc(self):
        rows=[{"date":"2026-01-05","open":"10","high":"8","low":"9","close":"10","volume":"100"}]
        with self.assertRaises(ValueError):
            p.validate_daily(rows)

    def test_weekly_aggregation_uses_calendar_monday(self):
        rows=[
            {"date":"2026-01-05","open":"10","high":"12","low":"9","close":"11","volume":"100"},
            {"date":"2026-01-09","open":"11","high":"13","low":"10","close":"12","volume":"200"},
            {"date":"2026-01-12","open":"12","high":"14","low":"11","close":"13","volume":"300"},
        ]
        out=p.build_weekly(rows)
        self.assertEqual(len(out),2)
        self.assertEqual(out[0]["period"],"2026-01-05")
        self.assertEqual(out[0]["start"],"2026-01-05")
        self.assertEqual(out[0]["end"],"2026-01-09")
        self.assertEqual(out[0]["volume"],300)
        self.assertEqual(out[0]["trading_days"],2)

    def test_features_exclude_unverified_kdj(self):
        bars=[]
        for i in range(30):
            bars.append({"period":f"2026-01-{i+1:02d}","close":100+i,"high":101+i,"low":99+i})
        rows=p.build_features(bars)
        self.assertEqual(len(rows),30)
        self.assertEqual(rows[-1]["k"],"")
        self.assertEqual(rows[-1]["d"],"")
        self.assertEqual(rows[-1]["j"],"")
        self.assertNotEqual(rows[-1]["ema20"],"")

    def test_state_generation_keeps_weekly_alignment(self):
        bars=[]
        for i in range(40):
            close=100-i*0.5
            bars.append({"period":f"2026-{(i//28)+1:02d}-{(i%28)+1:02d}","start":f"2026-{(i//28)+1:02d}-{(i%28)+1:02d}","end":f"2026-{(i//28)+1:02d}-{(i%28)+1:02d}","close":close,"low":close-1,"high":close+1})
        features=p.build_features(bars)
        trend,six,events=p.build_states(bars,features)
        self.assertEqual(len(trend),len(bars))
        self.assertEqual(len(six),len(bars))
        self.assertEqual([x["week_date"] for x in trend],[x["week_date"] for x in six])
        self.assertTrue(all(len(x["state_mask"])==6 for x in six))

    def test_alignment_rejects_missing_stage_week(self):
        with self.assertRaises(ValueError):
            p.validate_aligned(([{"period":"2026-01-05"}],"period"),
                               ([{"date":"2026-01-05"},{"date":"2026-01-12"}],"date"))

    def test_snapshot_hash_change_is_rejected(self):
        with self.assertRaises(ValueError):
            p.validate_snapshot_hash("changed-hash", "original-hash")

    def test_unique_event_guard_rejects_duplicate(self):
        row={"date":"2026-01-05","layer":"L1","event":"ENTER"}
        with self.assertRaises(ValueError):
            p.validate_unique_events([row,dict(row)])

    def test_unique_week_guard_rejects_duplicate(self):
        with self.assertRaises(ValueError):
            p.validate_unique_dates([{"week_date":"2026-01-05"},{"week_date":"2026-01-05"}],"week_date")

    def test_compare_detects_value_mismatch(self):
        result=p.compare([{"close":"10"}],[{"close":"11"}],["close"])
        self.assertEqual(result["mismatches"],1)

if __name__ == "__main__":
    unittest.main()
