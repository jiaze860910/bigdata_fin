import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from cyb_top_bear_transition import top_bear_transition_audit


def month(day,close=100,ema3=110,ema10=105,ema20=100,ema50=90,
          s3=1,s10=1,s20=1,s50=1,bull=True,bear=False):
    return {"date":day,"close":close,"ema":{"3":ema3,"10":ema10,"20":ema20,"50":ema50},
      "ema_slopes_3m_pct":{"3":s3,"10":s10,"20":s20},
      "ema50_slope_3m_pct":s50,"price_vs_ema50_pct":(close/ema50-1)*100,
      "ema_negative_slope_count":0,"fan_width_pct":12,
      "state":"bull_fan_contraction","bull_order":bull,"bear_order":bear}


class TopBearTransitionTests(unittest.TestCase):
    def fixture(self):
        dates=["2019-04-30","2019-05-31","2019-06-28","2019-07-31",
          "2019-08-30","2019-09-30","2019-10-31","2019-11-29","2019-12-31",
          "2020-01-31","2020-02-28","2020-03-31","2020-04-30","2020-05-29",
          "2020-06-30","2020-07-31","2020-08-31","2020-09-30","2020-10-30",
          "2020-11-30","2020-12-31","2021-01-29","2021-02-26","2021-03-31"]
        rows=[month(x) for x in dates]
        rows[dates.index("2020-07-31")]=month("2020-07-31",close=95,ema3=100,ema10=102,ema20=100,
          s3=-1,s10=1,s20=1,s50=1)
        rows[dates.index("2020-08-31")]=month("2020-08-31",close=90,ema3=98,ema10=100,ema20=99,ema50=80,
          s3=-2,s10=-1,s20=-1,s50=1)
        rows[dates.index("2020-09-30")]=month("2020-09-30",close=95,ema3=100,ema10=97,ema20=96,
          s3=-3,s10=-2,s20=-1,s50=0,bull=False)
        rows[dates.index("2020-10-30")]=month("2020-10-30",close=80,ema3=92,ema10=95,ema20=94,ema50=82,
          s3=-4,s10=-3,s20=-2,s50=-1,bull=False,bear=True)
        labels={"cycles":[
          {"cycle_type":"major_bull_candidate","start_trough_date":"2019-01-04","peak_date":"2020-06-15"},
          {"cycle_type":"unresolved","start_trough_date":"2019-01-04","peak_date":"2019-04-04"},
          {"cycle_type":"unresolved","start_trough_date":"2019-06-06","peak_date":"2021-02-10"}]}
        return rows,labels

    def test_major_peak_is_aligned_to_first_completed_month(self):
        rows,labels=self.fixture()
        out=top_bear_transition_audit(rows,labels)
        ev=next(x for x in out["events"] if x["peak_date"]=="2020-06-15")
        self.assertEqual(ev["anchor_month"],"2020-06-30")
        self.assertTrue(ev["anchor_month_is_after_peak"])

    def test_deterioration_triggers_are_sequential_and_causal(self):
        rows,labels=self.fixture()
        out=top_bear_transition_audit(rows,labels)
        ev=next(x for x in out["events"] if x["peak_date"]=="2020-06-15")
        t=ev["first_post_peak_deterioration"]
        self.assertEqual(t["fast_close_below_ema3_and_slope_nonpositive"],"2020-07-31")
        self.assertEqual(t["medium_close_below_ema10_and_slope_nonpositive"],"2020-08-31")
        self.assertEqual(t["slow_close_below_ema20_and_slope_nonpositive"],"2020-08-31")
        self.assertEqual(t["price_below_ema50"],"2020-10-30")
        self.assertEqual(t["ema50_slope_nonpositive"],"2020-09-30")

    def test_short_internal_peaks_are_controls_not_major_peaks(self):
        rows,labels=self.fixture()
        out=top_bear_transition_audit(rows,labels)
        self.assertEqual(out["group_counts"]["major_bull_peak_candidate"]["events"],1)
        self.assertEqual(out["group_counts"]["control_internal_or_short_peak"]["events"],2)

    def test_incomplete_forward_horizon_is_not_filled(self):
        rows,labels=self.fixture()
        out=top_bear_transition_audit(rows,labels)
        ev=next(x for x in out["events"] if x["peak_date"]=="2020-06-15")
        self.assertFalse(ev["forward_outcomes"]["12"]["complete"])
        self.assertIsNone(ev["forward_outcomes"]["12"]["return_pct"])
        self.assertLessEqual(ev["forward_outcomes"]["3"]["monthly_close_mae_pct"],0)

if __name__=="__main__":
    unittest.main()
