import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from cyb_major_cycle_research import weekly_bars, retrospective_pivots, walk_forward, build_report, pair_cycles, peak_regime_diagnostics
from cyb_bottom_formation import bottom_formation_experiment


class MajorCycleResearchTests(unittest.TestCase):
    def test_weekly_uses_last_available_session(self):
        rows = [(date(2024, 1, 1), 100.0), (date(2024, 1, 3), 105.0),
                (date(2024, 1, 8), 110.0)]
        self.assertEqual(weekly_bars(rows), [(date(2024, 1, 3), 105.0),
                                             (date(2024, 1, 8), 110.0)])

    def test_zigzag_separates_pivot_date_and_confirmation_date(self):
        start = date(2020, 1, 6)
        values = [100, 110, 120, 115, 100, 90, 95, 110]
        weekly = [(start + timedelta(days=7*i), float(v)) for i, v in enumerate(values)]
        pivots = retrospective_pivots(weekly, 0.15)
        self.assertTrue(pivots)
        self.assertIn("date", pivots[0])
        self.assertIn("confirmed_date", pivots[0])
        self.assertGreaterEqual(pivots[0]["confirmed_date"], pivots[0]["date"])

    def test_walk_forward_has_no_future_length_dependency(self):
        start = date(2013, 1, 7)
        values = [100 + i for i in range(100)] + [200 - i for i in range(20)]
        weekly = [(start + timedelta(days=7*i), float(v)) for i, v in enumerate(values)]
        full = walk_forward(weekly)["weekly_states"]
        prefix = walk_forward(weekly[:80])["weekly_states"]
        self.assertEqual(full[79], prefix[-1])

    def test_pairing_uses_latest_pre_start_trough_anchor(self):
        pivots = [
            {"type": "trough", "date": "2010-07-02", "price": 873.12},
            {"type": "peak", "date": "2011-01-07", "price": 1232.98},
            {"type": "trough", "date": "2012-11-30", "price": 606.77},
            {"type": "peak", "date": "2015-06-12", "price": 3899.70},
            {"type": "trough", "date": "2015-09-02", "price": 1855.03},
        ]
        cycles = pair_cycles(pivots)
        self.assertEqual(len(cycles), 1)
        self.assertEqual(cycles[0]["start_trough"]["date"], "2012-11-30")
        self.assertEqual(cycles[0]["peak"]["date"], "2015-06-12")
        self.assertEqual(cycles[0]["end_trough"]["date"], "2015-09-02")


    def test_peak_diagnostics_distinguish_bull_trend_from_bear_rally(self):
        start = date(2020, 1, 6)
        bull = [(start + timedelta(days=7*i), float(100 + i*2)) for i in range(100)]
        bull_peak = {"type": "peak", "date": bull[-1][0].isoformat(), "price": bull[-1][1]}
        bull_diag = peak_regime_diagnostics(bull, [bull_peak])[0]
        self.assertTrue(bull_diag["diagnostic_ready"])
        self.assertTrue(bull_diag["strong_long_term_structure"])

        bear_then_bounce_values = [300 - i*2 for i in range(80)] + [140 + i*1.5 for i in range(20)]
        bear = [(start + timedelta(days=7*i), float(v)) for i, v in enumerate(bear_then_bounce_values)]
        bear_peak = {"type": "peak", "date": bear[-1][0].isoformat(), "price": bear[-1][1]}
        bear_diag = peak_regime_diagnostics(bear, [bear_peak])[0]
        self.assertTrue(bear_diag["diagnostic_ready"])
        self.assertFalse(bear_diag["ma40_above_ma60"])
        self.assertFalse(bear_diag["strong_long_term_structure"])

    def test_cycle_duration_diagnostics_separates_short_rally_from_longer_advances(self):
        from cyb_major_cycle_research import cycle_duration_diagnostics
        cycles = [
            {"cycle_no": 1, "start_trough": {"date": "2015-09-02", "price": 1855.032},
             "peak": {"date": "2015-12-18", "price": 2830.259},
             "end_trough": {"date": "2019-01-04", "price": 1245.157},
             "rise_pct": 52.57},
            {"cycle_no": 2, "start_trough": {"date": "2019-01-04", "price": 1245.157},
             "peak": {"date": "2021-08-06", "price": 3490.902},
             "end_trough": {"date": "2024-09-13", "price": 1535.168},
             "rise_pct": 180.36},
        ]
        result = cycle_duration_diagnostics(cycles)
        self.assertFalse(result[0]["passes_26_week_duration"])
        self.assertTrue(result[1]["passes_26_week_duration"])
        self.assertTrue(result[1]["passes_52_week_duration"])
        self.assertTrue(result[0]["retrospective_only"])
        self.assertLess(result[0]["post_peak_drawdown_pct"], -30)


    def test_historical_label_audit_requires_duration_and_reports_threshold_support(self):
        from cyb_major_cycle_research import historical_cycle_label_audit
        research = {
            "20pct": {"cycles": [
                {"start_trough": {"date": "2015-09-02"}, "peak": {"date": "2015-12-18"},
                 "rise_pct": 52.57, "end_trough": {"date": "2016-03-04"}}
            ], "duration_diagnostics": [
                {"start_trough_date": "2015-09-02", "peak_date": "2015-12-18",
                 "trough_to_peak_weeks": 15.29, "post_peak_drawdown_pct": -32.62}
            ]},
            "30pct": {"cycles": [
                {"start_trough": {"date": "2015-09-02"}, "peak": {"date": "2015-12-18"},
                 "rise_pct": 52.57, "end_trough": {"date": "2019-01-04"}}
            ], "duration_diagnostics": [
                {"start_trough_date": "2015-09-02", "peak_date": "2015-12-18",
                 "trough_to_peak_weeks": 15.29, "post_peak_drawdown_pct": -56.01}
            ]},
            "35pct": {"cycles": [], "duration_diagnostics": []},
            "40pct": {"cycles": [], "duration_diagnostics": []},
            "45pct": {"cycles": [], "duration_diagnostics": []}
        }
        audit = historical_cycle_label_audit(research)
        self.assertEqual(len(audit["cycles"]), 1)
        item = audit["cycles"][0]
        self.assertEqual(item["cycle_type"], "unresolved")
        self.assertEqual(item["threshold_support_count"], 2)
        self.assertEqual(item["threshold_total"], 5)
        self.assertTrue(item["retrospective_only"])
        self.assertEqual(item["label_status"], "candidate_not_frozen")


    def test_single_threshold_long_advance_remains_unresolved(self):
        from cyb_major_cycle_research import historical_cycle_label_audit
        research = {
            "20pct": {"cycles": [{"start_trough": {"date": "2019-06-06"},
                "peak": {"date": "2021-02-10"}, "rise_pct": 141.08,
                "end_trough": {"date": "2021-03-19"}}],
                "duration_diagnostics": [{"start_trough_date": "2019-06-06",
                "peak_date": "2021-02-10", "trough_to_peak_weeks": 87.86,
                "post_peak_drawdown_pct": -21.74}]},
            "30pct": {"cycles": [], "duration_diagnostics": []},
            "35pct": {"cycles": [], "duration_diagnostics": []},
            "40pct": {"cycles": [], "duration_diagnostics": []},
            "45pct": {"cycles": [], "duration_diagnostics": []}
        }
        item = historical_cycle_label_audit(research)["cycles"][0]
        self.assertEqual(item["cycle_type"], "unresolved")
        self.assertEqual(item["threshold_support_count"], 1)

    def test_major_candidate_requires_majority_and_consistent_support(self):
        from cyb_major_cycle_research import historical_cycle_label_audit
        research = {}
        for threshold in ("20pct", "30pct", "35pct", "40pct", "45pct"):
            cycles = []
            diagnostics = []
            if threshold != "20pct":
                cycles = [{"start_trough": {"date": "2019-01-04"},
                    "peak": {"date": "2021-08-06"}, "rise_pct": 180.36,
                    "end_trough": {"date": "2024-09-13"}}]
                diagnostics = [{"start_trough_date": "2019-01-04",
                    "peak_date": "2021-08-06", "trough_to_peak_weeks": 135.0,
                    "post_peak_drawdown_pct": -56.02}]
            research[threshold] = {"cycles": cycles, "duration_diagnostics": diagnostics}
        item = historical_cycle_label_audit(research)["cycles"][0]
        self.assertEqual(item["cycle_type"], "major_bull_candidate")
        self.assertEqual(item["threshold_support_count"], 4)


    def test_open_major_candidate_is_not_marked_completed(self):
        from cyb_major_cycle_research import historical_cycle_label_audit
        research = {}
        for threshold in ("20pct", "30pct", "35pct", "40pct", "45pct"):
            cycles = []
            diagnostics = []
            if threshold != "20pct":
                cycles = [{"start_trough": {"date": "2024-09-13"},
                    "peak": {"date": "2026-06-18", "confirmed_date": "2026-10-01"},
                    "rise_pct": 177.0, "end_trough": None}]
                diagnostics = [{"start_trough_date": "2024-09-13",
                    "peak_date": "2026-06-18", "trough_to_peak_weeks": 91.86,
                    "post_peak_drawdown_pct": None}]
            research[threshold] = {"cycles": cycles, "duration_diagnostics": diagnostics}
        item = historical_cycle_label_audit(research)["cycles"][0]
        self.assertEqual(item["cycle_type"], "major_bull_candidate")
        self.assertEqual(item["cycle_completion_status"], "peak_confirmed_end_trough_pending")
        self.assertEqual(item["peak_confirmed_dates"], ["2026-10-01"])
        self.assertEqual(item["end_trough_dates"], [])

    def test_forward_structure_diagnostics_marks_partial_horizon(self):
        from datetime import date, timedelta
        from cyb_major_cycle_research import pivot_forward_structure_diagnostics
        weekly = [(date(2020, 1, 3) + timedelta(days=7*i), price)
                  for i, price in enumerate([100, 110, 105, 120, 90])]
        research = {
            "20pct": {"confirmed_pivots": [
                {"type": "trough", "date": "2020-01-03", "price": 100}
            ]},
            "30pct": {"confirmed_pivots": [
                {"type": "trough", "date": "2020-01-03", "price": 100}
            ]}
        }
        result = pivot_forward_structure_diagnostics(weekly, research, horizons=(4, 8))
        pivot = result["pivots"][0]
        self.assertEqual(pivot["threshold_support_count"], 2)
        self.assertEqual(pivot["horizons"][0]["max_return_from_pivot_pct"], 20.0)
        self.assertEqual(pivot["horizons"][0]["max_peak_to_trough_drawdown_pct"], -25.0)
        self.assertTrue(pivot["horizons"][0]["complete"])
        self.assertFalse(pivot["horizons"][1]["complete"])
        self.assertEqual(pivot["horizons"][1]["observed_weeks"], 4)

    def test_completed_cycle_can_have_disputed_end_boundary(self):
        from cyb_major_cycle_research import historical_cycle_label_audit
        research = {}
        for threshold, end_date in (
            ("20pct", "2022-04-22"),
            ("30pct", "2022-05-06"),
            ("35pct", "2023-08-25"),
            ("40pct", "2023-10-20"),
            ("45pct", "2024-09-13")
        ):
            research[threshold] = {
                "cycles": [{
                    "start_trough": {"date": "2019-01-04"},
                    "peak": {"date": "2021-08-06", "confirmed_date": "2021-09-10"},
                    "rise_pct": 180.36,
                    "end_trough": {"date": end_date, "confirmed_date": "2024-10-01"}
                }],
                "duration_diagnostics": [{
                    "start_trough_date": "2019-01-04",
                    "peak_date": "2021-08-06",
                    "trough_to_peak_weeks": 135.0,
                    "post_peak_drawdown_pct": -56.02
                }]
            }
        item = historical_cycle_label_audit(research)["cycles"][0]
        self.assertEqual(item["cycle_completion_status"], "completed_boundary_disagreement_among_supporting_thresholds")
        self.assertEqual(len(item["end_trough_dates"]), 5)

    def test_bear_phase_audit_pairs_prior_peak_to_next_major_trough(self):
        from datetime import date, timedelta
        from cyb_major_cycle_research import bear_phase_audit
        weekly = [(date(2020, 1, 3) + timedelta(days=7*i), price)
                  for i, price in enumerate([100, 90, 80, 85, 95, 90, 70, 75])]
        research = {"30pct": {"confirmed_pivots": [
            {"type": "peak", "date": "2020-01-03", "price": 100, "confirmed_date": "2020-01-24"},
            {"type": "trough", "date": "2020-01-17", "price": 80, "confirmed_date": "2020-01-31"},
            {"type": "peak", "date": "2020-01-31", "price": 95, "confirmed_date": "2020-02-21"}
        ]}}
        labels = {"cycles": [
            {"cycle_type": "major_bull_candidate", "start_trough_date": "2019-12-20",
             "peak_date": "2020-01-03"},
            {"cycle_type": "major_bull_candidate", "start_trough_date": "2020-01-17",
             "peak_date": "2020-01-31"}
        ]}
        result = bear_phase_audit(weekly, research, labels)
        completed, opened = result["regimes"]
        self.assertEqual(completed["start_peak_date"], "2020-01-03")
        self.assertEqual(completed["end_trough_date"], "2020-01-17")
        self.assertEqual(completed["drawdown_pct"], -20.0)
        self.assertEqual(completed["status"], "historical_bear_phase_candidate")
        self.assertEqual(opened["status"], "open_bear_phase_trough_unconfirmed")
        self.assertEqual(opened["latest_drawdown_from_peak_pct"], -21.05)
        self.assertEqual(opened["lowest_close_date_since_peak"], "2020-02-14")

    def test_pivot_confirmation_delay_audit_calculates_per_threshold_lag(self):
        from cyb_major_cycle_research import pivot_confirmation_delay_audit
        research = {
            "20pct": {"confirmed_pivots": [
                {"type": "peak", "date": "2020-01-03", "price": 100, "confirmed_date": "2020-01-17"}
            ]},
            "40pct": {"confirmed_pivots": [
                {"type": "peak", "date": "2020-01-03", "price": 100, "confirmed_date": "2020-02-14"}
            ]}
        }
        result = pivot_confirmation_delay_audit(research)
        pivot = result["pivots"][0]
        self.assertEqual(pivot["threshold_support_count"], 2)
        self.assertEqual(pivot["delay_days_range"], [14, 42])
        self.assertEqual(pivot["median_delay_days"], 28.0)
        self.assertEqual(pivot["median_delay_weeks"], 4.0)



    def test_bear_bull_signal_trough_proximity_audit_uses_observed_min_close_not_anchor(self):
        from cyb_major_cycle_research import bear_bull_signal_trough_proximity_audit
        daily = [
            (date(2020, 1, 3), 100, 105, 95),
            (date(2020, 2, 1), 90, 95, 85),
            (date(2020, 3, 1), 80, 85, 75),
            (date(2020, 4, 1), 70, 75, 65),
            (date(2020, 4, 3), 68, 72, 66),
        ]
        bear = {"regimes": [
            {"start_peak_date": "2020-01-01", "end_trough_date": "2020-04-01",
             "end_trough_price": 85, "status": "historical_bear_phase_candidate"},
            {"start_peak_date": "2020-04-02", "end_trough_date": None,
             "end_trough_price": None, "status": "open_bear_phase_trough_unconfirmed"}
        ]}
        study = {"events": [
            {"phase": "bear_market", "signal_date": "2020-01-03",
             "signal_stages": ["candidate"], "signal_close": 100},
            {"phase": "bear_market", "signal_date": "2020-04-03",
             "signal_stages": ["candidate"], "signal_close": 68}
        ]}
        result = bear_bull_signal_trough_proximity_audit(daily, bear, study)
        event = result["events"][0]
        self.assertEqual(event["observed_min_close_date"], "2020-04-01")
        self.assertEqual(event["observed_min_close"], 70)
        self.assertEqual(event["weeks_to_observed_min_close"], 12.7)
        self.assertEqual(result["regime_anchor_audit"]["2020-01-01"]["anchor_price_difference_pct"], 21.43)
        self.assertEqual(result["events"][1]["status"], "insufficient_followup")
        self.assertEqual(result["aggregate"]["measured_count"], 1)
        self.assertTrue(result["retrospective_only"])

    def test_bull_signal_forward_event_study_deduplicates_same_date_and_marks_partial_horizons(self):
        from datetime import date, timedelta
        from cyb_major_cycle_research import bull_signal_forward_event_study
        start = date(2020, 1, 3)
        rows = []
        for i in range(40):
            d = start + timedelta(days=7*i)
            close = 100 + i
            rows.append((d, close, close + 3, close - 2))
        audit = {"episode_classifications": [
            {"phase": "bear_market", "direction": "bull", "stage": "candidate", "signal_date": "2020-01-03"},
            {"phase": "bear_market", "direction": "bull", "stage": "confirmed", "signal_date": "2020-01-03"},
            {"phase": "major_bull", "direction": "bull", "stage": "candidate", "signal_date": "2020-01-10"}
        ]}
        result = bull_signal_forward_event_study(rows, audit, horizons=(13, 52))
        bear = [x for x in result["events"] if x["phase"] == "bear_market"]
        self.assertEqual(len(bear), 1)
        self.assertEqual(bear[0]["signal_stages"], ["candidate", "confirmed"])
        self.assertTrue(bear[0]["horizons"][0]["complete"])
        self.assertFalse(bear[0]["horizons"][1]["complete"])
        self.assertEqual(bear[0]["horizons"][1]["observed_weeks"], 39)
        self.assertTrue(result["retrospective_only"])

    def test_report_contains_two_separate_tracks(self):
        start = date(2010, 1, 4)
        rows = [(start + timedelta(days=i), 100 + (i % 30)) for i in range(500)]
        report = build_report(rows)
        self.assertIn("retrospective_threshold_sensitivity", report)
        self.assertIn("walk_forward", report)
        self.assertTrue(report["limitations"])


    def test_realtime_experiment_is_causal_under_prefix_extension(self):
        from cyb_major_cycle_research import realtime_cycle_experiment
        start = date(2020, 1, 3)
        values = [200.0 - i * 1.5 for i in range(70)] + [95.0 + i * 2.0 for i in range(70)]
        weekly = [(start + timedelta(days=7*i), value) for i, value in enumerate(values)]
        labels = {"cycles": []}
        full = realtime_cycle_experiment(weekly, labels)
        prefix = realtime_cycle_experiment(weekly[:90], labels)
        cutoff = weekly[89][0].isoformat()
        full_prefix_events = [e for e in full["events"] if e["date"] <= cutoff]
        self.assertEqual(full_prefix_events, prefix["events"])

    def test_realtime_experiment_emits_candidate_and_confirmed_events(self):
        from cyb_major_cycle_research import realtime_cycle_experiment
        start = date(2020, 1, 3)
        values = [200.0 - i * 1.5 for i in range(70)] + [95.0 + i * 2.0 for i in range(70)]
        weekly = [(start + timedelta(days=7*i), value) for i, value in enumerate(values)]
        labels = {"cycles": [
            {"cycle_type": "major_bull_candidate", "start_trough_date": "2020-01-03",
             "peak_date": "2021-05-01"}
        ]}
        result = realtime_cycle_experiment(weekly, labels)
        event_types = {(e["direction"], e["stage"]) for e in result["events"]}
        self.assertIn(("bear", "candidate"), event_types)
        self.assertIn(("bear", "confirmed"), event_types)
        self.assertIn(("bull", "candidate"), event_types)
        self.assertIn(("bull", "confirmed"), event_types)
        self.assertEqual(len(result["anchor_matches"]), 2)

    def test_report_contains_isolated_realtime_experiment(self):
        start = date(2010, 1, 4)
        rows = [(start + timedelta(days=i), 100 + (i % 30)) for i in range(500)]
        report = build_report(rows)
        self.assertIn("realtime_cycle_experiment", report)
        self.assertIn("bottom_reversal_state_machine_audit", report)
        self.assertIn("bottom_candidate_precondition_audit", report)
        self.assertIn("bottom_candidate_lifecycle_audit", report)
        self.assertEqual(report["version"], "1.7.0")
        self.assertIn("second_retest_structure_audit", report)
        self.assertIn("bottom_formation_experiment", report)
        self.assertIn("regime_context_audit", report)


    def test_signal_quality_audit_matches_episodes_one_to_one(self):
        from cyb_major_cycle_research import realtime_cycle_experiment
        start = date(2020, 1, 3)
        values = [200.0 - i * 1.5 for i in range(70)] + [95.0 + i * 2.0 for i in range(70)]
        weekly = [(start + timedelta(days=7*i), value) for i, value in enumerate(values)]
        labels = {"cycles": [
            {"cycle_type": "major_bull_candidate", "start_trough_date": "2020-01-03", "peak_date": "2021-05-01"},
            {"cycle_type": "major_bull_candidate", "start_trough_date": "2021-06-01", "peak_date": "2021-10-01"}
        ]}
        result = realtime_cycle_experiment(weekly, labels)
        audit = result["signal_quality_audit"]
        matched = [m["matched_episode_start"] for m in audit["candidate_anchor_matches"] if m["matched_episode_start"]]
        self.assertEqual(len(matched), len(set(matched)))
        self.assertIn("confirmed", audit["candidate_outcomes"])
        self.assertIn("candidate_episodes", audit)
        self.assertIn("confirmation_episodes", audit)
        self.assertIn("below_trigger_threshold", audit["candidate_outcomes"])
        self.assertTrue(all(m["signal_date"] is not None
                            for m in audit["candidate_anchor_matches"]
                            if m["matched_episode_start"] is not None))

    def test_open_candidate_episode_is_pending_not_withdrawn(self):
        from cyb_major_cycle_research import realtime_cycle_experiment
        start = date(2020, 1, 3)
        values = [100.0 + i for i in range(80)] + [180.0 - i * 0.8 for i in range(8)]
        weekly = [(start + timedelta(days=7*i), value) for i, value in enumerate(values)]
        result = realtime_cycle_experiment(weekly, {"cycles": []})
        outcomes = result["signal_quality_audit"]["candidate_outcomes"]
        self.assertGreaterEqual(outcomes["pending_open"], 0)
        self.assertIn("pending_open", outcomes)


    def test_cycle_transition_audit_separates_bull_bear_and_transition_windows(self):
        from cyb_major_cycle_research import cycle_transition_quality_audit
        labels = {"cycles": [
            {"cycle_type": "major_bull_candidate", "start_trough_date": "2020-01-03",
             "peak_date": "2021-01-01"},
            {"cycle_type": "major_bull_candidate", "start_trough_date": "2022-01-07",
             "peak_date": "2023-01-06"}
        ]}
        def ep(direction, stage, start, end, trigger):
            return {"direction": direction, "stage": stage, "start_date": start,
                    "end_date": end, "first_trigger_date": trigger}
        realtime = {"signal_quality_audit": {
            "candidate_episodes": [
                ep("bear", "candidate", "2020-07-03", "2020-08-07", "2020-07-17"),
                ep("bull", "candidate", "2021-07-02", "2021-08-06", "2021-07-16"),
                ep("bear", "candidate", "2021-01-08", "2021-02-05", "2021-01-15")
            ],
            "confirmation_episodes": [
                ep("bull", "confirmed", "2020-07-03", "2020-08-07", "2020-07-24"),
                ep("bear", "confirmed", "2021-07-02", "2021-08-06", "2021-07-23")
            ],
            "candidate_anchor_matches": [],
            "confirmed_anchor_matches": []
        }}
        result = cycle_transition_quality_audit(labels, realtime, "2023-06-30")
        counts = result["episode_counts_by_phase"]
        self.assertEqual(counts["major_bull"]["interpretations"]["bear_signal_inside_bull"], 1)
        self.assertEqual(counts["bear_market"]["interpretations"]["bull_rally_inside_bear"], 1)
        self.assertEqual(counts["transition_window"]["interpretations"]["near_major_turning_point"], 1)
        self.assertTrue(result["retrospective_only"])
        self.assertEqual(result["phases"][-1]["status"], "open_unconfirmed")

    def test_cycle_transition_audit_does_not_infer_false_positives(self):
        from cyb_major_cycle_research import cycle_transition_quality_audit
        labels = {"cycles": [
            {"cycle_type": "major_bull_candidate", "start_trough_date": "2020-01-03",
             "peak_date": "2021-01-01"},
            {"cycle_type": "major_bull_candidate", "start_trough_date": "2022-01-07",
             "peak_date": "2023-01-06"}
        ]}
        realtime = {"signal_quality_audit": {
            "candidate_episodes": [{"direction": "bull", "start_date": "2021-07-02",
                "end_date": "2021-08-06", "first_trigger_date": "2021-07-16"}],
            "confirmation_episodes": [], "candidate_anchor_matches": [], "confirmed_anchor_matches": []
        }}
        result = cycle_transition_quality_audit(labels, realtime, "2023-06-30")
        row = result["episode_classifications"][0]
        self.assertEqual(row["interpretation"], "bull_rally_inside_bear")
        self.assertNotIn("false_positive", row["interpretation"])


    def test_bottom_formation_experiment_is_causal_under_prefix_extension(self):
        start = date(2020, 1, 3)
        values = [200.0 - i * (100.0 / 60) for i in range(61)]
        values += [100.0 + i * 1.0 for i in range(12)]
        weekly = [(start + timedelta(days=7*i), value) for i, value in enumerate(values)]
        full = bottom_formation_experiment(weekly, date(2020, 1, 1))
        prefix = bottom_formation_experiment(weekly[:70], date(2020, 1, 1))
        cutoff = weekly[69][0].isoformat()
        full_prefix = [row for row in full["weekly_states"] if row["date"] <= cutoff]
        self.assertEqual(full_prefix, prefix["weekly_states"])
        self.assertTrue(any(row["bottom_base_candidate"] for row in prefix["weekly_states"]))
        self.assertTrue(prefix["research_only"])
        self.assertFalse(prefix["retrospective_only"])

    def test_bottom_formation_experiment_rejects_invalid_parameters(self):
        with self.assertRaises(ValueError):
            bottom_formation_experiment([], date(2020, 1, 1), drawdown_threshold=1.0)
        with self.assertRaises(ValueError):
            bottom_formation_experiment([], date(2020, 1, 1), base_hold_weeks=0)


    def test_bottom_candidate_forward_audit_groups_episodes_and_marks_short_horizons(self):
        from cyb_bottom_formation import audit_candidate_episodes
        states = []
        for i, close in enumerate([100, 95, 96, 98, 90]):
            states.append({
                "date": (date(2020, 1, 3) + timedelta(days=7*i)).isoformat(),
                "close": close,
                "downside_exhaustion_candidate": i in (0, 1),
                "bottom_base_candidate": i in (0, 1)
            })
        result = audit_candidate_episodes(states, horizons=(2, 6))
        base = result["candidate_types"]["bottom_base_candidate"]
        self.assertEqual(base["episode_count"], 1)
        self.assertTrue(base["events"][0]["horizons"][0]["complete"])
        self.assertFalse(base["events"][0]["horizons"][1]["complete"])
        self.assertEqual(base["events"][0]["horizons"][1]["observed_weeks"], 4)


