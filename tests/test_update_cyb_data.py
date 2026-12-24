import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

from tools.update_cyb_data import (
    expected_data_cutoff_date,
    exclude_unconfirmed_local_rows,
    filter_completed_session_bars,
)


class CybDataUpdateTests(unittest.TestCase):
    def test_cutoff_excludes_current_session_before_18_china_time(self):
        before_close = datetime(2026, 12, 24, 17, 59, tzinfo=ZoneInfo("Asia/Shanghai"))
        after_close = datetime(2026, 12, 24, 18, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
        self.assertEqual(expected_data_cutoff_date(before_close), date(2026, 12, 23))
        self.assertEqual(expected_data_cutoff_date(after_close), date(2026, 12, 24))

    def test_remote_in_progress_daily_bar_is_excluded(self):
        bars = {
            date(2026, 12, 23): {"date": "2026-12-23", "close": 2231.72},
            date(2026, 12, 24): {"date": "2026-12-24", "close": 2234.17},
        }
        completed = filter_completed_session_bars(bars, date(2026, 12, 23))
        self.assertEqual(list(completed), [date(2026, 12, 23)])

    def test_provisional_local_row_is_removed_until_close_cutoff(self):
        existing = {
            date(2026, 12, 23): {"date": "2026-12-23"},
            date(2026, 12, 24): {"date": "2026-12-24"},
        }
        kept, removed = exclude_unconfirmed_local_rows(existing, date(2026, 12, 23))
        self.assertEqual(list(kept), [date(2026, 12, 23)])
        self.assertEqual(removed, [date(2026, 12, 24)])


if __name__ == "__main__":
    unittest.main()
