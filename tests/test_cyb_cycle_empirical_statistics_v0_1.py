import unittest
from tools.cyb_cycle_empirical_statistics_v0_1 import summarize

class CycleHistoricalStatisticsTests(unittest.TestCase):
    def test_historical_frequency_is_descriptive_only(self):
        rows=[]
        for cid,phase,duration,extreme,ret in [
            ("A","BEAR",20,-25,-20),("B","BEAR",40,-35,-30),("C","BEAR",60,-45,-40),
            ("A","BULL",30,40,35),("B","BULL",50,60,55),("C","BULL",70,80,75)]:
            rows.append({"cycle_id":cid,"phase":phase,"duration_weeks":str(duration),
              "phase_extreme_pct":str(extreme),"phase_close_return_pct":str(ret)})
        s=summarize(rows)
        self.assertEqual(s["phase_sample_counts"],{"BEAR":3,"BULL":3})
        self.assertEqual(s["historical_duration_frequencies"]["BEAR"]["26"]["count"],2)
        self.assertEqual(s["historical_duration_frequencies"]["BEAR"]["26"]["frequency_pct"],66.7)
        self.assertFalse(s["historical_frequencies_are_future_probabilities"])
        self.assertFalse(s["forecasting_performed"])
        self.assertFalse(s["universal_indicator_model_fitted"])

if __name__=="__main__":unittest.main()
