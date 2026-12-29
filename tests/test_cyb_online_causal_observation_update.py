import contextlib
import csv
import io
import json
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import cyb_online_causal_observation_update as updater


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class WeeklyUpdaterRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.paths = {name: root / (name + ".csv") for name in
                      ("tech", "trend", "six", "events", "panel", "transitions", "current")}
        self.previous_week = "2026-12-21"
        self.new_week = "2026-12-28"
        previous = {k: "" for k in updater.PANEL_FIELDS}
        previous.update({
            "week_date": self.previous_week, "week_end": "2026-12-25",
            "weekly_close": "100", "week_low": "94",
            "reference_candidate_week": "2026-12-07",
            "reference_available_week": "2026-12-14", "reference_low": "95",
            "reference_type": "LOW_CONFIRMED", "reference_age_weeks": "1",
            "reference_status": "ACTIVE", "low_buffer_pct": str((94/95-1)*100),
            "close_buffer_pct": str((100/95-1)*100), "within_2pct_band": "0",
            "rsi14": "30", "rsi_change_1w": "-1", "macd_hist": "-5",
            "macd_hist_change_1w": "1", "momentum_state": "MIXED",
            "ema20_pressure_active": "1", "ema40_environment_active": "1",
            "ema60_trend_active": "0", "trend_pressure_layer_count": "2",
            "ema40_repair_sustained3": "0", "ema60_repair_sustained3": "0",
            "parent_reversal_candidate": "0",
            "rule_status": "DESCRIPTIVE_CAUSAL_OBSERVATION_NOT_A_TRADING_SIGNAL",
            "data_known_at": "UNKNOWN_NOT_RECORDED", "data_asof": self.previous_week,
        })
        write_csv(self.paths["panel"], updater.PANEL_FIELDS, [previous])
        write_csv(self.paths["transitions"], updater.TRANS_FIELDS, [])
        write_csv(self.paths["tech"], ["date", "close", "rsi14", "macd_hist"], [
            {"date": self.previous_week, "close": "100", "rsi14": "30", "macd_hist": "-5"},
            {"date": self.new_week, "close": "96", "rsi14": "29", "macd_hist": "-6"},
        ])
        write_csv(self.paths["trend"], ["week_date", "ema20_pressure_active",
                  "ema40_environment_active", "ema60_trend_active"], [
            {"week_date": self.previous_week, "ema20_pressure_active": "1",
             "ema40_environment_active": "1", "ema60_trend_active": "0"},
            {"week_date": self.new_week, "ema20_pressure_active": "1",
             "ema40_environment_active": "1", "ema60_trend_active": "1"},
        ])
        write_csv(self.paths["six"], ["week_date", "week_end", "low",
                  "ema40_repair_sustained3", "ema60_repair_sustained3",
                  "parent_reversal_candidate", "low_hold_invalidated_this_week"], [
            {"week_date": self.previous_week, "week_end": "2026-12-25", "low": "94",
             "ema40_repair_sustained3": "0", "ema60_repair_sustained3": "0",
             "parent_reversal_candidate": "0", "low_hold_invalidated_this_week": "0"},
            {"week_date": self.new_week, "week_end": "2027-01-01", "low": "96",
             "ema40_repair_sustained3": "0", "ema60_repair_sustained3": "0",
             "parent_reversal_candidate": "0", "low_hold_invalidated_this_week": "0"},
        ])
        write_csv(self.paths["events"], ["event_type", "candidate_week", "candidate_low",
                  "first_available_week"], [
            {"event_type": "LOW_CONFIRMED", "candidate_week": "2026-12-07",
             "candidate_low": "95", "first_available_week": "2026-12-14"},
        ])
        self.patchers = [
            patch.object(updater, "TECH", self.paths["tech"]),
            patch.object(updater, "TREND", self.paths["trend"]),
            patch.object(updater, "SIX", self.paths["six"]),
            patch.object(updater, "EVENTS", self.paths["events"]),
            patch.object(updater, "PANEL", self.paths["panel"]),
            patch.object(updater, "TRANSITIONS", self.paths["transitions"]),
            patch.object(updater, "CURRENT", self.paths["current"]),
        ]
        for p in self.patchers:
            p.start()

    def tearDown(self):
        for p in reversed(self.patchers):
            p.stop()
        self.tmp.cleanup()

    def run_main(self, *args):
        output = io.StringIO()
        with patch.object(sys, "argv", ["updater"] + list(args)), contextlib.redirect_stdout(output):
            updater.main()
        return output.getvalue()

    def test_new_week_appends_only_to_temporary_copy(self):
        result = json.loads(self.run_main())
        self.assertEqual(result["status"], "APPENDED")
        rows = read_csv(self.paths["panel"])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[-1]["week_date"], self.new_week)
        self.assertEqual(rows[-1]["reference_status"], "ACTIVE")
        self.assertEqual(rows[-1]["within_2pct_band"], "1")
        self.assertEqual(rows[-1]["trend_pressure_layer_count"], "3")
        self.assertEqual(rows[-1]["trend_pressure_breadth_change"], "EXPANSION")
        self.assertTrue(self.paths["current"].exists())
        self.assertEqual(read_csv(self.paths["current"])[0]["week_date"], self.new_week)

    def test_second_run_is_idempotent_and_does_not_change_files(self):
        self.run_main()
        before = {k: v.read_bytes() for k, v in self.paths.items() if v.exists()}
        result = json.loads(self.run_main())
        after = {k: v.read_bytes() for k, v in self.paths.items() if v.exists()}
        self.assertEqual(result["status"], "IDEMPOTENT_NOOP")
        self.assertEqual(before, after)

    def test_dry_run_does_not_write_any_file(self):
        before = {k: v.read_bytes() for k, v in self.paths.items() if v.exists()}
        result = json.loads(self.run_main("--dry-run"))
        after = {k: v.read_bytes() for k, v in self.paths.items() if v.exists()}
        self.assertEqual(result["status"], "DRY_RUN_VALIDATED")
        self.assertEqual(before, after)
        self.assertFalse(self.paths["current"].exists())

    def test_older_source_week_is_rejected_without_writing(self):
        for name in ("tech", "trend", "six"):
            rows = read_csv(self.paths[name])[:1]
            rows[0] = dict(rows[0])
            rows[0]["date" if name == "tech" else "week_date"] = "2026-12-14"
            write_csv(self.paths[name], list(rows[0].keys()), rows)
        before = self.paths["panel"].read_bytes()
        with self.assertRaisesRegex(SystemExit, "older than the panel"):
            self.run_main()
        self.assertEqual(before, self.paths["panel"].read_bytes())

    def test_missing_latest_week_alignment_is_data_pending(self):
        rows = read_csv(self.paths["six"])
        rows.pop()
        write_csv(self.paths["six"], list(rows[0].keys()), rows)
        before = self.paths["panel"].read_bytes()
        with self.assertRaisesRegex(SystemExit, "DATA_PENDING"):
            self.run_main()
        self.assertEqual(before, self.paths["panel"].read_bytes())

    def test_reference_replacement_resets_buffer_change_and_break_is_detected(self):
        events = read_csv(self.paths["events"])
        events.append({"event_type": "HIGHER_LOW_CONFIRMED",
                       "candidate_week": self.previous_week, "candidate_low": "97",
                       "first_available_week": self.new_week})
        write_csv(self.paths["events"], list(events[0].keys()), events)
        self.run_main()
        row = read_csv(self.paths["panel"])[-1]
        self.assertEqual(row["reference_candidate_week"], self.previous_week)
        self.assertEqual(row["low_buffer_change_1w_pp"], "")
        self.assertEqual(row["reference_status"], "INVALIDATED")

    def test_data_known_at_remains_unknown_without_evidence(self):
        self.run_main()
        row = read_csv(self.paths["panel"])[-1]
        self.assertEqual(row["data_known_at"], "UNKNOWN_NOT_RECORDED")
        self.assertEqual(row["data_asof"], self.new_week)

    def test_two_consecutive_new_weeks_append_in_order(self):
        self.run_main()
        next_week = "2027-01-04"
        for name, key, row in [
            ("tech", "date", {"date": next_week, "close": "98", "rsi14": "31", "macd_hist": "-4"}),
            ("trend", "week_date", {"week_date": next_week, "ema20_pressure_active": "1",
             "ema40_environment_active": "0", "ema60_trend_active": "1"}),
            ("six", "week_date", {"week_date": next_week, "week_end": "2027-01-08", "low": "96",
             "ema40_repair_sustained3": "0", "ema60_repair_sustained3": "0",
             "parent_reversal_candidate": "0", "low_hold_invalidated_this_week": "0"}),
        ]:
            rows = read_csv(self.paths[name])
            rows.append(row)
            write_csv(self.paths[name], list(rows[0].keys()), rows)
        result = json.loads(self.run_main())
        self.assertEqual(result["status"], "APPENDED")
        dates = [r["week_date"] for r in read_csv(self.paths["panel"])]
        self.assertEqual(dates, [self.previous_week, self.new_week, next_week])
        self.assertEqual(read_csv(self.paths["current"])[0]["week_date"], next_week)

    def test_upstream_latest_date_mismatch_is_data_pending(self):
        rows = read_csv(self.paths["tech"])
        rows.append({"date": "2027-01-04", "close": "98", "rsi14": "31", "macd_hist": "-4"})
        write_csv(self.paths["tech"], list(rows[0].keys()), rows)
        before = self.paths["panel"].read_bytes()
        with self.assertRaisesRegex(SystemExit, "DATA_PENDING"):
            self.run_main()
        self.assertEqual(before, self.paths["panel"].read_bytes())

    def test_missing_intermediate_week_is_rejected(self):
        for name in ("tech", "trend", "six"):
            rows = read_csv(self.paths[name])
            key = "date" if name == "tech" else "week_date"
            rows[-1][key] = "2027-01-11"
            if name == "six":
                rows[-1]["week_end"] = "2027-01-15"
            write_csv(self.paths[name], list(rows[0].keys()), rows)
        before = self.paths["panel"].read_bytes()
        with self.assertRaisesRegex(SystemExit, "intermediate complete weeks are missing"):
            self.run_main()
        self.assertEqual(before, self.paths["panel"].read_bytes())

    def test_read_only_upstream_lineage_audit(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, str(root / "tools/cyb_online_causal_observation_lineage_audit.py")],
            cwd=root, capture_output=True, text=True, check=True
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "PASS")
        self.assertFalse(report["pipeline_boundary"]["weekly_technical_and_state_rebuild_in_legacy_workflow"])
        self.assertFalse(report["pipeline_boundary"]["new_observation_panel_update_in_legacy_workflow"])
        self.assertFalse(report["pipeline_boundary"]["new_observation_qa_is_scheduled"])

    def test_weekly_ohlcv_rebuild_matches_stored_file(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, str(root / "tools/cyb_weekly_ohlcv_rebuild_audit.py")],
            cwd=root, capture_output=True, text=True, check=True
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["mismatch_count"], 0)
        self.assertFalse(report["write_performed"])

    def test_weekly_technical_feature_reconstruction_audit_runs_read_only(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, str(root / "tools/cyb_weekly_technical_features_rebuild_audit.py")],
            cwd=root, capture_output=True, text=True, check=True
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["weekly_rows"], 849)
        self.assertEqual(report["feature_rows"], 849)
        self.assertIn("ema20", report["results"])
        self.assertIn("rsi14", report["results"])

    def test_independent_three_and_six_layer_state_rebuild(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, str(root / "tools/cyb_state_machine_rebuild_audit.py")],
            cwd=root, capture_output=True, text=True
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["weekly_rows"], 849)
        self.assertFalse(report["write_performed"])
        self.assertIn(report["status"], ("PASS", "DIAGNOSTIC_MISMATCH"))
        if report["status"] != "PASS":
            self.fail("Independent state reconstruction mismatches: " + json.dumps(report, ensure_ascii=False))

    def test_provenance_and_isolated_pipeline_replay(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, str(root / "tools/cyb_data_provenance_pipeline_audit.py")],
            cwd=root, capture_output=True, text=True, check=True
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["weekly_rows"], 849)
        self.assertTrue(report["repository_inputs_unchanged"])
        self.assertEqual(report["isolated_pipeline"]["dry_run"], "DRY_RUN_VALIDATED")
        self.assertEqual(report["isolated_pipeline"]["isolated_append"], "APPENDED")
        self.assertEqual(report["isolated_pipeline"]["idempotent_repeat"], "IDEMPOTENT_NOOP")
        self.assertEqual(report["isolated_pipeline"]["misaligned_date_fault"], "REJECTED_BEFORE_UPDATE")


if __name__ == "__main__":
    unittest.main()