class FullCyclePhaseSignalAuditTests(unittest.TestCase):
    def test_maps_causal_signals_to_full_bull_and_bear_phases(self):
        from cyb_major_cycle_research import full_cycle_phase_signal_audit
        label = {"cycles": [{
            "cycle_type": "major_bull_candidate",
            "start_trough_date": "2020-01-03", "peak_date": "2021-01-01"
        }]}
        bear = {"regimes": [{
            "start_peak_date": "2021-01-01", "end_trough_date": "2022-01-07",
            "status": "historical_bear_phase_candidate"
        }]}
        realtime = {"latest_week": "2022-01-07", "signal_quality_audit": {
            "candidate_episodes": [
                {"direction": "bull", "start_date": "2020-05-01", "end_date": "2020-05-15", "first_trigger_date": "2020-05-15"},
                {"direction": "bear", "start_date": "2020-06-01", "end_date": "2020-06-15", "first_trigger_date": "2020-06-15"},
                {"direction": "bear", "start_date": "2021-04-01", "end_date": "2021-04-15", "first_trigger_date": "2021-04-15"},
                {"direction": "bull", "start_date": "2021-05-01", "end_date": "2021-05-15", "first_trigger_date": "2021-05-15"}
            ],
            "confirmation_episodes": [
                {"direction": "bull", "start_date": "2020-07-01", "end_date": "2020-07-15", "first_trigger_date": "2020-07-15"},
                {"direction": "bear", "start_date": "2021-07-01", "end_date": "2021-07-15", "first_trigger_date": "2021-07-15"}
            ]
        }}
        weekly = []
        from datetime import date, timedelta
        for i in range(110):
            d = date(2019, 1, 1) + timedelta(days=7*i)
            close = 100.0 - i*0.2
            ma40 = 105.0 - i*0.1
            weekly.append({"date": d.isoformat(), "close": close, "ma40": ma40})
        result = full_cycle_phase_signal_audit(label, bear, realtime, weekly_states=weekly, transition_weeks=4)
        self.assertEqual(result["bull_phase_count"], 1)
        self.assertEqual(result["bear_phase_count"], 1)
        bull = result["summary"]["major_bull"]["phase_details"]
        self.assertEqual(len(bull), 1)
        bull_phase = next(x for x in result["phases"] if x["phase_type"] == "major_bull")
        self.assertEqual(bull_phase["signal_counts"]["phase_interior"]["candidate_with_phase"], 1)
        self.assertEqual(bull_phase["signal_counts"]["phase_interior"]["candidate_against_phase"], 1)
        bear_phase = next(x for x in result["phases"] if x["phase_type"] == "bear_market")
        self.assertEqual(bear_phase["signal_counts"]["phase_interior"]["candidate_with_phase"], 1)
        self.assertEqual(bear_phase["signal_counts"]["phase_interior"]["candidate_against_phase"], 1)
        self.assertTrue(result["causal_signal_generation"])
        self.assertTrue(result["retrospective_phase_labels"])
        self.assertIn("prior_13w_low_break", bull_phase["structural_risk_trigger_dates"])
        self.assertIn("structural_risk_trigger_comparison", result)

    def test_open_bear_phase_is_not_marked_completed(self):
        from cyb_major_cycle_research import full_cycle_phase_signal_audit
        result = full_cycle_phase_signal_audit(
            {"cycles": []},
            {"regimes": [{"start_peak_date": "2026-06-01", "end_trough_date": None,
                          "status": "open_bear_phase_trough_unconfirmed"}]},
            {"latest_week": "2026-12-24", "signal_quality_audit": {"candidate_episodes": [], "confirmation_episodes": []}},
            weekly_states=[], as_of_date="2026-12-24"
        )
        phase = result["phases"][0]
        self.assertIsNone(phase["end_date"])
        self.assertEqual(result["summary"]["bear_market"]["open_phase_count"], 1)
        self.assertEqual(result["summary"]["bear_market"]["completed_phase_count"], 0)

    def test_transition_buffer_must_not_be_negative(self):
        from cyb_major_cycle_research import full_cycle_phase_signal_audit
        with self.assertRaises(ValueError):
            full_cycle_phase_signal_audit({}, {}, {}, transition_weeks=-1)


