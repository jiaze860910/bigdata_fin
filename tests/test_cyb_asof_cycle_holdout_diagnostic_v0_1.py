import unittest
from datetime import date,timedelta
from tools.cyb_asof_cycle_holdout_diagnostic_v0_1 import evaluate

def make_panel(n=850):
    rows=[];d=date(2010,5,31)
    for i in range(n):
        day=(d+timedelta(days=7*i)).isoformat()
        rows.append({"week_date":day,"week_end":day,"asof_timestamp_basis":"WEEK_END_CLOSE",
          "future_data_used_for_state":"False","retrospective_labels_used_as_features":"False",
          "parent_candidate_environment":"BULL_REGIME","confirmed_parent_regime":"BULL_REGIME",
          "causal_event_details":"[]"})
    # Add top-transition candidates close to each top anchor.
    for anchor in ("2010-12-20","2015-06-01","2021-08-02"):
        target=date.fromisoformat(anchor)-timedelta(days=28)
        row=min(rows,key=lambda x:abs((date.fromisoformat(x["week_date"])-target).days))
        row["parent_candidate_environment"]="TOP_TRANSITION"
    # Add causal low pivots around the three historical bottom anchors.
    for anchor in ("2012-12-03","2018-10-15","2024-01-29"):
        pivot=date.fromisoformat(anchor)-timedelta(days=7)
        row=min(rows,key=lambda x:abs((date.fromisoformat(x["week_date"])-pivot).days))
        row["causal_event_details"]='[{"event_type":"SWING_LOW_CONFIRMED","candidate_week":"'+pivot.isoformat()+'"}]'
    return rows

class CycleHoldoutDiagnosticTests(unittest.TestCase):
    def test_detects_six_turning_points(self):
        rows,result=evaluate(make_panel())
        self.assertEqual(result["turning_point_count"],6)
        self.assertEqual(result["detected"],6)
        self.assertTrue(all(x["signal_is_retrospective_anchor_input"] is False for x in rows))
        self.assertFalse(result["probabilities_calibrated"])
    def test_rejects_leakage_flag(self):
        rows=make_panel();rows[0]["future_data_used_for_state"]="True"
        with self.assertRaises(ValueError):evaluate(rows)
    def test_rejects_bad_asof_basis(self):
        rows=make_panel();rows[0]["asof_timestamp_basis"]="UNKNOWN"
        with self.assertRaises(ValueError):evaluate(rows)
    def test_rejects_unsorted_or_duplicate_dates(self):
        rows=make_panel();rows[2]["week_date"]=rows[1]["week_date"]
        with self.assertRaises(ValueError):evaluate(rows)
if __name__=="__main__":unittest.main()
