import unittest
from tools.cyb_structure_event_cycle_holdout_v0_1 import pivots,fit_score,ANCHORS,run

def sample():
    rows=[]
    # A small valid, ascending weekly OHLC sequence with one clear high/low pivot.
    lows=[100,99,98,97,96,95,94,93,92,91,90,89,80,82,83,84,85,86,87,88,89,90,91,92,93,94]
    for i,l in enumerate(lows):
        rows.append({"period":f"2020-{(i//4)+1:02d}-{(i%4+1)*7:02d}",
                     "open":str(l+2),"high":str(l+5),"low":str(l),"close":str(l+2)})
    return rows

class CycleHoldoutTests(unittest.TestCase):
    def test_pivot_known_after_confirmation(self):
        e=pivots(sample(),8,2)
        lows=[x for x in e if x["side"]=="L"]
        self.assertTrue(lows)
        self.assertGreaterEqual(lows[0]["known"],lows[0]["candidate"])
        self.assertEqual(lows[0]["delay"],2)
    def test_fit_score_does_not_call_unmatched_false(self):
        _,m=fit_score([],ANCHORS)
        self.assertEqual(m["matched"],0)
        self.assertNotIn("unmatched_pivots_not_labelled_false",m)
        self.assertIsNone(m["median_confirmation_delay_weeks"])
    def test_three_adjacent_holdout_cycles_with_shared_boundary_peaks(self):
        # Replicate realistic length while preserving OHLC structure.
        rows=[]
        import math,datetime
        start=datetime.date(2010,5,31)
        for i in range(850):
            base=1200+250*math.sin(i/31)+100*math.sin(i/7)
            close=base+20*math.sin(i/3)
            rows.append({"period":(start+datetime.timedelta(days=7*i)).isoformat(),
              "open":str(close),"high":str(close+25),"low":str(close-25),"close":str(close)})
        result=run(rows)
        self.assertEqual(len(result),3)
        self.assertTrue(all("tied_best_parameter_sets" in x for x in result))
        self.assertTrue(all("heldout_coverage_min" in x and "heldout_coverage_max" in x for x in result))\n        self.assertEqual([x["cycle_id"] for x in result],["R0","R1","R2"])

if __name__=="__main__":unittest.main()
