import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from cyb_six_stage import identify_six_stage

def make_rows(values):
    start = date(2010, 1, 4)
    return [(start + timedelta(days=i), float(v)) for i, v in enumerate(values)]

class SixStageTests(unittest.TestCase):
    def test_requires_252_sessions(self):
        with self.assertRaises(ValueError):
            identify_six_stage(make_rows([100] * 251), {"state": "正常观察"})

    def test_deep_drawdown_maps_to_candidate_zone(self):
        values = [100.0] * 251 + [80.0, 70.0, 71.0, 72.0]
        rows = make_rows(values)
        result = identify_six_stage(rows, {"state": "深跌跟踪", "current": {"candidate_trough": {"date": rows[-4][0].isoformat(), "close": 70.0}}})
        self.assertEqual(result["stage_no"], 2)
        self.assertEqual(result["stage_name"], "底部候选区")

    def test_twenty_sessions_stable_trough_can_build_stage_three(self):
        values = [70.0] * 251 + [70.0] + [70.0 + i * 0.5 for i in range(20)] + [80.0] * 20
        rows = make_rows(values)
        result = identify_six_stage(rows, {"state": "深跌跟踪", "current": {"candidate_trough": {"date": rows[251][0].isoformat(), "close": 70.0}}})
        self.assertEqual(result["stage_no"], 3)

    def test_flat_base_without_ma_stabilization_stays_candidate(self):
        values = [70.0] * 251 + [70.0] + [70.0 + i * 0.5 for i in range(20)] + [72.0] * 20
        rows = make_rows(values)
        result = identify_six_stage(rows, {"state": "深跌跟踪", "current": {"candidate_trough": {"date": rows[251][0].isoformat(), "close": 70.0}}})
        self.assertEqual(result["stage_no"], 2)

    def test_existing_rebound_state_is_at_least_stage_three(self):
        rows = make_rows([100.0] * 251 + [80.0, 70.0, 84.0])
        result = identify_six_stage(rows, {"state": "超跌反弹", "current": {}})
        self.assertGreaterEqual(result["stage_no"], 3)

    def test_six_stage_definitions_are_complete(self):
        result = identify_six_stage(make_rows([100.0] * 300), {"state": "正常观察", "current": {}})
        self.assertEqual(len(result["stage_definitions"]), 6)
        self.assertEqual(result["stage_definitions"][0]["name"], "深度下跌")
        self.assertEqual(result["stage_definitions"][-1]["name"], "牛市主升浪")

if __name__ == "__main__":
    unittest.main()
