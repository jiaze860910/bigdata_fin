import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from cyb_direction_state_shadow import compute_shadow_result


class DirectionStateShadowTests(unittest.TestCase):
    def fixture(self):
        weekly = [(date(2024, 1, 5) + timedelta(days=7*i), 100+i) for i in range(8)]
        bull = {"2024-01-05": True, "2024-02-02": True}
        bear = {"2024-01-26": True, "2024-02-16": True}
        return weekly, bull, bear

    def test_first_run_initializes_from_full_replay(self):
        weekly, bull, bear = self.fixture()
        result = compute_shadow_result(weekly, bull, bear)
        self.assertEqual(result["status"], "initialized_full_replay")
        self.assertTrue(result["matches_full_replay"])
        self.assertEqual(result["snapshot"]["direction"], result["full_replay"]["direction"])

    def test_append_uses_incremental_snapshot_and_matches_full_replay(self):
        weekly, bull, bear = self.fixture()
        first = compute_shadow_result(weekly[:5], bull, bear)
        resumed = compute_shadow_result(weekly, bull, bear, first["snapshot"])
        self.assertEqual(resumed["status"], "incremental")
        self.assertEqual(resumed["appended_rows_processed"], 3)
        self.assertTrue(resumed["matches_full_replay"])
        self.assertEqual(resumed["snapshot"]["transitions"], resumed["full_replay"]["transitions"])

    def test_historical_revision_forces_full_rebuild(self):
        weekly, bull, bear = self.fixture()
        first = compute_shadow_result(weekly[:5], bull, bear)
        revised = list(weekly)
        revised[1] = (revised[1][0], revised[1][1] + 0.5)
        result = compute_shadow_result(revised, bull, bear, first["snapshot"])
        self.assertEqual(result["status"], "full_rebuild")
        self.assertEqual(result["reason"], "historical_data_or_signal_revision")
        self.assertTrue(result["matches_full_replay"])

    def test_source_change_forces_full_rebuild(self):
        weekly, bull, bear = self.fixture()
        first = compute_shadow_result(weekly, bull, bear, source_id="source-a")
        result = compute_shadow_result(weekly, bull, bear, first["snapshot"], source_id="source-b")
        self.assertEqual(result["status"], "full_rebuild")
        self.assertEqual(result["reason"], "source_changed")


if __name__ == "__main__":
    unittest.main()
