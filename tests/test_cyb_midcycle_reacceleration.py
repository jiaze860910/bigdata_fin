import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from cyb_midcycle_reacceleration import midcycle_reacceleration_audit


def make_month(day,close,bull,width,contract,ema20_slope,ema50_slope,price50,
               bottom=False):
    return {"date":day,"close":close,"bull_order":bull,"fan_width_pct":width,
      "fan_contraction_streak_months":contract,"ema":{"20":close*0.95},
      "state":"bull_fan_contraction" if contract else "bull_fan_divergence"}


def make_path(day,s20,s50,price50,bottom=False):
    return {"date":day,"monthly_state":"bull_fan_divergence","ema20_slope_3m_pct":s20,
      "ema50_slope_3m_pct":s50,"price_vs_ema50_pct":price50,
      "paths":{"v_shape_recovery":{"status":"inactive"},
        "slow_base_formation":{"status":"inactive"},
        "bull_continuation":{"status":"watch"}}}


class MidcycleReaccelerationTests(unittest.TestCase):
    def fixture(self,bottom_current=False,prior_contraction=2,prior_bull=True):
        dates=["2020-01-31","2020-02-28","2020-03-31","2020-04-30","2020-05-29","2020-06-30","2020-07-31","2020-08-31"]
        fan=[]; paths=[]
        for i,day in enumerate(dates):
            bull=(i<7)
            width=10+i if i<6 else (12 if i==6 else 13)
            contract=0
            if i==6: contract=prior_contraction
            fan.append(make_month(day,100+i,bull,width,contract,2,1,10))
            paths.append(make_path(day,2,1,10))
        fan[-2]["bull_order"]=prior_bull
        fan[-1]["bull_order"]=True
        fan[-1]["fan_expansion_streak_months"]=2\n        if bottom_current: paths[-1]["paths"]["slow_base_formation"]["status"]="candidate"
        return fan,paths

    def test_detects_midcycle_restart_after_contraction(self):
        fan,paths=self.fixture()
        out=midcycle_reacceleration_audit(fan,paths)
        self.assertEqual(out["early_restart"]["signal_months"],1)
        self.assertEqual(out["early_restart"]["candidate_events"][0]["date"],"2020-08-31")

    def test_requires_prior_contraction_streak(self):
        fan,paths=self.fixture(prior_contraction=1)
        out=midcycle_reacceleration_audit(fan,paths)
        self.assertEqual(out["signal_months"],0)

    def test_requires_established_prior_bull_context(self):
        fan,paths=self.fixture(prior_bull=False)
        out=midcycle_reacceleration_audit(fan,paths)
        self.assertEqual(out["signal_months"],0)

    def test_excludes_overlapping_bottom_candidate(self):
        fan,paths=self.fixture(bottom_current=True)
        out=midcycle_reacceleration_audit(fan,paths)
        self.assertEqual(out["signal_months"],0)

    def test_overextension_is_flagged_not_silently_discarded(self):
        fan,paths=self.fixture()
        paths[-1]["price_vs_ema50_pct"]=45
        out=midcycle_reacceleration_audit(fan,paths)
        self.assertEqual(out["signal_months"],1)
        self.assertTrue(out["candidate_events"][0]["overextended_above_ema50_gt30pct"])

    def test_confirmed_reexpansion_requires_two_month_expansion_and_divergence_state(self):\n        fan,paths=self.fixture()\n        out=midcycle_reacceleration_audit(fan,paths)\n        self.assertEqual(out["confirmed_reexpansion"]["signal_months"],1)\n        fan[-1]["fan_expansion_streak_months"]=1\n        out=midcycle_reacceleration_audit(fan,paths)\n        self.assertEqual(out["confirmed_reexpansion"]["signal_months"],0)\n\n    def test_outcomes_only_use_future_months_and_mark_incomplete(self):
        fan,paths=self.fixture()
        out=midcycle_reacceleration_audit(fan,paths)
        ev=out["candidate_events"][0]
        self.assertEqual(ev["forward_outcomes"]["3"]["observed_months"],0)
        self.assertFalse(ev["forward_outcomes"]["3"]["complete"])

if __exit__ if False else False: pass
if __name__=="__main__":unittest.main()