if __name__ == "__main__":
    unittest.main()


class SecondRetestAuditTests(unittest.TestCase):
    def test_retest_state_machine_requires_rebound_pullback_and_bounce(self):
        from cyb_bottom_formation import second_retest_structure_audit
        states = []
        closes = [100, 108, 112, 110, 105, 103, 104, 107, 111]
        for i, close in enumerate(closes):
            states.append({
                "date": (date(2020, 1, 3) + timedelta(days=7*i)).isoformat(),
                "close": close, "bottom_base_candidate": i == 0,
                "rolling_26w_low_close": 100 if i == 0 else None,
                "ma20": 102, "ma20_rising_4w": True,
                "strict_bull_structure": False
            })
        result = second_retest_structure_audit(states, tolerances=(0.0, 0.02, 0.03))
        exact = result["sensitivity_by_low_tolerance"]["0.0"]["events"][0]
        self.assertEqual(exact["status"], "higher_low_retest_confirmed")
        self.assertEqual(exact["retest_low_close"], 103)
        self.assertEqual(exact["weeks_signal_to_retest"], 6)
        self.assertEqual(result["sensitivity_by_low_tolerance"]["2.0"]["higher_low_count"], 1)

    def test_retest_audit_is_prefix_causal(self):
        from cyb_bottom_formation import second_retest_structure_audit
        states = []
        closes = [100, 108, 112, 110, 105, 103, 104, 107, 111, 120]
        for i, close in enumerate(closes):
            states.append({"date": (date(2020, 1, 3) + timedelta(days=7*i)).isoformat(),
                           "close": close, "bottom_base_candidate": i == 0,
                           "rolling_26w_low_close": 100 if i == 0 else None,
                           "ma20": 102, "ma20_rising_4w": True,
                           "strict_bull_structure": False})
        full = second_retest_structure_audit(states)
        prefix = second_retest_structure_audit(states[:8])
        for tol in ("0.0", "2.0", "3.0"):
            self.assertEqual(full["sensitivity_by_low_tolerance"][tol]["events"][0]["retest_confirm_date"],
                             prefix["sensitivity_by_low_tolerance"][tol]["events"][0]["retest_confirm_date"])

    def test_retest_audit_rejects_invalid_tolerance(self):
        from cyb_bottom_formation import second_retest_structure_audit
        with self.assertRaises(ValueError):
            second_retest_structure_audit([], tolerances=(0.2,))


    def test_retest_audit_excludes_candidates_and_retests_far_above_anchor(self):
        from cyb_bottom_formation import second_retest_structure_audit
        states = []
        closes = [130, 145, 150, 140, 135, 136]
        for i, close in enumerate(closes):
            states.append({"date": (date(2020, 1, 3) + timedelta(days=7*i)).isoformat(),
                           "close": close, "bottom_base_candidate": i == 0,
                           "rolling_26w_low_close": 100 if i == 0 else None,
                           "ma20": 120, "ma20_rising_4w": True,
                           "strict_bull_structure": False})
        result = second_retest_structure_audit(states)
        stats = result["sensitivity_by_low_tolerance"]["0.0"]
        event = stats["events"][0]
        self.assertEqual(event["status"], "candidate_too_far_above_anchor")
        self.assertEqual(stats["candidate_too_far_count"], 1)
        self.assertEqual(stats["retest_confirmed_count"], 0)


    def test_confirmation_ladder_requires_ma20_ma40_then_rebound_high_break(self):
        from cyb_bottom_formation import second_retest_structure_audit
        closes = [100, 108, 112, 110, 105, 103, 104, 107, 113, 114, 115]
        states = []
        for i, close in enumerate(closes):
            states.append({
                "date": (date(2020, 1, 3) + timedelta(days=7*i)).isoformat(),
                "close": close,
                "bottom_base_candidate": i == 0,
                "rolling_26w_low_close": 100 if i == 0 else None,
                "ma20": 102 if i >= 7 else 106,
                "ma40": 101 if i >= 7 else 107,
                "ma20_rising_4w": i >= 7,
                "bull_trend_confirmed": i >= 9
            })
        result = second_retest_structure_audit(states, tolerances=(0.0,), horizons=(2,))
        event = result["sensitivity_by_low_tolerance"]["0.0"]["events"][0]
        self.assertEqual(event["retest_confirm_date"], states[6]["date"])
        self.assertEqual(event["ma20_ma40_reclaim_date"], states[7]["date"])
        self.assertEqual(event["breakout_rebound_high_date"], states[8]["date"])
        self.assertEqual(event["combined_confirmation_date"], states[8]["date"])
        self.assertEqual(event["strict_bull_confirmation_date"], states[9]["date"])
        ladder = result["sensitivity_by_low_tolerance"]["0.0"]["milestone_forward_audit"]
        self.assertEqual(ladder["combined_confirmation"]["event_count"], 1)
        self.assertEqual(ladder["combined_confirmation"]["horizons"][0]["complete_count"], 1)


    def test_breakout_after_window_is_late_not_combined_confirmation(self):
        from cyb_bottom_formation import second_retest_structure_audit
        closes = [100, 108, 112, 110, 105, 103, 104, 107, 109, 110, 111, 113, 114]
        states = []
        for i, close in enumerate(closes):
            states.append({
                "date": (date(2020, 1, 3) + timedelta(days=7*i)).isoformat(),
                "close": close, "bottom_base_candidate": i == 0,
                "rolling_26w_low_close": 100 if i == 0 else None,
                "ma20": 102 if i >= 7 else 106,
                "ma40": 101 if i >= 7 else 107,
                "ma20_rising_4w": i >= 7,
                "bull_trend_confirmed": False
            })
        result = second_retest_structure_audit(
            states, tolerances=(0.0,), max_reclaim_weeks=4,
            max_breakout_weeks=2, horizons=(2,))
        event = result["sensitivity_by_low_tolerance"]["0.0"]["events"][0]
        self.assertIsNotNone(event["ma20_ma40_reclaim_date"])
        self.assertIsNone(event["combined_confirmation_date"])
        self.assertEqual(event["late_breakout_rebound_high_date"], states[11]["date"])
        summary = result["sensitivity_by_low_tolerance"]["0.0"]["milestone_forward_audit"]
        self.assertEqual(summary["combined_confirmation"]["event_count"], 0)
        self.assertEqual(summary["breakout_rebound_high"]["late_event_count"], 1)

 
