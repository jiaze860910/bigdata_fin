import json
import tempfile
import unittest
from pathlib import Path

from tools.update_forward_tracking import update_ledger


class ForwardTrackingStaleSnapshotTests(unittest.TestCase):
    def test_older_snapshot_is_ignored_without_mutating_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            strategy_path = Path(tmp) / "strategy.json"
            ledger_path = Path(tmp) / "ledger.json"
            strategy = {
                "data_end": "2026-12-23",
                "cycle_state": "深跌跟踪",
                "current_target_position_pct": 10,
                "strategy": {
                    "total_return_pct": 10,
                    "max_drawdown_pct": 20,
                    "cagr_pct": 2,
                    "average_exposure_pct": 50,
                    "one_way_turnover_pct": 100,
                },
            }
            ledger = {
                "version": "Forward Tracking V1.0",
                "strategy_frozen": True,
                "snapshots": [{"date": "2026-12-24", "cycle_state": "深跌跟踪"}],
                "latest_date": "2026-12-24",
                "snapshot_count": 1,
            }
            strategy_path.write_text(json.dumps(strategy), encoding="utf-8")
            original = json.dumps(ledger, ensure_ascii=False, indent=2) + "\n"
            ledger_path.write_text(original, encoding="utf-8")

            result = update_ledger(strategy_path, ledger_path)

            self.assertEqual(result["_update_status"], "stale_snapshot_ignored")
            self.assertEqual(result["_incoming_snapshot_date"], "2026-12-23")
            self.assertEqual(ledger_path.read_text(encoding="utf-8"), original)
            self.assertEqual(result["latest_date"], "2026-12-24")
            self.assertEqual(result["snapshot_count"], 1)


if __name__ == "__main__":
    unittest.main()
