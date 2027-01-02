import unittest
from datetime import date, timedelta
from tools.cyb_structure_event_primitives_v0_1 import build_events

def bars(highs,lows,closes):
    return [{"period":(date(2020,1,6)+timedelta(days=7*i)).isoformat(),"open":c,"high":h,"low":l,"close":c}
            for i,(h,l,c) in enumerate(zip(highs,lows,closes))]

class StructuralPrimitiveTests(unittest.TestCase):
    def test_swing_low_known_only_after_two_higher_weeks(self):
        lows=[100,99,98,97,96,95,94,93,92,91,90,89,80,82,83,84,85]
        highs=[x+5 for x in lows]; closes=[x+2 for x in lows]
        ev=build_events(bars(highs,lows,closes))
        low=[x for x in ev if x["event_type"]=="SWING_LOW_CONFIRMED"]
        self.assertTrue(low)
        self.assertEqual(low[0]["candidate_week"],"2020-03-30")
        self.assertEqual(low[0]["first_available_week"],"2020-04-13")
        self.assertEqual(low[0]["confirmation_delay_weeks"],2)

    def test_no_future_leakage_in_confirmation_timestamp(self):
        lows=[100,99,98,97,96,95,94,93,92,91,90,89,80,82,83,84,85]
        highs=[x+5 for x in lows]; closes=[x+2 for x in lows]
        ev=build_events(bars(highs,lows,closes))
        for row in ev:
            self.assertGreaterEqual(row["first_available_week"],row["candidate_week"])

    def test_rejects_duplicate_dates(self):
        rows=bars([10]*16,[5]*16,[7]*16)
        rows[-1]["period"]=rows[-2]["period"]
        with self.assertRaises(ValueError): build_events(rows)

    def test_rejects_invalid_ohlc(self):
        rows=bars([10]*16,[5]*16,[7]*16)
        rows[4]["high"]=4
        with self.assertRaises(ValueError): build_events(rows)

if __name__=="__main__": unittest.main()