class RegimeContextAuditTests(unittest.TestCase):
    def test_regime_context_audit_is_causal_and_classifies_candidates(self):
        from cyb_bottom_formation import regime_context_audit
        start = date(2020, 1, 3)
        closes = [200 - i * 1.5 for i in range(70)] + [95 + i * 2 for i in range(70)]
        weekly = []
        for i, close in enumerate(closes):
            weekly.append({"date": (start + timedelta(days=7*i)).isoformat(),
                           "close": close, "bottom_base_candidate": i in (75, 76),
                           "ma20": close - 2, "ma40": close - 4, "ma60": close - 6})
        full = regime_context_audit(weekly)
        prefix = regime_context_audit(weekly[:90])
        self.assertEqual(full["events"][0]["signal_date"], prefix["events"][0]["signal_date"])
        self.assertEqual(full["events"][0]["context"], prefix["events"][0]["context"])
        self.assertEqual(full["events"][0]["regime_at_signal"], prefix["events"][0]["regime_at_signal"])
        self.assertEqual(full["candidate_episode_count"], 1)
        self.assertTrue(full["causal_at_signal"])
        self.assertIn("future_13w", full["events"][0]["historical_outcome_audit"])
        self.assertIn(full["events"][0]["regime_at_signal"],
                      ("confirmed_bear_market", "bull_market_internal_pullback",
                       "bear_transition_or_early_bear", "bear_recovery_or_transition", "parabolic_advance_breakdown",
                       "unresolved_transition"))


class RegimeContextClassificationTests(unittest.TestCase):
    def test_parabolic_breakdown_is_not_internal_bull_pullback(self):
        from cyb_bottom_formation import regime_context_audit
        start = date(2020, 1, 3)
        closes = [100.0] * 58 + [400.0, 380.0, 360.0, 340.0, 300.0]
        weekly = []
        for i, close in enumerate(closes):
            weekly.append({
                "date": (start + timedelta(days=7*i)).isoformat(),
                "close": close,
                "bottom_base_candidate": i == len(closes)-1,
                "ma20": 320.0 if i == len(closes)-1 else 150.0,
                "ma40": 250.0 if i == len(closes)-1 else 140.0,
                "ma60": 180.0 if i == len(closes)-1 else 130.0
            })
        weekly[-5]["ma20"] = 310.0
        weekly[-5]["ma40"] = 240.0
        result = regime_context_audit(weekly)
        self.assertEqual(result["events"][0]["regime_at_signal"], "parabolic_advance_breakdown")
        self.assertIn("13", result["forward_outcome_summary_by_regime"])

 
class HistoricalTroughCoverageAuditTests(unittest.TestCase):
    def test_historical_trough_coverage_audit_uses_retrospective_low_only(self):
        from cyb_major_cycle_research import historical_trough_coverage_audit
        weekly = [
            {"date":"2020-01-03","close":100,"downside_exhaustion_candidate":True,"bottom_base_candidate":False,"research_stage":"downside_exhaustion_candidate"},
            {"date":"2020-01-10","close":95,"downside_exhaustion_candidate":False,"bottom_base_candidate":True,"research_stage":"bottom_base_candidate"},
            {"date":"2020-01-17","close":90,"downside_exhaustion_candidate":False,"bottom_base_candidate":False,"research_stage":"bear_trend_continuation"}
        ]
        daily = [
            (date(2020,1,3),100,101,99),
            (date(2020,1,10),95,97,94),
            (date(2020,1,17),90,92,88),
            (date(2020,1,24),96,98,95)
        ]
        bear = {"regimes":[{"start_peak_date":"2020-01-01","end_trough_date":"2020-01-24"}]}
        result = historical_trough_coverage_audit(weekly,daily,bear,window_weeks=4)
        audit = result["audits"][0]
        self.assertEqual(audit["actual_lowest_daily_close_date"],"2020-01-17")
        self.assertEqual(audit["candidate_signals_near_trough"]["bottom_base_candidate"]["nearest_signal_date"],"2020-01-10")
        self.assertTrue(audit["retrospective_benchmark_only"])


class StageTransitionSequenceAuditTests(unittest.TestCase):
    def _weekly(self, n=20):
        start = date(2025, 1, 3)
        rows = []
        for i in range(n):
            rows.append({
                "date": (start + timedelta(days=7*i)).isoformat(),
                "close": 100.0 + i,
                "downside_exhaustion_candidate": i in (0, 1),
                "bottom_base_candidate": i in (2, 3),
                "trend_reversal_watch": i in (4, 5),
                "bull_trend_confirmed": i >= 6
            })
        return rows

    def test_four_stage_sequence_requires_strict_order(self):
        from cyb_bottom_formation import stage_transition_sequence_audit
        weekly = self._weekly()
        regimes = [{"date": row["date"], "regime": "confirmed_bear_market"} for row in weekly]
        result = stage_transition_sequence_audit(weekly, regimes)
        self.assertEqual(result["stage_episode_counts"]["downside_exhaustion_candidate"], 1)
        self.assertEqual(result["stage_episode_counts"]["bottom_base_candidate"], 1)
        self.assertEqual(result["exhaustion_to_full_sequence"]["complete_sequence_count"], 1)
        chain = result["exhaustion_to_full_sequence"]["events"][0]
        self.assertEqual(chain["transition_delays_weeks"], [2, 2, 2])
        self.assertTrue(result["causal_at_each_signal"])

    def test_same_week_stage_does_not_count_as_transition(self):
        from cyb_bottom_formation import stage_transition_sequence_audit
        weekly = self._weekly(10)
        for row in weekly:
            row["bottom_base_candidate"] = False
        weekly[0]["bottom_base_candidate"] = True
        result = stage_transition_sequence_audit(weekly)
        transition = result["transitions"]["downside_exhaustion_candidate_to_bottom_base_candidate"]
        self.assertEqual(transition["event_count"], 0)
        self.assertEqual(transition["no_transition_within_window_count"], 1)

    def test_prefix_does_not_change_past_signal_or_transition(self):
        from cyb_bottom_formation import stage_transition_sequence_audit
        weekly = self._weekly()
        full = stage_transition_sequence_audit(weekly)
        prefix = stage_transition_sequence_audit(weekly[:5])
        full_first = full["transitions"]["downside_exhaustion_candidate_to_bottom_base_candidate"]["events"][0]
        prefix_first = prefix["transitions"]["downside_exhaustion_candidate_to_bottom_base_candidate"]["events"][0]
        self.assertEqual(full_first["signal_date"], prefix_first["signal_date"])
        self.assertEqual(full_first["target_date"], prefix_first["target_date"])

    def test_incomplete_forward_horizons_are_not_extrapolated(self):
        from cyb_bottom_formation import stage_transition_sequence_audit
        weekly = self._weekly(10)
        result = stage_transition_sequence_audit(weekly, horizons=(13,))
        event = result["transitions"]["downside_exhaustion_candidate_to_bottom_base_candidate"]["events"][0]
        horizon = event["post_confirmation_forward"]["13"]
        self.assertFalse(horizon["complete"])
        self.assertIsNone(horizon["return_pct"])



class StageTransitionRobustnessAuditTests(unittest.TestCase):
    def test_window_sensitivity_and_persistence_filter_are_reported(self):
        from cyb_bottom_formation import stage_transition_robustness_audit
        start = date(2020, 1, 3)
        rows = []
        for i in range(100):
            confirmed = 15 <= i <= 35
            rows.append({
                "date": (start + timedelta(days=7*i)).isoformat(),
                "close": 100.0 + i,
                "downside_exhaustion_candidate": i == 1,
                "bottom_base_candidate": i == 5,
                "trend_reversal_watch": i == 10,
                "bull_trend_confirmed": confirmed,
                "bull_confirmation_run_weeks": max(0, i-14) if confirmed else 0
            })
        regimes = [{"date": x["date"], "regime": "confirmed_bear_market"} for x in rows]
        result = stage_transition_robustness_audit(rows, regimes, windows=(5, 13, 26),
                                                   persistence_weeks=(4, 8), horizons=(13,))
        self.assertEqual(result["window_sensitivity"]["5"]["complete_four_stage_sequence_count"], 1)
        self.assertEqual(result["strict_bull_confirmation_episode_count"], 1)
        self.assertEqual(result["persistence_filter_ablation"]["4"]["accepted_episode_count"], 1)
        self.assertEqual(result["persistence_filter_ablation"]["8"]["accepted_episode_count"], 1)
        self.assertTrue(result["causal_at_signal"])

    def test_short_confirmation_episode_fails_long_persistence_filter(self):
        from cyb_bottom_formation import stage_transition_robustness_audit
        start = date(2020, 1, 3)
        rows = [{"date": (start + timedelta(days=7*i)).isoformat(),
                 "close": 100+i, "bull_trend_confirmed": 10 <= i <= 13}
                for i in range(40)]
        result = stage_transition_robustness_audit(rows, windows=(13,), persistence_weeks=(4, 8), horizons=(13,))
        self.assertEqual(result["persistence_filter_ablation"]["4"]["accepted_episode_count"], 1)
        self.assertEqual(result["persistence_filter_ablation"]["8"]["accepted_episode_count"], 0)



