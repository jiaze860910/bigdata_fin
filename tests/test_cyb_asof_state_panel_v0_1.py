import unittest
from datetime import date,timedelta
from tools.cyb_asof_state_panel_v0_1 import build_panel

def fixture(n=230):
    weekly=[];features=[];parent=[]
    d=date(2010,1,4)
    for i in range(n):
        dt=(d+timedelta(days=7*i)).isoformat();c=100+i
        weekly.append({"period":dt,"end":dt,"open":str(c),"high":str(c+2),"low":str(c-2),"close":str(c)})
        features.append({"date":dt,"close":str(c),"ema20":str(c-1),"ema40":str(c-2),"ema60":str(c-3),
          "ema120":str(c-4),"ema200":str(c-5),"close_vs_ema20_pct":"1","close_vs_ema40_pct":"2",
          "close_vs_ema120_pct":"4","close_vs_ema200_pct":"5","ema20_slope_4w":"1",
          "ema40_slope_8w":"1","ema60_slope_13w":"1"})
        parent.append({"week_date":dt,"candidate_environment":"BULL_REGIME","candidate_streak_weeks":"3",
          "confirmed_parent_regime":"BULL_REGIME","parent_episode_id":"P001","parent_episode_start":dt,
          "drawdown_104w_pct":"0","close_vs_ema200_pct":"5"})
    return weekly,features,parent

class AsOfPanelTests(unittest.TestCase):
    def test_panel_excludes_retrospective_labels(self):
        w,f,p=fixture()
        d=w[30]["period"]
        causal=[{"event_type":"SWING_LOW_CONFIRMED","candidate_week":w[27]["period"],"first_available_week":d}]
        retro=[{"event_type":"DOUBLE_BOTTOM_FORMED","candidate_week":w[20]["period"],"first_available_week":d}]
        panel,outcomes,quarantine=build_panel(w,f,p,causal,retro)
        row=panel[30]
        self.assertEqual(row["causal_event_types"],"SWING_LOW_CONFIRMED")
        self.assertEqual(row["asof_data_cutoff"],row["week_end"])
        self.assertEqual(row["asof_timestamp_basis"],"WEEK_END_CLOSE")
        self.assertEqual(row["retrospective_label_count_excluded"],1)
        self.assertFalse(row["retrospective_labels_used_as_features"])
        self.assertFalse(row["future_data_used_for_state"])
        self.assertFalse(quarantine[0]["eligible_for_live_state_features"])
        self.assertTrue(all(x["label_is_future_outcome_not_feature"] for x in outcomes))
    def test_rejects_noncausal_label_in_causal_input(self):
        w,f,p=fixture()
        with self.assertRaises(ValueError):
            build_panel(w,f,p,[{"event_type":"DOUBLE_BOTTOM_FORMED","first_available_week":w[30]["period"]}],[])
    def test_rejects_misaligned_axes(self):
        w,f,p=fixture();f.pop()
        with self.assertRaises(ValueError):build_panel(w,f,p,[],[])
    def test_future_outcome_right_censoring(self):
        w,f,p=fixture(60)
        _,outcomes,_=build_panel(w,f,p,[],[])
        self.assertTrue(any(x["right_censored"] for x in outcomes))
        self.assertFalse(any(x["right_censored"] for x in outcomes if x["week_date"]==w[0]["period"] and x["horizon_weeks"]==4))
if __name__=="__main__":unittest.main()
