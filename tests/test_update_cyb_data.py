import unittest
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from tools.update_cyb_data import (
    expected_data_cutoff_date,
    exclude_unconfirmed_local_rows,
    filter_completed_session_bars,
    normalize_provider_volume_to_shares,
    parse_eastmoney_bars,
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

    def test_provider_volume_is_normalized_from_lots_to_shares(self):
        self.assertEqual(normalize_provider_volume_to_shares(180123659), 18012365900)

    def test_eastmoney_index_volume_is_normalized_to_shares(self):
        rows = [f"{(date(2026, 1, 1) + timedelta(days=i)).isoformat()},3255.26,3247.52,3255.26,3206.80,186799094,513943954660.35" for i in range(250)]
        payload = {"data": {"klines": rows}}
        parsed = parse_eastmoney_bars(payload)
        self.assertEqual(parsed[date(2026, 4, 1)]["volume"], 18679909400)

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