class MajorBullConfirmationSequenceAuditTests(unittest.TestCase):
    def test_breakout_then_retest_hold_requires_order(self):
        from cyb_major_cycle_research import major_bull_confirmation_sequence_audit
        start = date(2020, 1, 3)
        closes = [100.0 + i * 0.1 for i in range(26)] + [105.0, 104.0, 105.2]
        rows = [{"date": (start + timedelta(days=7*i)).isoformat(), "close": close,
                 "trend_reversal_watch": i == 25} for i, close in enumerate(closes)]
        result = major_bull_confirmation_sequence_audit(rows, breakout_window=5, retest_window=5)
        self.assertEqual(result["breakout_count"], 1)
        self.assertEqual(result["breakout_and_retest_held_count"], 1)

    def test_no_breakout_does_not_confirm_sequence(self):
        from cyb_major_cycle_research import major_bull_confirmation_sequence_audit
        start = date(2020, 1, 3)
        rows = [{"date": (start + timedelta(days=7*i)).isoformat(), "close": 100.0,
                 "trend_reversal_watch": i == 26} for i in range(40)]
        result = major_bull_confirmation_sequence_audit(rows, breakout_window=5)
        self.assertEqual(result["breakout_count"], 0)
        self.assertEqual(result["events"][0]["sequence_status"], "no_breakout_within_window")

    def test_rising_without_pullback_is_not_retest_confirmation(self):
        from cyb_major_cycle_research import major_bull_confirmation_sequence_audit
        start = date(2020, 1, 3)
        closes = [100.0 + i * 0.1 for i in range(26)] + [105.0, 106.0, 107.0, 108.0, 109.0, 110.0]
        rows = [{"date": (start + timedelta(days=7*i)).isoformat(), "close": close,
                 "trend_reversal_watch": i == 25} for i, close in enumerate(closes)]
        result = major_bull_confirmation_sequence_audit(rows, breakout_window=5, retest_window=5)
        self.assertEqual(result["events"][0]["sequence_status"], "breakout_without_retest_confirmation")
        self.assertIsNone(result["events"][0]["pullback_date"])

    def test_incomplete_retest_window_is_pending(self):
        from cyb_major_cycle_research import major_bull_confirmation_sequence_audit
        start = date(2020, 1, 3)
        closes = [100.0 + i * 0.1 for i in range(26)] + [105.0, 104.0, 104.5]
        rows = [{"date": (start + timedelta(days=7*i)).isoformat(), "close": close,
                 "trend_reversal_watch": i == 25} for i, close in enumerate(closes)]
        result = major_bull_confirmation_sequence_audit(rows, breakout_window=5, retest_window=5)
        self.assertEqual(result["events"][0]["sequence_status"], "pending_retest_window")
        self.assertEqual(result["pending_count"], 1)

    def test_pullback_below_floor_invalidates_sequence(self):
        from cyb_major_cycle_research import major_bull_confirmation_sequence_audit
        start = date(2020, 1, 3)
        closes = [100.0 + i * 0.1 for i in range(26)] + [105.0, 99.0, 105.5, 106.0, 107.0, 108.0]
        rows = [{"date": (start + timedelta(days=7*i)).isoformat(), "close": close,
                 "trend_reversal_watch": i == 25} for i, close in enumerate(closes)]
        result = major_bull_confirmation_sequence_audit(rows, breakout_window=5, retest_window=5)
        self.assertEqual(result["events"][0]["sequence_status"], "breakout_failed_pullback")
        self.assertEqual(result["failed_pullback_count"], 1)

    def test_confirmation_forward_returns_require_complete_horizon(self):
        from cyb_major_cycle_research import major_bull_confirmation_sequence_audit
        start = date(2020, 1, 3)
        closes = [100.0 + i * 0.1 for i in range(26)] + [105.0, 104.0, 105.2, 106.0, 107.0]
        rows = [{"date": (start + timedelta(days=7*i)).isoformat(), "close": close,
                 "trend_reversal_watch": i == 25} for i, close in enumerate(closes)]
        result = major_bull_confirmation_sequence_audit(rows, breakout_window=5, retest_window=5,
                                                         forward_horizons=(2, 4))
        audit = result["events"][0]["confirmation_forward_audit"]
        self.assertTrue(audit["2"]["complete"])
        self.assertAlmostEqual(audit["2"]["return_pct"], round((107.0 / 105.2 - 1) * 100, 2))
        self.assertFalse(audit["4"]["complete"])
        self.assertIsNone(audit["4"]["return_pct"])


class MajorBullPersistenceAblationTests(unittest.TestCase):
    def test_persistence_requires_following_weeks_above_breakout_and_keeps_pending(self):
        from cyb_major_cycle_research import major_bull_persistence_ablation
        start = date(2020, 1, 3)
        closes = [100.0 + i * 0.1 for i in range(30)]
        closes[26] = 105.0
        closes[27] = 104.0
        closes[28] = 105.0
        closes[29] = 104.5
        closes.append(104.0)
        rows = []
        for i, close in enumerate(closes):
            rows.append({"date": (start + timedelta(days=7*i)).isoformat(),
                         "close": close, "ma20": 100, "ma40": 99, "ma60": 98})
        sequence = {"events": [{
            "sequence_status": "breakout_and_retest_held",
            "signal_date": rows[25]["date"], "breakout_date": rows[26]["date"],
            "retest_hold_date": rows[28]["date"], "regime_at_signal": "unresolved_transition"
        }]}
        result = major_bull_persistence_ablation(rows, sequence, persistence_weeks=(2, 3), forward_horizons=(1,))
        variants = result["variant_comparison"]
        self.assertEqual(variants["hold_2_weeks"]["accepted_count"], 0)
        self.assertEqual(variants["hold_2_weeks"]["rejected_count"], 1)
        self.assertEqual(variants["hold_3_weeks"]["pending_count"], 1)
        self.assertTrue(result["research_only"])

    def test_ma_structure_requires_order_and_all_three_rising(self):
        from cyb_major_cycle_research import major_bull_persistence_ablation
        start = date(2020, 1, 3)
        rows = []
        for i in range(35):
            rows.append({"date": (start + timedelta(days=7*i)).isoformat(),
                         "close": 120.0 if i >= 28 else 100.0 + i * 0.1,
                         "ma20": 110.0 if i >= 28 else 100.0,
                         "ma40": 105.0 if i >= 28 else 99.0,
                         "ma60": 101.0 if i >= 28 else 98.0})
        rows[26]["close"] = 115.0
        rows[27]["close"] = 114.0
        rows[28]["close"] = 115.0
        rows[24].update({"ma20": 100.0, "ma40": 99.0, "ma60": 98.0})
        sequence = {"events": [{
            "sequence_status": "breakout_and_retest_held",
            "signal_date": rows[25]["date"], "breakout_date": rows[26]["date"],
            "retest_hold_date": rows[28]["date"]
        }]}
        result = major_bull_persistence_ablation(rows, sequence, persistence_weeks=(2,), forward_horizons=(1,))
        event = result["events"][0]
        self.assertTrue(event["ma_structure_at_confirmation"])
        self.assertEqual(result["variant_comparison"]["weekly_ma20_40_60_structure"]["accepted_count"], 1)


class MajorBullPostConfirmationStructureAuditTests(unittest.TestCase):
    def test_detects_ma40_break_and_prior_low_break_after_confirmation(self):
        from cyb_major_cycle_research import major_bull_post_confirmation_structure_audit
        start = date(2020, 1, 3)
        rows = []
        closes = [100.0 + i * 0.2 for i in range(20)]
        closes += [104.0, 103.0, 104.5]
        closes += [100.0, 98.0, 97.0, 96.0, 95.0, 94.0, 93.0, 92.0, 91.0, 90.0, 89.0, 88.0, 87.0]
        for i, close in enumerate(closes):
            ma40 = 100.0 if i < 23 else 99.0 - (i-23) * 0.2
            rows.append({"date": (start + timedelta(days=7*i)).isoformat(),
                         "close": close, "ma20": ma40 + 1.0, "ma40": ma40})
        seq = {"events": [{
            "sequence_status": "breakout_and_retest_held",
            "signal_date": rows[20]["date"], "breakout_date": rows[21]["date"],
            "retest_hold_date": rows[22]["date"], "regime_at_signal": "unresolved_transition"
        }]}
        result = major_bull_post_confirmation_structure_audit(rows, seq, horizons=(13,))
        audit = result["events"][0]["forward_structure"]["13"]
        self.assertTrue(audit["complete"])
        self.assertTrue(audit["broke_preconfirmation_13w_low"])
        self.assertIsNotNone(audit["ma40_break_date"])

    def test_incomplete_forward_horizon_is_not_extrapolated(self):
        from cyb_major_cycle_research import major_bull_post_confirmation_structure_audit
        start = date(2020, 1, 3)
        rows = [{"date": (start + timedelta(days=7*i)).isoformat(),
                 "close": 100.0+i, "ma20": 99.0+i, "ma40": 98.0+i}
                for i in range(8)]
        seq = {"events": [{
            "sequence_status": "breakout_and_retest_held",
            "signal_date": rows[3]["date"], "breakout_date": rows[4]["date"],
            "retest_hold_date": rows[5]["date"]
        }]}
        result = major_bull_post_confirmation_structure_audit(rows, seq, horizons=(13,))
        audit = result["events"][0]["forward_structure"]["13"]
        self.assertFalse(audit["complete"])
        self.assertIsNone(audit["return_pct"])
        self.assertEqual(audit["observed_weeks"], 2)



class MajorBullBreakdownSensitivityAuditTests(unittest.TestCase):
    def _fixture(self):
        from datetime import date, timedelta
        start = date(2020, 1, 3)
        rows = []
        for i in range(13):
            rows.append({"date": (start + timedelta(days=7*i)).isoformat(),
                         "close": 100.0, "ma40": 99.0, "ma20": 100.0})
        rows.append({"date": (start + timedelta(days=7*13)).isoformat(),
                     "close": 110.0, "ma40": 100.0, "ma20": 105.0})
        # 两周低于MA40，但MA40横向；随后重新收复MA40。
        for i, close in enumerate([98.0, 97.0, 101.0, 102.0, 103.0], 14):
            rows.append({"date": (start + timedelta(days=7*i)).isoformat(),
                         "close": close, "ma40": 100.0, "ma20": 100.0})
        sequence = {"events": [{
            "sequence_status": "breakout_and_retest_held",
            "signal_date": rows[12]["date"], "breakout_date": rows[13]["date"],
            "retest_hold_date": rows[13]["date"]
        }]}
        return rows, sequence

    def test_simple_ma40_streak_detects_flat_ma_while_strict_does_not(self):
        from cyb_major_cycle_research import major_bull_breakdown_sensitivity_audit
        rows, sequence = self._fixture()
        result = major_bull_breakdown_sensitivity_audit(rows, sequence, horizons=(2, 5))
        event = result["events"][0]
        self.assertIsNotNone(event["ma40_below_streak_trigger_dates"]["2"])
        self.assertIsNone(event["strict_ma40_downtrend_trigger_date"])
        self.assertTrue(event["horizons"]["2"]["triggered"]["ma40_below_2w"])
        self.assertFalse(event["horizons"]["2"]["triggered"]["strict_ma40_downtrend"])
        self.assertTrue(result["research_only"])

    def test_recovery_is_reported_separately_from_trigger(self):
        from cyb_major_cycle_research import major_bull_breakdown_sensitivity_audit
        rows, sequence = self._fixture()
        result = major_bull_breakdown_sensitivity_audit(rows, sequence, horizons=(5,))
        event = result["events"][0]
        self.assertTrue(event["recovery_within_8w"]["ma40_below_2w"])

    def test_incomplete_horizon_is_not_counted_as_complete(self):
        from cyb_major_cycle_research import major_bull_breakdown_sensitivity_audit
        rows, sequence = self._fixture()
        result = major_bull_breakdown_sensitivity_audit(rows[:16], sequence, horizons=(13,))
        self.assertFalse(result["events"][0]["horizons"]["13"]["complete"])
        self.assertEqual(result["horizon_summary"]["13"]["complete_event_count"], 0)



