import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from cyb_targeted_confirmation_contrast import targeted_confirmation_contrast

class TargetedContrastTests(unittest.TestCase):
 def fixtures(self):
  q=[]; m=[]
  for day,spread,slope,weeks,mom,ret,fan,ema,vs50 in [
   ("2020-11-13",9.6,3.17,25,-0.65,26.72,19.269,9.721,39.96),
   ("2021-05-28",6.43,1.28,10,4.56,-23.95,15.796,6.713,46.113),
   ("2021-01-08",9.06,4.1,17,17.23,-1.71,16,7,42),
   ("2021-11-12",3.83,.51,10,4.69,-32.67,10,2,25)]:
   q.append({"confirmation_date":day,"as_of_features":{"ma40_to_ma60_spread_pct":spread,
    "ma40_4w_slope_pct":slope,"weeks_since_26w_low":weeks,"current_4w_return_pct":mom,
    "previous_4w_return_pct":mom+2,"drawdown_from_52w_high_pct":-4,"close_to_ma60_pct":20,
    "ma60_4w_slope_pct":2,"volatility_ratio":.7},
    "forward_outcomes":{"52":{"complete":True,"return_pct":ret,"mae_pct":-10,"mfe_pct":20}},
    "52w_outcome_label_retrospective_only":"descriptive"})
   m.append({"confirmation_date":day,"monthly_state":"bull_fan_contraction",
    "monthly_context_date":day,"fan_width_pct":fan,"ema20_slope_3m_pct":ema,
    "price_vs_ema50_pct":vs50,"ema_positive_slope_count":7,
    "bottom_path_coverage_at_confirmation":False,"bull_continuation_context":True})
  return {"events":q},{"events":m}
 def test_pair_contrasts_are_asof_only(self):
  q,m=self.fixtures(); r=targeted_confirmation_contrast(q,m)
  self.assertEqual(r["version"],"1.4.9")
  self.assertEqual(r["pairwise_feature_contrasts"][2]["feature"],"ma40_to_ma60_spread_pct")
  self.assertEqual(r["primary_cases"]["2020-11-13"]["feature_cutoff"],"2020-11-13")
  self.assertFalse(r["future_data_used_for_features"])
 def test_2021_controls_are_included(self):
  q,m=self.fixtures(); r=targeted_confirmation_contrast(q,m)
  self.assertEqual(len(r["nearby_2021_control_cases"]),2)
  self.assertEqual(r["nearby_2021_control_cases"][0]["date"],"2021-01-08")
 def test_missing_target_is_not_fabricated(self):
  q,m=self.fixtures(); q["events"]=[x for x in q["events"] if x["confirmation_date"]!="2021-05-28"]
  r=targeted_confirmation_contrast(q,m)
  self.assertEqual(r["primary_cases"]["2021-05-28"]["match_status"],"not_found")
 def test_research_only_and_no_threshold_fit(self):
  q,m=self.fixtures(); r=targeted_confirmation_contrast(q,m)
  self.assertTrue(r["research_only"])
  self.assertFalse(r["future_data_used_for_feature_selection"])

if __name__=="__main__": unittest.main()
