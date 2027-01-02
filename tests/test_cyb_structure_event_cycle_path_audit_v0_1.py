import unittest
from tools.cyb_structure_event_cycle_path_audit_v0_1 import run,dedupe_events,path_metrics,load_weekly
from datetime import date,timedelta

def fixture():
 rows=[];d=date(2010,12,20)
 for i in range(240):
  c=100+i*.2
  rows.append({"period":(d+timedelta(days=7*i)).isoformat(),"open":str(c),"high":str(c+2),"low":str(c-2),"close":str(c),"volume":"1","trading_days":"5"})
 return rows

class CyclePathAuditTests(unittest.TestCase):
 def test_dedupe_parameter_grid(self):
  e={"event_type":"DOUBLE_BOTTOM_FORMED","formation_start_week":"2011-01-03","candidate_week":"2011-02-07","pivot_weeks":"a;b","first_available_week":"2011-02-21"}
  self.assertEqual(len(dedupe_events([e,e])),1)
 def test_event_known_date_used(self):
  rows=fixture()
  # Directly test the phase mapper with the complete R0 anchors supplied in the fixture.
  labels=[{"event_type":"DOUBLE_BOTTOM_FORMED","formation_start_week":"2011-01-03",
   "candidate_week":"2011-02-07","pivot_weeks":"a;b","first_available_week":"2011-02-21",
   "confirmation_week":"","retrospective_only":1}]
  ev,ctrl,ph=run(rows,labels)
  self.assertTrue(any(x["first_available_week"]=="2011-02-21" for x in ev))
  self.assertTrue(all(x["weeks_to_phase_end"]>=0 for x in ev))
 def test_shared_cycles_are_explicit(self):
  rows=fixture();ev,ctrl,ph=run(rows,[])
  self.assertTrue(all(x["cycle_boundaries_shared"] for x in ph))
 def test_invalid_ohlc_rejected(self):
  rows=fixture();rows[3]["high"]="1"
  with self.assertRaises(ValueError):load_weekly(rows)
if __name__=="__main__":unittest.main()
