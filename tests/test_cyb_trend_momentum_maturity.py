import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from cyb_trend_momentum_maturity import trend_momentum_maturity_audit

class TrendMomentumMaturityTests(unittest.TestCase):
    def fixtures(self):
        q=[]; m=[]
        specs=[
            ("2019-09-30",8.0,2.5,30,1.0,-1.0,64.0,-5.0),
            ("2020-11-13",9.6,3.17,25,-0.65,4.95,26.72,-3.24),
            ("2021-01-08",9.06,4.1,17,17.23,8.0,-1.71,-15.21),
            ("2021-05-28",6.43,1.28,10,4.56,8.39,-23.95,-30.55),
            ("2021-11-12",3.83,.51,10,4.69,1.0,-32.67,-34.55),
            ("2024-12-20",7.0,2.9,20,2.0,1.0,41.3,-13.38),
            ("2025-02-21",8.0,3.0,25,3.0,2.0,45.09,-16.11),
        ]
        for day,spread,slope,weeks,cur,prev,ret,mae in specs:
            q.append({"confirmation_date":day,"as_of_features":{
                "ma40_to_ma60_spread_pct":spread,"ma40_4w_slope_pct":slope,
                "ma60_4w_slope_pct":2.0,"weeks_since_26w_low":weeks,
                "current_4w_return_pct":cur,"previous_4w_return_pct":prev,
                "drawdown_from_52w_high_pct":-5.0,"close_to_ma60_pct":20.0,
                "volatility_ratio":.7},
                "forward_outcomes":{"52":{"complete":True,"return_pct":ret,"mae_pct":mae,"mfe_pct":30}}})
            m.append({"confirmation_date":day,"monthly_context_date":day})
        return {"events":q},{"events":m}
    def test_features_are_asof_and_momentum_delta(self):
        q,m=self.fixtures(); r=trend_momentum_maturity_audit(q,m)
        self.assertEqual(r["version"],"1.5.0")
        row=r["key_cases"]["2020-11-13"]
        self.assertEqual(row["weekly_features"]["momentum_change_4w_pct"],-5.6)
        self.assertFalse(row["uses_future_data_for_features"])
        self.assertFalse(r["future_data_used_for_features"])
    def test_mae_is_never_positive(self):
        q,m=self.fixtures()
        q["events"][0]["forward_outcomes"]["52"]["mae_pct"]=1.3
        r=trend_momentum_maturity_audit(q,m)
        self.assertEqual(r["events"][0]["outcome"]["mae_52w_pct"],0.0)
    def test_missing_cases_not_fabricated(self):
        q,m=self.fixtures()
        q["events"]=[x for x in q["events"] if x["confirmation_date"]!="2021-05-28"]
        r=trend_momentum_maturity_audit(q,m)
        self.assertEqual(r["key_cases"]["2021-05-28"]["match_status"],"not_found")
    def test_oos_uses_only_matured_prior_events(self):
        q,m=self.fixtures(); r=trend_momentum_maturity_audit(q,m,min_matured_training_events=2)
        self.assertTrue(r["chronological_oos"]["scored_event_count"]>0)
        for x in r["chronological_oos"]["events"]:
            self.assertGreaterEqual(x["matured_training_events"],2)
    def test_research_only_and_no_probability_claim(self):
        q,m=self.fixtures(); r=trend_momentum_maturity_audit(q,m)
        self.assertTrue(r["research_only"])
        self.assertFalse(r["future_data_used_for_thresholds"])
        self.assertIn("整周期标签只用于事后分组",r["limitations"][2])

if __name__=="__main__": unittest.main()
