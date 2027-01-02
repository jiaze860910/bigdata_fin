import unittest
from tools.cyb_cycle_empirical_statistics_v0_1 import summarize

class CycleEmpiricalStatisticsTests(unittest.TestCase):
    def test_small_sample_frequency_is_descriptive(self):
        rows=[]
        for cid,phase,duration,extreme,ret in [
            ("A","BEAR",20,-25,-20),("B","BEAR",40,-35,-30),("C","BEAR",60,-45,-40),
            ("A","BULL",30,40,35),("B","BULL",50,60,55),("C","BULL",70,80,75)]:
            rows.append({"cycle_id":cid,"phase":phase,"duration_weeks":str(duration),
              "phase_extreme_pct":str(extreme),"phase_close_return_pct":str(ret)})
        s=summarize(rows)
        self.assertEqual(s["phase_sample_counts"],{"BEAR":3,"BULL":3})
        self.assertEqual(s["empirical_duration_frequencies"]["BEAR"]["26"]["count"],2)
        self.assertEqual(s["empirical_duration_frequencies"]["BEAR"]["26"]["frequency_pct"],66.7)
        self.assertFalse(s["probabilities_calibrated"])
        self.assertFalse(s["universal_indicator_model_fitted"])

    def test_conditional_survival_uses_only_phases_reaching_elapsed(self):
        rows=[{"cycle_id":"A","phase":"BEAR","duration_weeks":"20","phase_extreme_pct":"-20","phase_close_return_pct":"-15"},
              {"cycle_id":"B","phase":"BEAR","duration_weeks":"40","phase_extreme_pct":"-30","phase_close_return_pct":"-25"},
              {"cycle_id":"C","phase":"BEAR","duration_weeks":"60","phase_extreme_pct":"-40","phase_close_return_pct":"-35"}]
        s=summarize(rows,"BEAR",30)
        v=s["conditional_duration_frequencies"]["BEAR"]
        self.assertEqual(v["historical_phases_reaching_elapsed"],2)
        self.assertEqual(v["additional_weeks"]["13"]["count"],1)
        self.assertEqual(v["additional_weeks"]["13"]["n"],2)

if __name__=="__main__":unittest.main()
