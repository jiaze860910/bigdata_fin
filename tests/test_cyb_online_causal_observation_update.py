import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import cyb_online_causal_observation_update as updater
class WeeklyUpdaterContractTests(unittest.TestCase):
 def test_no_future_outcome_fields(self):
  self.assertFalse({"future_return","future_low","breach_date","parent_cycle_outcome"}.intersection(updater.PANEL_FIELDS))
 def test_idempotency_guard_present(self):
  self.assertIn("IDEMPOTENT_NOOP",Path(updater.__file__).read_text(encoding="utf-8"))
 def test_old_week_guard_present(self):
  self.assertIn("source week is older than the panel",Path(updater.__file__).read_text(encoding="utf-8"))
 def test_missing_data_guard_present(self):
  self.assertIn("DATA_PENDING",Path(updater.__file__).read_text(encoding="utf-8"))
 def test_no_schedule_side_effects(self):
  self.assertNotIn("schedule",Path(updater.__file__).read_text(encoding="utf-8").lower())
if __name__=="__main__":unittest.main()
