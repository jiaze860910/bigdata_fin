import sys, unittest
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import cyb_trading_calendar as cal

# Official calendar regression suite for the ChiNext index pipeline.
# The separate historical audit consumes the same pinned exchange calendar.
class SZSECalendarTests(unittest.TestCase):
    def test_2026_holiday_closures(self):
        self.assertFalse(cal.is_session("2026-01-01"))
        self.assertFalse(cal.is_session("2026-02-16"))
        self.assertFalse(cal.is_session("2026-10-01"))
        self.assertTrue(cal.is_session("2026-10-08"))

    def test_2027_official_holiday_closures(self):
        self.assertFalse(cal.is_session("2027-01-01"))
        self.assertFalse(cal.is_session("2027-02-05"))
        self.assertFalse(cal.is_session("2027-02-12"))
        self.assertTrue(cal.is_session("2027-02-15"))
        self.assertFalse(cal.is_session("2027-06-09"))
        self.assertTrue(cal.is_session("2027-06-10"))

    def test_weekends_never_sessions(self):
        self.assertFalse(cal.is_session("2027-01-02"))
        self.assertFalse(cal.is_session("2027-01-03"))

    def test_2027_new_year_sessions(self):
        self.assertEqual(cal.sessions_between("2026-12-31","2027-01-05"),
                         ["2027-01-04","2027-01-05"])

    def test_calendar_missing_sessions(self):
        result=cal.audit_missing_sessions(["2027-01-04","2027-01-06"],
                                          "2026-12-31","2027-01-06")
        self.assertEqual(result["missing_sessions"],["2027-01-05"])

    def test_unsupported_year_fails_closed(self):
        with self.assertRaises(NotImplementedError):cal.is_session("2028-01-03")

    def test_invalid_range_rejected(self):
        with self.assertRaises(ValueError):cal.sessions_between("2027-01-10","2027-01-01")

if __name__=="__main__":unittest.main()
