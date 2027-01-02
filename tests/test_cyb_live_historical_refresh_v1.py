import unittest
from tools.cyb_cycle_empirical_statistics_v0_1 import summarize

class LiveHistoricalScopeTests(unittest.TestCase):
    def test_scope_is_descriptive_not_predictive(self):
        rows=[
          {"cycle_id":"A","phase":"BEAR","duration_weeks":"20","phase_extreme_pct":"-25","phase_close_return_pct":"-20"},
          {"cycle_id":"A","phase":"BULL","duration_weeks":"30","phase_extreme_pct":"40","phase_close_return_pct":"35"}]
        result=summarize(rows)
        self.assertEqual(result["status"],"HISTORICAL_DESCRIPTIVE_STATISTICS_ONLY")
        self.assertFalse(result["forecasting_performed"])
        self.assertFalse(result["historical_frequencies_are_future_probabilities"])

if __name__=="__main__":unittest.main()
