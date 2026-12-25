import sys,unittest
from datetime import date,timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from cyb_dual_recovery_paths import dual_recovery_path_audit,_classify


def row(day,anchor,slope,spread,cur,prev,bottom,ret=10):
    return {"confirmation_date":day,"cycle_anchor_retrospective_group_only":anchor,
      "weekly_features":{"ma40_4w_slope_pct":slope,"ma40_to_ma60_spread_pct":spread,
        "current_4w_return_pct":cur,"previous_4w_return_pct":prev},
      "monthly_bottom_path_candidate":bottom,"monthly_active_bottom_paths":["v_shape_recovery"] if bottom else [],
      "outcome":{"complete":True,"return_52w_pct":ret,"mae_52w_pct":-5}}


class DualRecoveryPathTests(unittest.TestCase):
    def test_path_a_mature_trend_with_cooling(self):
        x=row("2024-01-01","x",4,5,1,5,False)
        flags=_classify(x,3,4)
        self.assertTrue(flags["path_a_mature_trend_cooling"])
        self.assertFalse(flags["path_b_bottom_candidate_acceleration"])

    def test_path_b_bottom_candidate_with_acceleration_and_immaturity(self):
        x=row("2024-01-01","x",2,1,5,1,True)
        flags=_classify(x,3,4)
        self.assertFalse(flags["path_a_mature_trend_cooling"])
        self.assertTrue(flags["path_b_bottom_candidate_acceleration"])

    def test_acceleration_without_monthly_bottom_context_is_not_path_b(self):
        x=row("2024-01-01","x",2,1,5,1,False)
        self.assertFalse(_classify(x,3,4)["path_b_bottom_candidate_acceleration"])

    def test_2021_style_mature_acceleration_is_not_path_b(self):
        x=row("2024-01-01","x",5,8,17,0,False)
        self.assertFalse(_classify(x,3,4)["path_b_bottom_candidate_acceleration"])

    def test_paths_are_mutually_exclusive(self):
        for bottom in (False,True):
            for cur,prev in ((5,1),(1,5),(2,2)):
                flags=_classify(row("2024-01-01","x",4,5,cur,prev,bottom),3,4)
                self.assertFalse(flags["path_a_mature_trend_cooling"] and flags["path_b_bottom_candidate_acceleration"])

    def test_chronological_training_only_uses_matured_prior_events(self):
        specs=[("2018-01-01","a",1,1,2,1,False),("2018-02-01","a",2,2,3,1,False),
          ("2018-03-01","a",3,3,4,1,False),("2019-07-01","b",4,4,1,3,True),
          ("2020-08-01","b",2,1,5,1,True),("2024-10-01","c",5,5,4,2,False)]
        events=[row(*s) for s in specs]
        cross={"events":[{"confirmation_date":x["confirmation_date"],"bottom_path_coverage_at_confirmation":x["monthly_bottom_path_candidate"],
          "active_bottom_paths":x["monthly_active_bottom_paths"]} for x in events]}
        maturity={"events":[{k:v for k,v in x.items() if k not in ("monthly_bottom_path_candidate","monthly_active_bottom_paths")} for x in events]}
        out=dual_recovery_path_audit(maturity,cross,min_matured_training_events=2)
        for item in out["chronological_oos"]["events"]:
            cutoff=date.fromisoformat(item["confirmation_date"])
            prior=[x for x in events if x["confirmation_date"]<item["confirmation_date"] and
              date.fromisoformat(x["confirmation_date"])+timedelta(weeks=52)<=cutoff]
            self.assertEqual(item["matured_training_events"],len(prior))

    def test_future_data_not_used_for_features_or_thresholds(self):
        events=[row("2018-01-01","a",1,1,2,1,False),row("2018-02-01","a",2,2,3,1,False),
          row("2018-03-01","a",3,3,4,1,False),row("2020-01-01","b",2,1,5,1,True)]
        cross={"events":[{"confirmation_date":x["confirmation_date"],"bottom_path_coverage_at_confirmation":x["monthly_bottom_path_candidate"]} for x in events]}
        maturity={"events":[{k:v for k,v in x.items() if k!="monthly_bottom_path_candidate"} for x in events]}
        out=dual_recovery_path_audit(maturity,cross,min_matured_training_events=2)
        self.assertFalse(out["uses_future_data_for_features"])
        self.assertFalse(out["uses_future_data_for_thresholds"])
        self.assertTrue(out["uses_future_outcomes_for_scoring_only"])

if __name__=="__main__":unittest.main()
