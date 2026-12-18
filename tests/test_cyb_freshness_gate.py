"""Regression tests for the freshness gate and strategy-output protection contract."""

import hashlib
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from tools.cyb_freshness_gate import evaluate_freshness


class FreshnessGateProtectionTests(unittest.TestCase):
    def test_stale_market_data_blocks_strategy_refresh(self):
        decision = evaluate_freshness(
            {"freshness_status": "stale", "status": "stale_no_new_rows"},
            datetime(2026, 12, 18, 19, 0),
        )
        self.assertFalse(decision["fresh"])
        self.assertEqual(decision["strategy_refresh"], "skipped_preserve_last_valid")

    def test_unverified_calendar_blocks_strategy_refresh(self):
        decision = evaluate_freshness(
            {"freshness_status": None, "status": "calendar_unavailable"},
            datetime(2026, 12, 18, 19, 0),
        )
        self.assertFalse(decision["fresh"])
        self.assertEqual(decision["freshness_gate"], "blocked")

    def test_blocked_refresh_leaves_existing_strategy_file_unchanged(self):
        decision = evaluate_freshness(
            {"freshness_status": "stale", "status": "stale_no_new_rows"},
            datetime(2026, 12, 18, 19, 0),
        )
        with tempfile.TemporaryDirectory() as directory:
            strategy_file = Path(directory) / "strategy.json"
            original = b'{"current_target_position_pct":20,"cycle_state":"deep_drawdown"}\n'
            strategy_file.write_bytes(original)
            before = hashlib.sha256(strategy_file.read_bytes()).hexdigest()

            # Mirrors the workflow's freshness-output guard.
            if decision["fresh"]:
                strategy_file.write_text('{"current_target_position_pct":0}', encoding="utf-8")

            after = hashlib.sha256(strategy_file.read_bytes()).hexdigest()
            self.assertEqual(before, after)
            self.assertEqual(strategy_file.read_bytes(), original)

    def test_workflow_guards_both_replay_and_publish_steps(self):
        workflow = Path(".github/workflows/cyb-cycle-check.yml").read_text(encoding="utf-8")
        guard = "if: steps.freshness.outputs.fresh == 'true'"
        replay = workflow.split("      - name: Real historical replay", 1)[1].split(
            "      - name: Publish dashboard data", 1
        )[0]
        publish = workflow.split("      - name: Publish dashboard data", 1)[1].split(
            "      - name: Configure GitHub Pages", 1
        )[0]
        self.assertIn(guard, replay)
        self.assertIn(guard, publish)


if __name__ == "__main__":
    unittest.main()
