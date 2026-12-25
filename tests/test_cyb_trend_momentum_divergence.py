import sys, unittest
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from cyb_trend_momentum_divergence import trend_momentum_divergence_audit, _deduplicate


def fixture():
    specs = [
        ("2018-01-01","2012",1.0,5.0,2.0,20.0),
        ("2018-02-01","2012",2.0,4.0,3.0,15.0),
        ("2018-03-01","2012",3.0,3.0,4.0,10.0),
        ("2019-07-01","2019",4.0,1.0,5.0,30.0),
        ("2020-08-01","2019",5.0,1.0,6.0,-10.0),
        ("2021-09-01","2019",6.0,8.0,2.0,-20.0),
        ("2024-10-01","2024",7.0,2.0,4.0,25.0),
    ]
    rows=[]
    for d,cycle,slope,cur,prev,ret in specs:
        rows.append({"confirmation_date":d,"cycle_anchor_retrospective_group_only":cycle,
          "weekly_features":{"ma40_4w_slope_pct":slope,"current_4w_return_pct":cur,
                             "previous_4w_return_pct":prev},
          "outcome":{"complete":True,"return_52w_pct":ret,"mae_52w_pct":-8.0}})
    return {"events":rows}


class TrendMomentumDivergenceTests(unittest.TestCase):
    def test_rule_is_slope_improvement_plus_momentum_cooling(self):
        r=trend_momentum_divergence_audit(fixture(),min_matured_training_events=2)
        self.assertEqual(r["version"],"1.5.1")
        self.assertTrue(r["research_only"])
        for x in r["chronological_oos"]["events"]:
            self.assertEqual(x["rule_trigger"],x["ma40_slope_above_prior_median"] and x["short_momentum_cooling"])

    def test_only_matured_prior_events_enter_chronological_threshold(self):
        r=trend_momentum_divergence_audit(fixture(),min_matured_training_events=2)
        rows=r["chronological_oos"]["events"]
        self.assertTrue(rows)
        for x in rows:
            d=date.fromisoformat(x["confirmation_date"])
            self.assertGreaterEqual(x["matured_training_events"],2)
            prior=[y for y in fixture()["events"] if y["confirmation_date"]<x["confirmation_date"]
                   and date.fromisoformat(y["confirmation_date"])+timedelta(weeks=52)<=d]
            self.assertEqual(x["matured_training_events"],len(prior))

    def test_dedup_keeps_earliest_event_without_looking_at_outcome(self):
        rows=[{"confirmation_date":"2020-01-01","outcome":{"return_52w_pct":-99}},
              {"confirmation_date":"2020-02-01","outcome":{"return_52w_pct":99}},
              {"confirmation_date":"2020-06-01","outcome":{"return_52w_pct":5}}]
        got=_deduplicate(rows,13)
        self.assertEqual([x["confirmation_date"] for x in got],["2020-01-01","2020-06-01"])

    def test_cycle_holdout_never_trains_on_same_cycle(self):
        r=trend_momentum_divergence_audit(fixture(),min_matured_training_events=1)
        for x in r["chronological_leave_one_cycle_out"]["events"]:
            self.assertNotIn(x["held_out_cycle"],x["training_cycle_anchors"])

    def test_cycle_holdout_training_is_matured_before_test_date(self):
        r=trend_momentum_divergence_audit(fixture(),min_matured_training_events=1)
        bydate={x["confirmation_date"]:x for x in fixture()["events"]}
        for x in r["chronological_leave_one_cycle_out"]["events"]:
            test=date.fromisoformat(x["confirmation_date"])
            for anchor in x["training_cycle_anchors"]:
                candidates=[y for y in fixture()["events"] if y["cycle_anchor_retrospective_group_only"]==anchor
                            and date.fromisoformat(y["confirmation_date"])+timedelta(weeks=52)<=test]
                self.assertTrue(candidates)

    def test_global_dedup_happens_before_rule_control_split(self):
        rows=[]
        specs=[
            ("2017-01-01","a",1.0,2.0,1.0,10.0),
            ("2017-02-01","a",1.2,2.0,1.0,10.0),
            ("2017-03-01","a",1.4,2.0,1.0,10.0),
            ("2018-04-01","b",5.0,1.0,3.0,20.0),
            ("2018-05-01","b",6.0,4.0,2.0,-20.0),
        ]
        for d,cycle,slope,cur,prev,ret in specs:
            rows.append({"confirmation_date":d,"cycle_anchor_retrospective_group_only":cycle,
              "weekly_features":{"ma40_4w_slope_pct":slope,"current_4w_return_pct":cur,"previous_4w_return_pct":prev},
              "outcome":{"complete":True,"return_52w_pct":ret,"mae_52w_pct":-5.0}})
        r=trend_momentum_divergence_audit({"events":rows},min_matured_training_events=3)
        x=r["dedup_sensitivity"]["13"]
        self.assertEqual(x["retained_events"],1)
        self.assertEqual(x["removed_as_nearby_duplicates"],1)
        self.assertEqual(x["retained_rule_events"]+x["non_rule_cohort"]["events"],x["retained_events"])
        self.assertEqual(x["retained_event_dates"],["2018-04-01"])
    def test_no_future_data_used_for_features_or_thresholds(self):
        r=trend_momentum_divergence_audit(fixture(),min_matured_training_events=1)
        self.assertFalse(r["uses_future_data_for_features"])
        self.assertFalse(r["uses_future_data_for_thresholds"])
        self.assertTrue(r["uses_future_outcomes_for_scoring_only"])


if __name__=="__main__": unittest.main()