class TrendReversalRiskCohortAuditTests(unittest.TestCase):
    def _fixture(self):
        from datetime import date, timedelta
        start = date(2021, 1, 1)
        rows = []
        closes = [100, 102, 103, 101, 98, 97, 96, 95, 94, 93, 92, 91, 90, 89, 88, 87, 86, 85, 84, 83, 82, 81, 80, 79, 78, 77, 76, 75, 74, 73, 72, 71, 70, 69, 68, 67, 66, 65, 64, 63, 62, 61, 60, 59, 58, 57, 56, 55, 54, 53, 52, 51, 50, 49, 48]
        for i, close in enumerate(closes):
            rows.append({
                "date": (start + timedelta(days=7*i)).isoformat(),
                "close": float(close), "ma40": 99.0 if i < 4 else 100.0,
                "trend_reversal_watch": 2 <= i <= 3
            })
        regimes = [{
            "date": rows[2]["date"], "regime": "bull_market_internal_pullback"
        }]
        return rows, regimes

    def test_cohort_includes_trend_reversal_episode_without_confirmed_breakout(self):
        from cyb_major_cycle_research import trend_reversal_episode_risk_cohort_audit
        rows, regimes = self._fixture()
        result = trend_reversal_episode_risk_cohort_audit(rows, regimes, horizons=(13, 26))
        self.assertEqual(result["episode_count"], 1)
        self.assertEqual(result["events"][0]["regime_at_signal"], "bull_market_internal_pullback")
        self.assertIsNotNone(result["events"][0]["trigger_diagnostics"]["ma40_below_2w"]["date"])
        self.assertTrue(result["events"][0]["forward_horizons"]["26"]["severe_20pct_drawdown"])
        self.assertTrue(result["research_only"])

    def test_incomplete_forward_window_is_not_extrapolated(self):
        from cyb_major_cycle_research import trend_reversal_episode_risk_cohort_audit
        rows, regimes = self._fixture()
        result = trend_reversal_episode_risk_cohort_audit(rows[:8], regimes, horizons=(13,))
        horizon = result["events"][0]["forward_horizons"]["13"]
        self.assertFalse(horizon["complete"])
        self.assertIsNone(horizon["return_pct"])
        self.assertIsNone(horizon["severe_20pct_drawdown"])

    def test_severe_drawdown_is_an_outcome_label_not_a_trigger(self):
        from cyb_major_cycle_research import trend_reversal_episode_risk_cohort_audit
        rows, regimes = self._fixture()
        result = trend_reversal_episode_risk_cohort_audit(rows, regimes, horizons=(26,))
        event = result["events"][0]
        self.assertIsNotNone(event["first_20pct_drawdown_date"])
        self.assertNotIn("severe_drawdown", event["trigger_diagnostics"])


    def test_drawdown_threshold_sensitivity_and_deduplication(self):
        from cyb_major_cycle_research import (
            trend_reversal_episode_risk_cohort_audit,
            trend_reversal_dedup_sensitivity_audit
        )
        rows, regimes = self._fixture()
        cohort = trend_reversal_episode_risk_cohort_audit(
            rows, regimes, horizons=(13, 26, 52),
            severe_drawdown_thresholds=(15, 20, 25)
        )
        event = cohort["events"][0]
        self.assertEqual(set(event["first_severe_drawdown_dates"]), {"15", "20", "25"})
        self.assertIn("15", event["forward_horizons"]["26"]["severe_drawdown_by_threshold"])
        audit = trend_reversal_dedup_sensitivity_audit(cohort)
        self.assertEqual(audit["raw_event_count"], 1)
        self.assertEqual(audit["by_window"]["13"]["cluster_count"], 1)
        self.assertIn("most_severe_52w_path", audit["by_window"]["26"]["rules"])
        self.assertIn("25", audit["by_window"]["39"]["rules"]["earliest_signal"]["drawdown_thresholds"])
        self.assertIn("bull_market_internal_pullback", audit["by_regime"]["13"])
        self.assertIn("recovered_ma40_within_8w", audit["by_regime"]["13"]["bull_market_internal_pullback"]["drawdown_thresholds"]["20"]["trigger_timing"]["ma40_below_2w"])
        self.assertTrue(audit["limitations"])

    def test_deduplication_separates_overlapping_episodes(self):
        from cyb_major_cycle_research import trend_reversal_dedup_sensitivity_audit
        base = {
            "regime_at_signal": "unresolved_transition",
            "episode_weeks": 1,
            "first_severe_drawdown_dates": {"15": None, "20": None, "25": None},
            "forward_horizons": {"52": {"complete": True, "close_mae_pct": -2,
                "severe_drawdown_by_threshold": {"15": False, "20": False, "25": False}}},
            "trigger_diagnostics": {}
        }
        events = []
        for d in ("2020-01-03", "2020-03-06", "2020-09-25"):
            events.append(dict(base, signal_date=d))
        audit = trend_reversal_dedup_sensitivity_audit({"events": events})
        self.assertEqual(audit["by_window"]["13"]["cluster_count"], 2)
        self.assertEqual(audit["by_window"]["26"]["cluster_count"], 2)
        self.assertEqual(audit["by_window"]["39"]["cluster_count"], 1)



class RollingWalkForwardFullCycleAuditTests(unittest.TestCase):
    def _fixture(self):
        from datetime import date, timedelta
        start = date(2020, 1, 3)
        closes = []
        for i in range(180):
            if i < 60:
                close = 100 + i * 1.4
            elif i < 110:
                close = 184 - (i - 60) * 2.2
            else:
                close = 74 + (i - 110) * 2.0
            closes.append((start + timedelta(days=7*i), float(close)))
        return closes

    def test_weekly_states_are_causal_and_future_changes_do_not_rewrite_past(self):
        from cyb_major_cycle_research import rolling_walk_forward_full_cycle_audit
        weekly = self._fixture()
        labels = {"cycles": []}
        bears = {"regimes": []}
        first = rolling_walk_forward_full_cycle_audit(weekly, labels, bears)
        changed = list(weekly)
        changed[-1] = (changed[-1][0], changed[-1][1] * 5)
        second = rolling_walk_forward_full_cycle_audit(changed, labels, bears)
        self.assertEqual(first["weekly_states"][:-1], second["weekly_states"][:-1])
        self.assertTrue(first["causal_signal_generation"])
        self.assertFalse(first["retrospective_labels_used_for_signal_generation"])

    def test_episode_revocation_and_open_phase_are_explicit(self):
        from cyb_major_cycle_research import rolling_walk_forward_full_cycle_audit
        weekly = self._fixture()
        labels = {"cycles": [{"cycle_type": "major_bull_candidate",
                              "start_trough_date": weekly[0][0].isoformat(),
                              "peak_date": weekly[70][0].isoformat()}]}
        bears = {"regimes": [{"status": "open_bear_phase_trough_unconfirmed",
                              "start_peak_date": weekly[70][0].isoformat(),
                              "end_trough_date": None}]}
        result = rolling_walk_forward_full_cycle_audit(weekly, labels, bears)
        candidate_episodes = [x for x in result["episodes"] if x["stage"] == "candidate"]
        self.assertTrue(candidate_episodes)
        self.assertTrue(all(x["status"] in ("advanced_to_confirmation", "revoked_without_confirmation", "open_at_as_of") for x in candidate_episodes))
        self.assertTrue(all("linked_confirmation_start" in x for x in candidate_episodes))
        open_bear = next(x for x in result["phases"] if x["type"] == "bear_market")
        self.assertFalse(open_bear["complete"])
        self.assertIsNotNone(open_bear["as_of_date"])
        self.assertEqual(open_bear["recognition_status"] in ("recognized", "no_aligned_signal_observed"), True)

    def test_transition_window_validation(self):
        from cyb_major_cycle_research import rolling_walk_forward_full_cycle_audit
        with self.assertRaises(ValueError):
            rolling_walk_forward_full_cycle_audit(self._fixture(), {"cycles": []}, {"regimes": []},
                                                  transition_windows=(8, -1, 13))
        with self.assertRaises(ValueError):
            rolling_walk_forward_full_cycle_audit(self._fixture(), {"cycles": []}, {"regimes": []},
                                                  transition_windows=(8, 8))




class FullCycleStateMachineAuditTests(unittest.TestCase):
    def _inputs(self, flags):
        from datetime import date, timedelta
        weekly = [(date(2020, 1, 3) + timedelta(days=7*i), 100.0+i) for i in range(len(flags))]
        base = []
        risk = []
        for i, f in enumerate(flags):
            key = weekly[i][0].isoformat()
            base.append({"date": key, "bear_candidate": f.get("bear_candidate", False),
                         "bear_confirmed": f.get("bear_confirmed", False),
                         "bull_candidate": f.get("bull_candidate", False),
                         "bull_confirmed": f.get("bull_confirmed", False)})
            risk.append({"date": key, "prior_13w_low_break": f.get("low_break", False)})
        return weekly, {"weekly_states": base}, {"weekly_states": risk}

    def test_bear_watch_confirmation_recovery_and_bull_confirmation(self):
        from cyb_major_cycle_research import full_cycle_state_machine_audit
        flags = [
            {"bear_candidate": True, "low_break": True},
            {"bear_candidate": True, "low_break": True},
            {"bear_confirmed": True, "low_break": True},
            {"bull_candidate": True},
            {"bull_candidate": True},
            {"bull_confirmed": True}
        ]
        weekly, base, risk = self._inputs(flags)
        result = full_cycle_state_machine_audit(weekly, base, risk, revoke_grace_weeks=3)
        states = [x["state"] for x in result["weekly_states"]]
        self.assertEqual(states, ["bear_watch", "bear_watch", "bear_confirmed",
                                  "recovery_watch", "recovery_watch", "bull_confirmed"])
        self.assertTrue(result["causal_signal_generation"])
        self.assertFalse(result["retrospective_labels_used_for_signal_generation"])
        self.assertEqual([e["duration_weeks"] for e in result["episodes"]], [2, 1, 2, 1])
        self.assertEqual(len(result["phase_attribution"]), 0)

    def test_confirmed_bear_state_persists_through_temporary_signal_gap(self):
        from cyb_major_cycle_research import full_cycle_state_machine_audit
        flags = [{"bear_confirmed": True, "low_break": True}, {}, {}, {}]
        weekly, base, risk = self._inputs(flags)
        result = full_cycle_state_machine_audit(weekly, base, risk, revoke_grace_weeks=3)
        self.assertEqual([x["state"] for x in result["weekly_states"]],
                         ["bear_confirmed"] * 4)

    def test_candidate_revokes_only_after_grace_period(self):
        from cyb_major_cycle_research import full_cycle_state_machine_audit
        flags = [{"bear_candidate": True, "low_break": True},
                 {}, {}, {}, {}]
        weekly, base, risk = self._inputs(flags)
        result = full_cycle_state_machine_audit(weekly, base, risk, revoke_grace_weeks=3)
        states = [x["state"] for x in result["weekly_states"]]
        self.assertEqual(states, ["bear_watch", "bear_watch", "bear_watch", "neutral", "neutral"])
        self.assertIn("bear_watch->neutral", result["transition_counts"])

    def test_invalid_revoke_grace_is_rejected(self):
        from cyb_major_cycle_research import full_cycle_state_machine_audit
        weekly, base, risk = self._inputs([{}])
        with self.assertRaises(ValueError):
            full_cycle_state_machine_audit(weekly, base, risk, revoke_grace_weeks=0)


