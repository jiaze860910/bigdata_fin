import unittest
from datetime import date,timedelta
from tools.cyb_structure_event_pattern_labels_v0_1 import detect_repeated_pivots,detect_failed_rebounds,detect_break_outcome_labels
def weekly(lows,highs=None,closes=None):
 out=[];d=date(2020,1,6)
 for i,l in enumerate(lows):
  h=highs[i] if highs else l+10;c=closes[i] if closes else (l+h)/2
  out.append({"period":(d+timedelta(days=7*i)).isoformat(),"open":str(c),"high":str(h),"low":str(l),"close":str(c)})
 return out
def pivots(rows, lows, highs):
 out=[]
 for i,p in lows:out.append({"event_type":"SWING_LOW_CONFIRMED","candidate_week":rows[i]["period"],"first_available_week":rows[min(i+2,len(rows)-1)]["period"],"level":str(p)})
 for i,p in highs:out.append({"event_type":"SWING_HIGH_CONFIRMED","candidate_week":rows[i]["period"],"first_available_week":rows[min(i+2,len(rows)-1)]["period"],"level":str(p)})
 return out
class PatternLabelTests(unittest.TestCase):
 def test_double_bottom_and_confirmation_are_separate(self):
  lows=[15,14,13,12,11,10,12,14,16,13,10.1,12,14,16,18,20,22,24,25,26]
  highs=[x+4 for x in lows];closes=[x+2 for x in lows];r=weekly(lows,highs,closes)
  ev=pivots(r,[(5,10),(10,10.1)],[(8,20)])
  out=detect_repeated_pivots(r,ev,.03,4,52)
  self.assertTrue(out);self.assertEqual(out[0]["event_type"],"DOUBLE_BOTTOM_FORMED")
  self.assertGreaterEqual(out[0]["first_available_week"],out[0]["candidate_week"])
 def test_break_outcomes_become_retrospective_labels(self):\n  payload={"event_outcomes":[{"outcome":"FAILED_BREAKOUT","candidate_week":"2020-01-06","outcome_week":"2020-01-20","first_available_week":"2020-01-06","level":"10","buffer_pct":"1.00","horizon_weeks":2,"event_type":"BREAKOUT_UP"}]}\n  out=detect_break_outcome_labels(payload)\n  self.assertEqual(out[0]["event_type"],"FAILED_BREAKOUT")\n  self.assertEqual(out[0]["first_available_week"],"2020-01-20")\n def test_reject_duplicate_dates(self):
  r=weekly([10]*20);r[-1]["period"]=r[-2]["period"]
  with self.assertRaises(ValueError):detect_repeated_pivots(r,[],.03,4,52)
 def test_invalid_ohlc_rejected(self):
  r=weekly([10]*20);r[4]["high"]="1"
  with self.assertRaises(ValueError):detect_repeated_pivots(r,[],.03,4,52)
if __name__=="__main__":unittest.main()
