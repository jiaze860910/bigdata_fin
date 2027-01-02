import unittest
from datetime import date,timedelta
from tools.cyb_structure_event_outcome_audit_v0_1 import audit_break_outcomes,summarize
def weekly(closes,lows=None,highs=None):
 out=[];start=date(2020,1,6)
 for i,c in enumerate(closes):
  lo=lows[i] if lows else c-1;hi=highs[i] if highs else c+1
  out.append({"period":(start+timedelta(days=7*i)).isoformat(),"open":str(c),"high":str(hi),"low":str(lo),"close":str(c)})
 return out
class OutcomeAuditTests(unittest.TestCase):
 def event(self,rows,typ="BREAKOUT_UP"):
  return [{"event_type":typ,"candidate_week":rows[1]["period"],"first_available_week":rows[1]["period"],"level":"10","reference_week":rows[0]["period"]}]
 def test_failed_up_breakout(self):
  r=weekly([10,11,10.8,9.8,9.7]);self.assertEqual(audit_break_outcomes(r,self.event(r), (4,), (0.0,))[0]["outcome"],"FAILED_BREAKOUT")
 def test_retest_held(self):
  r=weekly([10,11,10.2,10.5,11.2],lows=[9,10.5,9.95,10.1,10.8]);self.assertEqual(audit_break_outcomes(r,self.event(r),(3,),(0.0,))[0]["outcome"],"RETEST_HELD")
 def test_right_censored(self):
  r=weekly([10,11,11.2]);self.assertEqual(audit_break_outcomes(r,self.event(r),(4,),(0.0,))[0]["outcome"],"RIGHT_CENSORED")
 def test_failed_down_break(self):
  r=weekly([10,9,9.2,10.1,10.2]);self.assertEqual(audit_break_outcomes(r,self.event(r,"BREAKDOWN_DOWN"),(4,),(0.0,))[0]["outcome"],"FAILED_BREAKDOWN")
 def test_invalid_ohlc_rejected(self):
  r=weekly([10,11,12]);r[1]["high"]="1"
  with self.assertRaises(ValueError):audit_break_outcomes(r,[])
 def test_summary_marks_uncalibrated(self):
  r=weekly([10,11,9,8]);s=summarize(audit_break_outcomes(r,self.event(r),(2,),(0.0,)))
  self.assertFalse(s[0]["calibrated_probability"])
if __name__=="__main__":unittest.main()