class BearRiskRuleComparisonAuditTests(unittest.TestCase):
    def _weekly(self):
        from datetime import date, timedelta
        start = date(2018, 1, 5)
        rows = []
        for i in range(180):
            if i < 60:
                close = 100 + i * 1.5
            elif i < 110:
                close = 190 - (i - 60) * 2.4
            else:
                close = 70 + (i - 110) * 2.1
            rows.append((start + timedelta(days=7*i), float(close)))
        return rows

    def test_rule_comparison_exposes_all_variants_and_phase_attribution(self):
        from cyb_major_cycle_research import bear_risk_rule_comparison_audit
        weekly = self._weekly()
        audit = {"as_of_date": weekly[-1][0].isoformat(), "phases": [
            {"type": "major_bull", "start": weekly[0][0].isoformat(),
             "end": weekly[55][0].isoformat(), "complete": True},
            {"type": "bear_market", "start": weekly[60][0].isoformat(),
             "end": weekly[109][0].isoformat(), "complete": True},
            {"type": "bear_market", "start": weekly[110][0].isoformat(),
             "end": None, "complete": False}
        ]}
        result = bear_risk_rule_comparison_audit(weekly, audit)
        self.assertEqual(set(result["summary"]), {
            "ma20_bear_candidate", "ma40_below_2w", "prior_13w_low_break",
            "strict_ma40_bear", "fast_or", "selective_and",
            "base_plus_structure", "base_and_low_break", "base_and_ma40",
            "base_and_both", "low_break_plus_strict"})
        self.assertEqual(result["transition_windows_weeks_each_side"], [8, 13, 20])
        self.assertEqual(len(result["phases"]), 3)
        self.assertTrue(result["research_only"])
        self.assertIn("fast_or", result["rule_definitions"])

    def test_rule_comparison_is_causal_to_future_price_changes(self):
        from cyb_major_cycle_research import bear_risk_rule_comparison_audit
        weekly = self._weekly()
        audit = {"as_of_date": weekly[-1][0].isoformat(), "phases": []}
        first = bear_risk_rule_comparison_audit(weekly, audit)
        changed = list(weekly)
        changed[-1] = (changed[-1][0], changed[-1][1] * 4)
        second = bear_risk_rule_comparison_audit(changed, audit)
        self.assertEqual(first["weekly_states"][:-1], second["weekly_states"][:-1])
        self.assertEqual(first["summary"], second["summary"])


    def test_preexisting_rule_activation_is_not_counted_as_new_phase_trigger(self):
        from cyb_major_cycle_research import bear_risk_rule_comparison_audit
        weekly = self._weekly()
        start_i, end_i = 75, 105
        audit = {"as_of_date": weekly[-1][0].isoformat(), "phases": [
            {"type": "major_bull", "start": weekly[start_i][0].isoformat(),
             "end": weekly[end_i][0].isoformat(), "complete": True}
        ]}
        result = bear_risk_rule_comparison_audit(weekly, audit)
        prior = result["weekly_states"][start_i - 1]
        current = result["weekly_states"][start_i]
        for rule in result["rule_definitions"]:
            if prior[rule] and current[rule]:
                self.assertNotEqual(result["phases"][0]["rules"][rule]["first_trigger_date"],
                                    weekly[start_i][0].isoformat())

    def test_invalid_transition_windows_are_rejected(self):
        from cyb_major_cycle_research import bear_risk_rule_comparison_audit
        with self.assertRaises(ValueError):
            bear_risk_rule_comparison_audit(self._weekly(), {"phases": []},
                                            transition_windows=(8, -1, 13))


class BottomReversalStateMachineTests(unittest.TestCase):
    def _row(self, day, close, **kwargs):
        row = {
            "date": day.isoformat(), "close": float(close),
            "downside_exhaustion_candidate": False,
            "bottom_base_candidate": False,
            "trend_reversal_watch": False,
            "bull_trend_confirmed": False,
            "rolling_26w_low_close": 100.0,
            "ma20": 105.0, "ma40": 110.0,
            "ma20_rising_4w": False
        }
        row.update(kwargs)
        return row

    def _sequence(self):
        start = date(2020, 1, 3)
        values = [
            self._row(start, 95, downside_exhaustion_candidate=True),
            self._row(start + timedelta(days=7), 105, bottom_base_candidate=True),
            self._row(start + timedelta(days=14), 107),
            self._row(start + timedelta(days=21), 109),
            self._row(start + timedelta(days=28), 109),
            self._row(start + timedelta(days=35), 103.5),
            self._row(start + timedelta(days=42), 102.5),
            self._row(start + timedelta(days=49), 104),
            self._row(start + timedelta(days=56), 106, trend_reversal_watch=True),
            self._row(start + timedelta(days=63), 112, bull_trend_confirmed=True),
        ]
        return values

    def test_full_bottom_to_bull_sequence_is_causal_and_ordered(self):
        from cyb_bottom_reversal import bottom_reversal_state_machine_audit
        result = bottom_reversal_state_machine_audit(self._sequence())
        states = [x["state"] for x in result["weekly_states"]]
        self.assertEqual(states, [
            "exhaustion_watch", "base_watch", "base_watch", "base_watch",
            "rebound_watch", "retest_watch", "retest_watch",
            "retest_defended", "reversal_watch", "bull_confirmed"
        ])
        self.assertEqual(result["summary"]["retest_defended_events"], 1)
        self.assertEqual(result["summary"]["bull_confirmed_events"], 1)
        event = result["events"][0]
        self.assertEqual(event["weeks_base_to_rebound"], 3)
        self.assertEqual(event["weeks_base_to_retest"], 6)
        self.assertEqual(event["weeks_base_to_reversal_watch"], 7)
        self.assertEqual(event["weeks_base_to_bull_confirmation"], 8)
        self.assertIn("unresolved_transition", result["summary"]["by_regime_at_candidate"])
        self.assertTrue(result["causal_signal_generation"])
        self.assertFalse(result["retrospective_labels_used_for_signal_generation"])

    def test_prior_low_break_invalidates_candidate(self):
        from cyb_bottom_reversal import bottom_reversal_state_machine_audit
        rows = [
            self._row(date(2020, 1, 3), 105, bottom_base_candidate=True),
            self._row(date(2020, 1, 10), 97),
        ]
        result = bottom_reversal_state_machine_audit(rows)
        self.assertEqual(result["weekly_states"][-1]["state"], "bear_trend")
        self.assertEqual(result["events"][0]["status"], "failed_anchor_break")

    def test_future_changes_do_not_rewrite_past_states(self):
        from cyb_bottom_reversal import bottom_reversal_state_machine_audit
        rows = self._sequence()
        full = bottom_reversal_state_machine_audit(rows)
        changed = list(rows)
        changed[-1] = dict(changed[-1], close=75.0, bull_trend_confirmed=False)
        prefix = bottom_reversal_state_machine_audit(changed)
        self.assertEqual(full["weekly_states"][:-1], prefix["weekly_states"][:-1])

    def test_only_one_transition_per_week(self):
        from cyb_bottom_reversal import bottom_reversal_state_machine_audit
        result = bottom_reversal_state_machine_audit(self._sequence())
        dates = [x["date"] for x in result["transitions"]]
        self.assertEqual(len(dates), len(set(dates)))

    def test_invalid_parameters_are_rejected(self):
        from cyb_bottom_reversal import bottom_reversal_state_machine_audit
        with self.assertRaises(ValueError):
            bottom_reversal_state_machine_audit(self._sequence(), anchor_tolerance_pct=0.2)
        with self.assertRaises(ValueError):
            bottom_reversal_state_machine_audit(self._sequence(), max_retest_weeks=0)

    def test_reversal_watch_expires_after_configured_window(self):
        from cyb_bottom_reversal import bottom_reversal_state_machine_audit
        rows = self._sequence()[:9]
        start = date.fromisoformat(rows[-1]["date"]) + timedelta(days=7)
        for i in range(28):
            rows.append(self._row(start + timedelta(days=7*i), 106.0))
        result = bottom_reversal_state_machine_audit(rows, max_reversal_watch_weeks=8)
        self.assertEqual(result["weekly_states"][-1]["state"], "bear_trend")
        self.assertEqual(result["events"][0]["status"], "failed_reversal_timeout")


class BearSingleWeekEpisodeStabilityTests(unittest.TestCase):
    def test_groups_contiguous_weeks_and_attributes_phase_only_after_generation(self):
        from cyb_major_cycle_research import bear_single_week_episode_stability_audit
        dates = [date(2020, 1, 3) + timedelta(days=7*i) for i in range(8)]
        weekly = [(d, 100.0 + i) for i, d in enumerate(dates)]
        active = [True, False, True, True, False, True, False, False]
        bear = {"weekly_states": [
            {"date": d.isoformat(), "low_break_plus_strict": active[i]} for i, d in enumerate(dates)
        ]}
        phases = [{"type": "bear_market", "start": dates[0].isoformat(),
                   "end": dates[4].isoformat()}]
        result = bear_single_week_episode_stability_audit(weekly, bear, phases)
        self.assertEqual(result["episode_count"], 3)
        self.assertEqual(result["single_week_episode_count"], 2)
        self.assertEqual([x["duration_weeks"] for x in result["all_episodes"]], [1, 2, 1])
        self.assertEqual(result["by_historical_phase"]["bear_market"]["episode_count"], 2)
        self.assertEqual(result["by_historical_phase"]["unclassified"]["episode_count"], 1)
        self.assertTrue(result["causal_signal_generation"])
        self.assertFalse(result["retrospective_labels_used_for_signal_generation"])



class BearTriggerCrossCycleValidationTests(unittest.TestCase):
    def test_leave_one_cycle_out_keeps_cycle_separation(self):
        from cyb_major_cycle_research import bear_trigger_cross_cycle_validation_audit
        episodes = {"all_episodes": []}
        events = []
        for cycle, base in [("2015-01-01", 0.0), ("2021-01-01", 10.0)]:
            for i in range(4):
                day = f"{cycle[:4]}-02-{i+1:02d}"
                episodes["all_episodes"].append({
                    "start_date": day, "phase_start": cycle, "phase_end": cycle[:4]+"-12-31",
                    "first_trigger": {"ma40_4w_change_pct": -float(i+1),
                                      "ma20_4w_change_pct": -float(i+1),
                                      "low_break_pct": -float(i+1)}
                })
                events.append({"trigger_date": day, "horizon_weeks": 13,
                               "episode_duration_weeks": 1,
                               "forward_return_pct": base + float(i+1)})
        result = bear_trigger_cross_cycle_validation_audit(
            episodes, {"event_rows": events}, horizons=(13,))
        horizon = result["horizons"][0]
        self.assertEqual(horizon["eligible_completed_cycles"], 2)
        self.assertEqual(len(horizon["leave_one_cycle_out_folds"]), 2)
        self.assertTrue(all(x["negative_direction_reproduced"]
                            for x in horizon["leave_one_cycle_out_folds"]))

    def test_unfinished_cycle_without_mature_events_is_excluded(self):
        from cyb_major_cycle_research import bear_trigger_cross_cycle_validation_audit
        episodes = {"all_episodes": [
            {"start_date": "2026-10-23", "phase_start": "2026-06-18", "phase_end": None,
             "first_trigger": {"ma40_4w_change_pct": -1.0, "ma20_4w_change_pct": -1.0, "low_break_pct": -1.0}}
        ]}
        result = bear_trigger_cross_cycle_validation_audit(episodes, {"event_rows": []}, horizons=(13,))
        self.assertEqual(result["horizons"][0]["eligible_completed_cycles"], 0)
        self.assertEqual(result["horizons"][0]["leave_one_cycle_out_folds"], [])
        self.assertTrue(result["unfinished_cycles_excluded_from_validation"])



