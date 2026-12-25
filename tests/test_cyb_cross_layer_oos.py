import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from cyb_cross_layer_oos import chronological_cross_layer_validation

class CrossLayerOOSTests(unittest.TestCase):
    def build(self,n=12):
        start=date(2010,1,1); events=[]; quality=[]
        for i in range(n):
            day=(start+timedelta(weeks=60*i)).isoformat()
            events.append({"confirmation_date":day,"monthly_context_date":day,
                "bottom_path_coverage_at_confirmation":i%2==0,
                "active_bottom_paths":["v_shape_recovery"] if i%2==0 else [],
                "fan_width_pct":float(i),"ema20_slope_3m_pct":float(i),
                "price_vs_ema50_pct":float(i*10),
                "forward_outcomes":{"52":{"complete":True,"return_pct":10-i,
                    "mae_pct":-float(i),"mfe_pct":20.0}}})
            quality.append({"confirmation_date":day,"as_of_features":{"close_to_ma60_pct":i*2,
                "ma40_to_ma60_spread_pct":i,"current_4w_return_pct":i/2,
                "volatility_ratio":1.0}})
        return {"events":events},{"events":quality}
    def test_expanding_oos_uses_only_matured_prior_events(self):
        cross,quality=self.build()
        result=chronological_cross_layer_validation(cross,quality,min_matured_training_events=4)
        self.assertEqual(result["chronological_oos"]["scored_event_count"],8)
        first=result["chronological_oos"]["events"][0]
        self.assertEqual(first["prior_matured_training_events"],4)
        self.assertEqual(first["prior_matured_median_overextension_score"],1.5)
        self.assertFalse(first["oos_overextension_high"])
    def test_future_outcome_change_does_not_change_current_features_or_threshold(self):
        cross,quality=self.build()
        a=chronological_cross_layer_validation(cross,quality,min_matured_training_events=4)
        changed={"events":[dict(x) for x in cross["events"]]}
        changed["events"][8]["forward_outcomes"]={"52":{"complete":True,"return_pct":-999,"mae_pct":-99}}
        b=chronological_cross_layer_validation(changed,quality,min_matured_training_events=4)
        self.assertEqual(a["chronological_oos"]["events"][4]["prior_matured_median_overextension_score"],
                         b["chronological_oos"]["events"][4]["prior_matured_median_overextension_score"])
    def test_pending_events_never_enter_outcome_cohorts(self):
        cross,quality=self.build()
        cross["events"][-1]["forward_outcomes"]["52"]={"complete":False,"return_pct":None,"mae_pct":-40}
        result=chronological_cross_layer_validation(cross,quality,min_matured_training_events=4)
        self.assertEqual(result["complete_52w_event_count"],11)
        self.assertEqual(result["pending_52w_event_count"],1)
    def test_candidate_cohorts_and_threshold_probes_are_reported(self):
        cross,quality=self.build()
        result=chronological_cross_layer_validation(cross,quality)
        self.assertEqual(result["candidate_vs_no_candidate"]["candidate"]["events"],6)
        self.assertEqual(set(result["overextension_threshold_cohorts"]),{"0","1","2","3"})
        self.assertTrue(result["research_only"])
        self.assertFalse(result["future_data_used_for_thresholds"])

if __name__=="__main__": unittest.main()
