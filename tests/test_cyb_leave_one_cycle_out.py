import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from cyb_leave_one_cycle_out import leave_one_cycle_out_validation

class LeaveOneCycleOutTests(unittest.TestCase):
    def fixture(self):
        events=[]
        for i,(day,score,ret) in enumerate([
            ("2013-03-22",0,50),("2015-05-01",2,-10),
            ("2019-09-30",0,60),("2020-11-13",3,26),
            ("2021-05-28",3,-24),("2024-12-20",0,41),
            ("2025-09-12",3,12)]):
            events.append({"confirmation_date":day,"overextension_score":score,
                "fan_width_pct":score*5,"ema20_slope_3m_pct":score*2,
                "price_vs_ema50_pct":score*10,"bottom_path_candidate":score==0,
                "weekly_close_to_ma60_pct":score,"weekly_ma40_ma60_spread_pct":score/2,
                "weekly_current_4w_return_pct":score*2,"weekly_volatility_ratio":1+score/10,
                "outcome_complete":True,"return_52w_pct":ret,"mae_52w_pct":-10-score})
        labels={"cycles":[
            {"cycle_type":"major_bull_candidate","start_trough_date":"2012-11-30"},
            {"cycle_type":"major_bull_candidate","start_trough_date":"2019-01-04"},
            {"cycle_type":"major_bull_candidate","start_trough_date":"2024-09-13"}]}
        return {"events":events},labels
    def test_whole_cycle_is_held_out(self):
        cross,labels=self.fixture(); result=leave_one_cycle_out_validation(cross,labels)
        self.assertEqual(result["cycle_count"],3)
        fold=next(x for x in result["leave_one_cycle_out"]["folds"] if x["held_out_cycle"]=="2019-01-04")
        self.assertEqual(fold["held_out_event_count"],3)
        self.assertNotIn("2019-01-04",fold["training_cycle_anchors"])
    def test_special_cases_are_explicitly_matched(self):
        cross,labels=self.fixture(); result=leave_one_cycle_out_validation(cross,labels)
        self.assertEqual(result["special_cases"]["2021-05-28"]["match_status"],"matched")
        self.assertEqual(result["special_cases"]["2021-05-28"]["cycle_anchor"],"2019-01-04")
        self.assertEqual(result["special_cases"]["2020-11-13"]["match_status"],"matched")
    def test_fixed_grid_has_27_combinations_and_no_future_threshold_fit(self):
        cross,labels=self.fixture(); result=leave_one_cycle_out_validation(cross,labels)
        self.assertEqual(result["fixed_threshold_sensitivity"]["grid_count"],27)
        self.assertFalse(result["future_data_used_for_threshold_selection"])
        self.assertTrue(result["research_only"])
    def test_unmatched_case_is_not_claimed(self):
        cross,labels=self.fixture(); cross["events"]=[x for x in cross["events"] if x["confirmation_date"]!="2021-05-28"]
        result=leave_one_cycle_out_validation(cross,labels)
        self.assertEqual(result["special_cases"]["2021-05-28"]["match_status"],"not_found")

if __name__=="__main__": unittest.main()