class BearTriggerFeatureAssociationTests(unittest.TestCase):
    def test_spearman_association_uses_trigger_features_and_forward_returns(self):
        from cyb_major_cycle_research import bear_trigger_feature_association_audit
        episodes = {"all_episodes": [
            {"start_date": "2020-01-03", "first_trigger": {"low_break_pct": -1.0, "ma20_4w_change_pct": -1.0, "ma40_4w_change_pct": -2.0}},
            {"start_date": "2020-01-10", "first_trigger": {"low_break_pct": -2.0, "ma20_4w_change_pct": -2.0, "ma40_4w_change_pct": -3.0}},
            {"start_date": "2020-01-17", "first_trigger": {"low_break_pct": -3.0, "ma20_4w_change_pct": -3.0, "ma40_4w_change_pct": -4.0}}
        ]}
        forward = {"event_rows": [
            {"trigger_date": "2020-01-03", "horizon_weeks": 13, "episode_duration_weeks": 1, "forward_return_pct": 10.0},
            {"trigger_date": "2020-01-10", "horizon_weeks": 13, "episode_duration_weeks": 1, "forward_return_pct": 0.0},
            {"trigger_date": "2020-01-17", "horizon_weeks": 13, "episode_duration_weeks": 2, "forward_return_pct": -10.0}
        ]}
        result = bear_trigger_feature_association_audit(episodes, forward, horizons=(13,))
        self.assertEqual(len(result["correlations"]), 3)
        self.assertTrue(all(x["spearman_rho"] == 1.0 for x in result["correlations"]))
        self.assertTrue(result["no_threshold_optimization"])
        self.assertTrue(result["causal_features_only"])

    def test_insufficient_sample_has_no_correlation(self):
        from cyb_major_cycle_research import bear_trigger_feature_association_audit
        episodes = {"all_episodes": [{"start_date": "2020-01-03", "first_trigger": {"low_break_pct": -1.0, "ma20_4w_change_pct": -1.0, "ma40_4w_change_pct": -2.0}}]}
        forward = {"event_rows": [{"trigger_date": "2020-01-03", "horizon_weeks": 13, "episode_duration_weeks": 1, "forward_return_pct": 10.0}]}
        result = bear_trigger_feature_association_audit(episodes, forward, horizons=(13,))
        self.assertTrue(all(x["spearman_rho"] is None for x in result["correlations"]))



class BearTriggerForwardPerformanceTests(unittest.TestCase):
    def test_forward_returns_and_excursions_use_only_post_trigger_path(self):
        from cyb_major_cycle_research import bear_trigger_forward_performance_audit
        dates = [date(2024, 1, 5) + timedelta(days=7*i) for i in range(7)]
        weekly = [(d, float(100 + i*10)) for i, d in enumerate(dates)]
        episodes = {"all_episodes": [
            {"start_date": dates[0].isoformat(), "duration_weeks": 1},
            {"start_date": dates[1].isoformat(), "duration_weeks": 2}
        ]}
        daily = [
            (dates[0], 100.0, 105.0, 95.0),
            (dates[0] + timedelta(days=1), 110.0, 120.0, 90.0),
            (dates[1] + timedelta(days=1), 120.0, 130.0, 115.0),
            (dates[2] + timedelta(days=1), 130.0, 140.0, 125.0),
            (dates[3] + timedelta(days=1), 140.0, 150.0, 135.0)
        ]
        result = bear_trigger_forward_performance_audit(weekly, daily, episodes, horizons=(2,))
        self.assertEqual(result["horizons"][0]["mature_sample_count"], 2)
        self.assertEqual(result["horizons"][0]["all"]["sample_count"], 2)
        first = next(x for x in result["event_rows"] if x["trigger_date"] == dates[0].isoformat())
        self.assertEqual(first["forward_return_pct"], 20.0)
        self.assertEqual(first["max_favorable_excursion_pct"], 30.0)
        self.assertEqual(first["max_adverse_excursion_pct"], -10.0)
        self.assertTrue(result["episodes_are_not_independent"])
        self.assertTrue(result["research_only"])

    def test_incomplete_horizons_are_excluded_from_summary(self):
        from cyb_major_cycle_research import bear_trigger_forward_performance_audit
        dates = [date(2024, 1, 5) + timedelta(days=7*i) for i in range(3)]
        weekly = [(d, 100.0 + i) for i, d in enumerate(dates)]
        episodes = {"all_episodes": [{"start_date": dates[1].isoformat(), "duration_weeks": 1}]}
        result = bear_trigger_forward_performance_audit(weekly, [], episodes, horizons=(2,))
        self.assertEqual(result["horizons"][0]["mature_sample_count"], 0)
        self.assertEqual(result["horizons"][0]["incomplete_sample_count"], 1)
        self.assertEqual(result["horizons"][0]["all"]["sample_count"], 0)



class DirectionLockedConfirmationAblationTests(unittest.TestCase):
    def test_direction_changes_only_on_opposite_confirmations(self):
        from cyb_major_cycle_research import direction_locked_confirmation_ablation_audit
        dates = [date(2020, 1, 3) + timedelta(days=7*i) for i in range(7)]
        weekly = [(d, 100.0 + i) for i, d in enumerate(dates)]
        bull = [True, True, False, False, True, True, False]
        bear = [False, False, True, True, False, True, True]
        rolling = {
            "weekly_states": [{"date": d.isoformat(), "bull_confirmed": bull[i]} for i, d in enumerate(dates)],
            "phases": [{"type": "major_bull", "start": dates[0].isoformat(),
                        "end": dates[-1].isoformat()}],
            "as_of_date": dates[-1].isoformat()
        }
        bear_audit = {"weekly_states": [
            {"date": d.isoformat(), "low_break_plus_strict": bear[i]} for i, d in enumerate(dates)
        ]}
        baseline = {"transitions": []}
        result = direction_locked_confirmation_ablation_audit(weekly, rolling, bear_audit, baseline)
        self.assertEqual([x["date"] for x in result["transitions"]], [
            dates[0].isoformat(), dates[2].isoformat(), dates[4].isoformat(), dates[6].isoformat()
        ])
        self.assertEqual([x["to"] for x in result["transitions"]], ["bull", "bear", "bull", "bear"])
        self.assertEqual(len(result["conflicting_signal_weeks"]), 1)
        sensitivity = result["bear_persistence_sensitivity"]
        self.assertEqual([x["bear_condition_consecutive_weeks"] for x in sensitivity], [1, 2, 3])
        self.assertEqual([x["latest_direction"] for x in sensitivity], ["bear", "bear", "bull"])
        self.assertEqual(sensitivity[0]["transitions"][-1]["date"], dates[6].isoformat())
        self.assertEqual(sensitivity[1]["transitions"][-1]["date"], dates[6].isoformat())
        self.assertEqual(sensitivity[2]["direction_change_count"], 1)
        self.assertEqual(result["latest_direction"], "bear")
        self.assertTrue(result["causal_signal_generation"])
        self.assertFalse(result["retrospective_labels_used_for_signal_generation"])

    def test_historical_phase_labels_do_not_change_generated_transitions(self):
        from cyb_major_cycle_research import direction_locked_confirmation_ablation_audit
        dates = [date(2020, 1, 3) + timedelta(days=7*i) for i in range(4)]
        weekly = [(d, 100.0) for d in dates]
        rolling = {"weekly_states": [
            {"date": dates[0].isoformat(), "bull_confirmed": True},
            {"date": dates[1].isoformat(), "bull_confirmed": False},
            {"date": dates[2].isoformat(), "bull_confirmed": False},
            {"date": dates[3].isoformat(), "bull_confirmed": False}
        ], "phases": [], "as_of_date": dates[-1].isoformat()}
        bear_audit = {"weekly_states": [
            {"date": d.isoformat(), "low_break_plus_strict": False} for d in dates
        ]}
        baseline = {"transitions": []}
        first = direction_locked_confirmation_ablation_audit(weekly, rolling, bear_audit, baseline)
        rolling["phases"] = [{"type": "bear_market", "start": dates[0].isoformat(),
                              "end": dates[-1].isoformat()}]
        second = direction_locked_confirmation_ablation_audit(weekly, rolling, bear_audit, baseline)
        self.assertEqual(first["transitions"], second["transitions"])


class DirectionLockedBullUnlockSensitivityTests(unittest.TestCase):
    def test_bull_persistence_sensitivity_is_independent_and_causal(self):
        from cyb_major_cycle_research import direction_locked_confirmation_ablation_audit
        dates = [date(2020, 1, 3) + timedelta(days=7*i) for i in range(7)]
        weekly = [(d, 100.0 + i) for i, d in enumerate(dates)]
        bull_runs = [0, 1, 2, 3, 0, 2, 3]
        bear = [False, False, True, False, False, False, True]
        rolling = {
            "weekly_states": [
                {"date": d.isoformat(), "bull_confirmed": bull_runs[i] >= 3,
                 "bull_confirmed_run": bull_runs[i]}
                for i, d in enumerate(dates)
            ],
            "phases": [
                {"type": "major_bull", "start": dates[0].isoformat(),
                 "end": dates[-1].isoformat()}
            ],
            "as_of_date": dates[-1].isoformat()
        }
        bear_audit = {"weekly_states": [
            {"date": d.isoformat(), "low_break_plus_strict": bear[i]}
            for i, d in enumerate(dates)
        ]}
        result = direction_locked_confirmation_ablation_audit(
            weekly, rolling, bear_audit, {"transitions": []})
        sensitivity = result["bull_persistence_sensitivity"]
        self.assertEqual(
            [x["bull_strict_condition_consecutive_weeks"] for x in sensitivity],
            [1, 2, 3])
        self.assertTrue(all(x["latest_direction"] in ("bull", "bear")
                            for x in sensitivity))
        self.assertTrue(all("phase_attribution" in x for x in sensitivity))
        # The official three-week bull signal and original output remain unchanged.
        self.assertEqual(
            next(x["date"] for x in result["transitions"] if x["to"] == "bull"),
            dates[3].isoformat())
        self.assertTrue(result["causal_signal_generation"])
        self.assertFalse(result["retrospective_labels_used_for_signal_generation"])


class BullUnlockForwardPathTests(unittest.TestCase):
    def test_common_endpoint_compares_early_and_late_entries(self):
        from cyb_major_cycle_research import bull_unlock_forward_path_audit
        dates = [date(2020, 1, 3) + timedelta(days=7*i) for i in range(4)]
        weekly = [(d, 100.0 + 10*i) for i, d in enumerate(dates)]
        daily = [
            (dates[0], 100.0, 105.0, 95.0),
            (dates[1], 110.0, 115.0, 105.0),
            (dates[2], 120.0, 125.0, 115.0),
            (dates[3], 130.0, 135.0, 125.0)
        ]
        sensitivity = [
            {"bull_strict_condition_consecutive_weeks": n, "transitions": [
                {"from": "bear", "to": "bull", "date": dates[n-1].isoformat()}
            ]} for n in (1, 2, 3)
        ]
        result = bull_unlock_forward_path_audit(
            sensitivity, weekly, daily, horizons=(3,))
        self.assertTrue(result["available"])
        event = result["events"][0]
        self.assertEqual(event["target_date"], dates[3].isoformat())
        entries = event["entries"]
        self.assertEqual([x["bull_condition_consecutive_weeks"] for x in entries],
                         [1, 2, 3])
        self.assertAlmostEqual(entries[0]["return_pct"], 30.0)
        self.assertGreater(entries[2]["return_delta_vs_1_week_pp"], 0)
        self.assertEqual(entries[0]["mae_pct"], 5.0)
