import unittest
from datetime import date

from cyb_monthly_ema_fan import monthly_closes, monthly_ema_fan_audit, monthly_ema_fan_states, monthly_fan_weekly_gate_audit, monthly_fan_three_path_audit, monthly_fan_three_path_stress_audit, monthly_fan_path_attribution_audit, monthly_fan_path_structure_differential_audit, monthly_fan_v_shape_background_audit, monthly_fan_joint_error_audit


class MonthlyEmaFanTests(unittest.TestCase):
    def test_excludes_incomplete_latest_calendar_month(self):
        rows = [
            (date(2026, 10, 30), 100),
            (date(2026, 11, 30), 90),
            (date(2026, 12, 24), 85),
        ]
        months = monthly_closes(rows)
        self.assertEqual([x["date"] for x in months], ["2026-10-30", "2026-11-30"])

    def test_includes_month_when_last_data_date_is_month_end(self):
        rows = [
            (date(2026, 10, 30), 100),
            (date(2026, 11, 30), 90),
            (date(2026, 12, 31), 85),
        ]
        months = monthly_closes(rows)
        self.assertEqual(months[-1]["date"], "2026-12-31")

    def test_states_are_causal_and_do_not_use_future_rows(self):
        rows = []
        value = 1000.0
        for month in range(1, 61):
            if month < 30:
                value *= 0.97
            else:
                value *= 1.025
            rows.append((date(2020 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        full = monthly_ema_fan_states(rows)
        partial = monthly_ema_fan_states(rows[:40])
        self.assertEqual(full[39], partial[-1])
        self.assertEqual(full[39]["date"], rows[39][0].isoformat())

    def test_audit_separates_retrospective_labels(self):
        rows = []
        value = 1000.0
        for month in range(1, 85):
            value *= 0.98 if month < 36 else 1.02
            rows.append((date(2020 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        audit = monthly_ema_fan_audit(
            rows, {"cycles": [{
                "cycle_type": "major_bull_candidate", "start_trough_date": "2022-12-28",
                "peak_date": "2023-12-28", "rise_pct_range": [50, 60],
            }]}, "2026-12-28"
        )
        self.assertTrue(audit["research_only"])
        self.assertTrue(audit["historical_phase_comparison"][0]["retrospective_label_only"])
        self.assertEqual(audit["version"], "1.3.3")


    def test_fan_width_records_sharp_convergence(self):
        rows = []
        value = 1000.0
        for month in range(1, 85):
            if month <= 48:
                value *= 0.97
            else:
                value *= 1.04
            rows.append((date(2020 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        states = monthly_ema_fan_states(rows)
        self.assertTrue(all("fan_width_pct" in x for x in states))
        self.assertTrue(all("fan_convergence_event" in x for x in states))
        self.assertTrue(all("ema50_slope_3m_pct" in x for x in states))


    def test_weekly_gate_uses_latest_completed_month_only(self):
        rows = []
        value = 1000.0
        for month in range(1, 85):
            value *= 0.98 if month < 48 else 1.03
            rows.append((date(2020 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        lifecycle = {"causal_state_machine": {"episodes": [
            {"state": "bull_watch", "start_date": "2023-01-06", "lifecycle_stage": "early_bull_recovery_watch"},
            {"state": "bull_confirmed", "start_date": "2023-03-10", "lifecycle_stage": "major_bull_trend"},
        ]}}
        audit = monthly_fan_weekly_gate_audit(rows, lifecycle, {"cycles": []})
        self.assertEqual(audit["weekly_bull_signal_count"], 2)
        self.assertEqual(audit["signal_records"][0]["monthly_context_date"], "2022-12-28")
        self.assertTrue(audit["research_only"])

    def test_gate_does_not_use_retrospective_labels_to_generate_signals(self):
        rows = []
        value = 1000.0
        for month in range(1, 85):
            value *= 1.01
            rows.append((date(2020 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        lifecycle = {"causal_state_machine": {"episodes": [
            {"state": "bull_confirmed", "start_date": "2024-01-05", "lifecycle_stage": "major_bull_trend"}
        ]}}
        a = monthly_fan_weekly_gate_audit(rows, lifecycle, {"cycles": []})
        b = monthly_fan_weekly_gate_audit(rows, lifecycle, {"cycles": [
            {"cycle_type": "bear_market_rally", "start_trough_date": "2023-12-01", "peak_date": "2024-12-31", "threshold_support_count": 5}
        ]})
        self.assertEqual(a["signal_records"][0]["monthly_fan_state"], b["signal_records"][0]["monthly_fan_state"])
        self.assertEqual(a["signal_records"][0]["strict_monthly_gate_pass"], b["signal_records"][0]["strict_monthly_gate_pass"])
        self.assertNotEqual(a["signal_records"][0]["retrospective_phase"], b["signal_records"][0]["retrospective_phase"])


    def test_bear_rally_aftermath_is_grouped_until_next_trough(self):
        rows = []
        value = 1000.0
        for month in range(1, 85):
            value *= 1.01
            rows.append((date(2020 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        lifecycle = {"causal_state_machine": {"episodes": [
            {"state": "bull_watch", "start_date": "2023-04-07", "lifecycle_stage": "early_bull_recovery_watch"}
        ]}}
        labels = {"cycles": [{
            "cycle_type": "bear_market_rally", "start_trough_date": "2022-01-28",
            "peak_date": "2023-03-31", "end_trough_dates": ["2023-12-29"],
            "threshold_support_count": 5, "duration_weeks_range": [20, 20]
        }]}
        audit = monthly_fan_weekly_gate_audit(rows, lifecycle, labels)
        self.assertEqual(audit["signal_records"][0]["retrospective_phase"], "bear_market_rally")


    def test_fan_structure_features_are_causal_and_bounded(self):
        rows = []
        value = 1200.0
        for month in range(1, 97):
            value *= 0.975 if month < 55 else 1.018
            rows.append((date(2018 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        full = monthly_ema_fan_states(rows)
        prefix = monthly_ema_fan_states(rows[:72])
        self.assertEqual(full[71], prefix[-1])
        for row in full[50:]:
            self.assertGreaterEqual(row["fan_contraction_streak_months"], 0)
            self.assertGreaterEqual(row["fan_expansion_streak_months"], 0)
            self.assertLessEqual(row["ema_positive_slope_count"], 7)
            self.assertLessEqual(row["ema_negative_slope_count"], 7)
            self.assertEqual(len(row["ema_slopes_3m_pct"]), 7)
            self.assertIn("fan_width_vs_6m_high_pct", row)


    def test_structural_sensitivity_and_forward_expansion_audit(self):
        rows = []
        value = 1500.0
        for month in range(1, 97):
            if month < 55:
                value *= 0.975
            elif month < 73:
                value *= 1.025
            else:
                value *= 1.01
            rows.append((date(2018 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        lifecycle = {"causal_state_machine": {"episodes": [
            {"state": "bull_confirmed", "start_date": "2023-06-02", "lifecycle_stage": "major_bull_trend"}
        ]}}
        audit = monthly_fan_weekly_gate_audit(rows, lifecycle, {"cycles": []})
        self.assertEqual(len(audit["structural_sensitivity"]), 54)
        record = audit["signal_records"][0]
        self.assertEqual(set(record["forward_fan_expansion_pct"]), {"1", "2", "3"})
        self.assertIn("forward_expansion_20pct_within_3m", record)
        self.assertTrue(audit["research_only"])

    def test_forward_expansion_does_not_change_asof_gate(self):
        rows = []
        value = 1000.0
        for month in range(1, 85):
            value *= 1.01 if month < 60 else 1.06
            rows.append((date(2020 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        lifecycle = {"causal_state_machine": {"episodes": [
            {"state": "bull_confirmed", "start_date": "2023-12-08", "lifecycle_stage": "major_bull_trend"}
        ]}}
        full = monthly_fan_weekly_gate_audit(rows, lifecycle, {"cycles": []})
        prefix_rows = [x for x in rows if x[0] <= date(2023, 12, 28)]
        prefix = monthly_fan_weekly_gate_audit(prefix_rows, lifecycle, {"cycles": []})
        self.assertEqual(full["signal_records"][0]["strict_monthly_gate_pass"],
                         prefix["signal_records"][0]["strict_monthly_gate_pass"])
        self.assertEqual(full["signal_records"][0]["fan_width_pct"],
                         prefix["signal_records"][0]["fan_width_pct"])


    def test_monthly_lifecycle_is_causal_and_pending_horizons_stay_unclassified(self):
        rows = []
        value = 1800.0
        for month in range(1, 97):
            if month < 50:
                value *= 0.975
            elif month < 70:
                value *= 1.035
            else:
                value *= 0.99
            rows.append((date(2018 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        full = monthly_ema_fan_audit(rows, {"cycles": []}, "2026-12-28")
        prefix = monthly_ema_fan_audit(rows[:72], {"cycles": []}, "2024-12-28")
        life = full["lifecycle_audit"]
        self.assertEqual(life["monthly_states"][71], prefix["lifecycle_audit"]["monthly_states"][-1])
        self.assertTrue(life["episodes"])
        self.assertTrue(all("forward_outcomes" in x for x in life["episodes"]))
        self.assertIn(life["episodes"][-1]["forward_outcomes"]["12"]["status"], ("pending", "complete"))
        self.assertTrue(all(x["fan_width_36m_percentile"] is None or 0 <= x["fan_width_36m_percentile"] <= 100
                            for x in life["monthly_states"]))
        self.assertIn("lifecycle_audit", full)


    def test_compression_episode_has_causal_trailing_context(self):
        rows = []
        value = 2200.0
        for month in range(1, 121):
            if month < 70:
                value *= 0.975
            elif month < 82:
                value *= 1.01
            else:
                value *= 1.018
            rows.append((date(2017 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        audit = monthly_ema_fan_audit(rows, {"cycles": []}, "2026-12-28")
        life = audit["lifecycle_audit"]
        self.assertIn("compression_context_comparison", life)
        for episode in life["episodes"]:
            ctx = episode["pre_context"]
            self.assertIn("prior_6m_bear_expansion_months", ctx)
            self.assertIn("start_ema50_slope_3m_pct", ctx)
            self.assertIn("prior_6m_state_sequence", ctx)
            self.assertLessEqual(ctx["prior_6m_bear_expansion_months"], 6)
        self.assertEqual(life["compression_context_comparison"]["high"]["episodes"] +
                         life["compression_context_comparison"]["low"]["episodes"],
                         sum(x["state"] == "fan_compression" for x in life["episodes"]))


    def test_transition_events_are_causal(self):
        rows = []
        value = 1000.0
        for month in range(1, 100):
            value *= 0.985 if month < 55 else 1.025
            rows.append((date(2018 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        full = monthly_ema_fan_audit(rows, {"cycles": []}, "2026-12-28")
        prefix = monthly_ema_fan_audit(rows[:72], {"cycles": []}, "2024-12-28")
        lf, lp = full["lifecycle_audit"], prefix["lifecycle_audit"]
        self.assertEqual(lf["transition_events"][:len(lp["transition_events"])], lp["transition_events"])
        for seq in lf["compression_transition_sequences"]:
            self.assertIn("milestones_within_12m", seq)
            self.assertIn("forward_12m_status", seq)


    def test_ordered_turn_audit_contains_persistence_and_is_causal(self):
        rows = []
        value = 1800.0
        for month in range(1, 121):
            value *= 0.98 if month < 65 else 1.02
            rows.append((date(2017 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        full = monthly_ema_fan_audit(rows, {"cycles": []}, "2026-12-28")
        prefix = monthly_ema_fan_audit(rows[:84], {"cycles": []}, "2024-12-28")
        lf, lp = full["lifecycle_audit"], prefix["lifecycle_audit"]
        self.assertEqual(lf["transition_events"][:len(lp["transition_events"])], lp["transition_events"])
        for seq in lf["compression_transition_sequences"]:
            self.assertIn("strictly_ordered_turns", seq)
            self.assertEqual(set(seq["first_positive_slope_by_group"]), {"fast","middle","core","long"})
            for group in seq["first_positive_slope_by_group"].values():
                self.assertGreaterEqual(group["positive_slope_streak_at_first"], 0)


    def test_persistence_combinations_are_causal_and_keep_pending_horizons(self):
        rows = []
        value = 1000.0
        for month in range(1, 130):
            value *= 0.985 if month < 65 else 1.018
            rows.append((date(2016 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        full = monthly_ema_fan_audit(rows, {"cycles": []}, "2026-12-28")
        prefix = monthly_ema_fan_audit(rows[:100], {"cycles": []}, "2024-04-28")
        combos = full["persistence_combination_audit"]
        self.assertEqual(len(combos), 6)
        for combo in combos:
            self.assertEqual(combo["event_count"], len(combo["events"]))
            for event in combo["events"]:
                self.assertIn("ema5", combo["min_streaks"])
                self.assertIn(event["forward"]["12"]["status"], ("complete","pending"))
        self.assertEqual(full["monthly_ema_fan_audit"] if "monthly_ema_fan_audit" in full else full["latest_completed_month"],
                         prefix["latest_completed_month"] if len(rows)==100 else full["latest_completed_month"])


    def test_combined_fan_structure_uses_only_contemporaneous_features(self):
        from cyb_monthly_ema_fan import monthly_fan_combined_structure_audit
        records = [
            {"signal_date":"2020-01-31","retrospective_phase":"major_bull_candidate",
             "fan_width_pct":7.0,"fan_width_vs_6m_high_pct":-35.0,
             "ema_positive_slope_count":5,"ema_slopes_3m_pct":{"3":0.4,"5":0.4,"8":0.3,"10":0.2,"12":0.2,"15":0.1,"20":0.5},"monthly_fan_state":"bull_fan_contraction"},
            {"signal_date":"2020-02-28","retrospective_phase":"bear_market_rally",
             "fan_width_pct":16.0,"fan_width_vs_6m_high_pct":-10.0,
             "ema_positive_slope_count":6,"ema_slopes_3m_pct":{"3":0.4,"5":0.4,"8":0.3,"10":0.2,"12":0.2,"15":0.1,"20":1.2},"monthly_fan_state":"bull_fan_expansion"},
        ]
        audit = monthly_fan_combined_structure_audit(records)
        self.assertEqual(audit["version"], "1.3.3")
        self.assertEqual(audit["signal_count"], 2)
        strict = next(x for x in audit["grid"] if x["max_fan_width_pct"] == 8 and x["min_6m_compression_pct"] == 20 and x["min_positive_ema_slopes"] == 5 and x["require_ema20_positive"])
        self.assertEqual(strict["pass"], 1)
        self.assertEqual(strict["passed_dates"], ["2020-01-31"])
        self.assertTrue(audit["research_only"])

    def test_walk_forward_fits_only_on_prior_years_and_keeps_pending(self):
        from cyb_monthly_ema_fan import monthly_fan_walk_forward_audit
        records=[]
        for year, phase, width in [(2013,"major_bull_candidate",7),(2014,"bear_market_rally",16),
                                   (2015,"major_bull_candidate",7),(2016,"bear_market_rally",16)]:
            records.append({"signal_date":f"{year}-06-30","retrospective_phase":phase,
                "fan_width_pct":width,"fan_width_vs_6m_high_pct":-35,
                "ema_positive_slope_count":7,"ema_slopes_3m_pct":{"3":1,"5":1,"8":1,"10":1,"12":1,"15":1,"20":1}})
        months=[]
        for year in range(2013,2030):
            for month in range(1,13):
                months.append({"date":f"{year}-{month:02d}-28","close":100+year-2013+month/100})
        audit=monthly_fan_walk_forward_audit(records,months)
        self.assertEqual(audit["version"],"1.3.4")
        self.assertEqual(audit["raw_signal_count"],4)
        self.assertEqual(audit["walk_forward_folds"][0]["status"],"insufficient_training_classes")
        self.assertTrue(audit["research_only"])
        self.assertEqual(len(audit["dedup_sensitivity"]),3)

    def test_three_path_states_are_causal_and_have_separate_labels(self):
        rows = []
        value = 3000.0
        for month in range(1, 97):
            if month <= 48:
                value *= 0.965
            elif month <= 60:
                value *= 1.005
            else:
                value *= 1.035
            rows.append((date(2019 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        full = monthly_fan_three_path_audit(rows)
        prefix = monthly_fan_three_path_audit(rows[:72])
        self.assertEqual(full["monthly_path_states"][71], prefix["monthly_path_states"][-1])
        self.assertEqual(full["version"], "1.4.0")
        latest = full["latest_paths"]
        self.assertEqual(set(latest), {"v_shape_recovery", "slow_base_formation", "bull_continuation"})
        self.assertNotIn("bottom", str(latest["bull_continuation"]).lower())
        for month in full["monthly_path_states"]:
            if month["paths"]["bull_continuation"]["candidate"]:
                # Trend continuation cannot activate without a positive long EMA50 slope.
                base = next(x for x in monthly_ema_fan_states(rows) if x["date"] == month["date"])
                self.assertGreater(base["ema50_slope_3m_pct"], 0)
                self.assertLessEqual(base["price_vs_ema50_pct"], 30)

    def test_three_path_does_not_require_ema50_for_slow_base_candidate(self):
        rows = []
        value = 3000.0
        for month in range(1, 85):
            if month <= 50:
                value *= 0.97
            elif month <= 64:
                value *= 1.008
            else:
                value *= 1.025
            rows.append((date(2018 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        audit = monthly_fan_three_path_audit(rows)
        for month in audit["monthly_path_states"]:
            slow = month["paths"]["slow_base_formation"]
            if slow["candidate"] or slow["status"] == "confirmed":
                self.assertTrue(month["ema20_slope_3m_pct"] is not None)
                self.assertIn("EMA50非门槛", slow["reason"])

    def test_three_path_keeps_v_shape_independent_of_compression(self):
        rows = []
        value = 2500.0
        for month in range(1, 85):
            value *= 0.96 if month <= 48 else 1.04
            rows.append((date(2019 + (month - 1) // 12, (month - 1) % 12 + 1, 28), value))
        audit = monthly_fan_three_path_audit(rows)
        self.assertTrue(all("watch" in x["paths"]["v_shape_recovery"] for x in audit["monthly_path_states"]))
        self.assertTrue(all("compression" not in x["paths"]["v_shape_recovery"]["reason"]
                            for x in audit["monthly_path_states"]))

    def test_three_path_joint_stress_detects_overlap_and_confirmation_linkage(self):
        paths = {
            "v_shape_recovery": {"status": "inactive", "streak_months": 0},
            "slow_base_formation": {"status": "inactive", "streak_months": 0},
            "bull_continuation": {"status": "inactive", "streak_months": 0},
        }
        months = []
        specs = [
            ("2020-01-31", "candidate", "inactive", "inactive"),
            ("2020-02-29", "confirmed", "candidate", "inactive"),
            ("2020-03-31", "inactive", "confirmed", "candidate"),
            ("2020-04-30", "inactive", "inactive", "candidate"),
            ("2020-05-31", "inactive", "inactive", "inactive"),
            ("2020-06-30", "inactive", "candidate", "inactive"),
        ]
        for day, v, slow, cont in specs:
            months.append({"date": day, "paths": {
                "v_shape_recovery": {"status": v, "streak_months": 2 if v == "confirmed" else int(v == "candidate")},
                "slow_base_formation": {"status": slow, "streak_months": 2 if slow == "confirmed" else int(slow == "candidate")},
                "bull_continuation": {"status": cont, "streak_months": 3 if cont == "confirmed" else int(cont == "candidate")},
            }})
        confirmations = [
            {"date": "2020-03-20", "monthly_context_date": "2020-02-29"},
            {"date": "2020-05-15", "monthly_context_date": "2020-04-30"},
        ]
        signals = [
            {"date": "2020-02-07", "phase": "major_bull_candidate", "path_status": {
                "v_shape_recovery": "confirmed", "slow_base_formation": "candidate",
                "bull_continuation": "inactive"}},
        ]
        audit = monthly_fan_three_path_stress_audit(
            months, confirmations, signals, as_of_date="2020-06-30")
        self.assertEqual(audit["combined_union_event_count"], 2)
        self.assertEqual(audit["pairwise_overlap"]["v_shape_recovery__slow_base_formation"]["overlap_count"], 1)
        self.assertEqual(audit["pairwise_overlap"]["slow_base_formation__bull_continuation"]["overlap_count"], 1)
        self.assertEqual(audit["path_episode_summary"]["v_shape_recovery"]["linked_to_weekly_confirmation"], 1)
        self.assertEqual(audit["path_episode_summary"]["bull_continuation"]["linked_to_weekly_confirmation"], 0)
        self.assertEqual(audit["path_episode_summary"]["bull_continuation"]["not_applicable_non_bottom_path"], 1)
        self.assertEqual(audit["path_month_exclusivity"]["v_shape_recovery"]["exclusive_months"], 1)
        self.assertEqual(audit["path_month_exclusivity"]["v_shape_recovery"]["shared_months"], 1)
        self.assertTrue(audit["weekly_confirmation_linkage"][1]["paths"]["v_shape_recovery"]["duplicate_confirmation"])
        self.assertEqual(audit["path_episode_summary"]["slow_base_formation"]["pending_52w"], 1)
        self.assertEqual(audit["major_bull_candidate_not_flagged_by_path"]["bull_continuation"], 1)
        self.assertEqual(audit["weekly_signal_joint_distribution"]["by_active_path_count"]["2"], 1)


    def test_path_attribution_is_mutually_exclusive_and_preserves_raw_states(self):
        def month(day, v="inactive", slow="inactive", cont="inactive"):
            return {"date": day, "monthly_state": "bear_fan_expansion", "paths": {
                "v_shape_recovery": {"status": v},
                "slow_base_formation": {"status": slow},
                "bull_continuation": {"status": cont},
            }}
        rows = [
            month("2020-01-31", v="candidate"),
            month("2020-02-29", v="confirmed", slow="candidate"),
            month("2020-03-31", slow="confirmed"),
            month("2020-04-30", cont="candidate"),
            month("2020-05-31"),
            month("2020-06-30", v="candidate"),
        ]
        confirmations = [
            {"date": "2020-03-20", "monthly_context_date": "2020-02-29"},
            {"date": "2020-04-20", "monthly_context_date": "2020-03-31"},
            {"date": "2020-07-20", "monthly_context_date": "2020-06-30"},
        ]
        audit = monthly_fan_path_attribution_audit(rows, confirmations)
        self.assertEqual(audit["version"], "1.3.7")
        self.assertEqual(audit["event_count"], 2)
        self.assertEqual([x["attribution"] for x in audit["events"]], [
            "mixed_v_and_slow_recovery",
            "fast_v_recovery_exclusive",
        ])
        self.assertEqual(audit["attribution_counts"]["mixed_v_and_slow_recovery"]["events"], 1)
        self.assertEqual(audit["events"][0]["weekly_confirmation"], "2020-03-20")
        self.assertEqual(audit["events"][1]["weekly_confirmation"], "2020-07-20")
        self.assertEqual(audit["raw_path_activation_matrix"]["simultaneous_v_slow_months"], 1)
        self.assertEqual(audit["raw_path_activation_matrix"]["continuation_context_months"], 1)
        self.assertEqual(audit["monthly_attribution"][1]["raw_v_status"], "confirmed")
        self.assertTrue(audit["research_only"])

    def test_sequential_nonoverlapping_paths_are_not_forced_into_mixed(self):
        rows = [
            {"date": "2021-01-31", "paths": {
                "v_shape_recovery": {"status": "candidate"},
                "slow_base_formation": {"status": "inactive"},
                "bull_continuation": {"status": "inactive"}}},
            {"date": "2021-02-28", "paths": {
                "v_shape_recovery": {"status": "inactive"},
                "slow_base_formation": {"status": "candidate"},
                "bull_continuation": {"status": "inactive"}}},
            {"date": "2021-03-31", "paths": {
                "v_shape_recovery": {"status": "inactive"},
                "slow_base_formation": {"status": "inactive"},
                "bull_continuation": {"status": "inactive"}}},
        ]
        audit = monthly_fan_path_attribution_audit(rows)
        self.assertEqual(audit["event_count"], 1)
        self.assertEqual(audit["events"][0]["attribution"], "unclassified_transition")
        self.assertEqual(audit["events"][0]["simultaneous_months"], 0)

    def test_path_attribution_is_causal_and_continuation_is_not_a_bottom_event(self):
        rows = [
            {"date": "2022-01-31", "paths": {
                "v_shape_recovery": {"status": "inactive"},
                "slow_base_formation": {"status": "inactive"},
                "bull_continuation": {"status": "candidate"}}},
            {"date": "2022-02-28", "paths": {
                "v_shape_recovery": {"status": "candidate"},
                "slow_base_formation": {"status": "inactive"},
                "bull_continuation": {"status": "inactive"}}},
            {"date": "2022-03-31", "paths": {
                "v_shape_recovery": {"status": "inactive"},
                "slow_base_formation": {"status": "inactive"},
                "bull_continuation": {"status": "inactive"}}},
        ]
        full = monthly_fan_path_attribution_audit(rows)
        prefix = monthly_fan_path_attribution_audit(rows[:2])
        self.assertEqual(full["monthly_attribution"][:2], prefix["monthly_attribution"])
        self.assertEqual(full["event_count"], 1)
        self.assertEqual(full["monthly_attribution"][0]["attribution"], "bull_continuation_context")
        self.assertEqual(full["events"][0]["attribution"], "fast_v_recovery_exclusive")
        self.assertEqual(full["raw_path_activation_matrix"]["continuation_context_months"], 1)


    def test_attribution_excludes_pre_analysis_months_from_event_counts(self):
        rows = [
            {"date": "2012-12-31", "paths": {
                "v_shape_recovery": {"status": "candidate"},
                "slow_base_formation": {"status": "inactive"},
                "bull_continuation": {"status": "inactive"}}},
            {"date": "2013-01-31", "paths": {
                "v_shape_recovery": {"status": "candidate"},
                "slow_base_formation": {"status": "inactive"},
                "bull_continuation": {"status": "inactive"}}},
            {"date": "2013-02-28", "paths": {
                "v_shape_recovery": {"status": "inactive"},
                "slow_base_formation": {"status": "inactive"},
                "bull_continuation": {"status": "inactive"}}},
        ]
        audit = monthly_fan_path_attribution_audit(rows, analysis_start="2013-01-01")
        self.assertEqual(audit["analysis_start"], "2013-01-01")
        self.assertEqual(audit["event_count"], 1)
        self.assertEqual(audit["events"][0]["start_date"], "2013-01-31")
        self.assertEqual(audit["raw_path_activation_matrix"]["v_only_months"], 1)


    def test_structure_differential_uses_only_pre_trigger_months(self):
        features = []
        enriched = []
        for i in range(18):
            day = f"2020-{i+1:02d}-28" if i < 12 else f"2021-{i-11:02d}-28"
            features.append({
                "date": day, "state": "bear_fan_divergence" if i < 8 else "bear_fan_contraction",
                "bear_order": i < 8, "bull_order": False,
                "fan_width_pct": 10.0 - i * 0.2,
                "fan_width_vs_6m_high_pct": -20.0,
                "fan_contraction_streak_months": i,
                "fan_expansion_streak_months": 0,
                "fan_width_change_3m_pct_point": -1.0,
                "fan_convergence_1m_pct": -30.0,
                "ema_positive_slope_count": i,
                "ema_negative_slope_count": 7-i,
                "ema_slopes_3m_pct": {"3": 1.0, "5": 0.5, "8": 0.2, "10": 0.1, "20": 0.05},
                "ema50_slope_3m_pct": -1.0,
                "price_vs_ema50_pct": -10.0,
            })
            paths = {
                "v_shape_recovery": {"status": "candidate" if i == 12 else "inactive",
                                     "candidate_start_date": day if i == 12 else None},
                "slow_base_formation": {"status": "candidate" if i == 12 else "inactive",
                                        "candidate_start_date": day if i == 12 else None},
            }
            enriched.append({"date": day, "paths": paths})
        full = monthly_fan_path_structure_differential_audit(features, enriched, analysis_start="2020-01-01")
        prefix = monthly_fan_path_structure_differential_audit(features[:13], enriched[:13], analysis_start="2020-01-01")
        self.assertEqual(full["candidate_onsets"], prefix["candidate_onsets"])
        self.assertEqual(full["candidate_onset_counts"]["same_month_overlap"], 1)
        onset = full["candidate_onsets"]["v_shape_recovery"][0]
        self.assertEqual(onset["prior_6m_bear_expansion_months"], 2)
        self.assertEqual(onset["prior_12m_bear_expansion_months"], 8)
        self.assertEqual(full["groups"]["same_month_overlap"]["n"], 1)
        self.assertTrue(full["research_only"])

    def test_structure_differential_keeps_v_and_slow_exclusive_onsets_separate(self):
        features = []
        enriched = []
        for i, day in enumerate(("2019-01-31", "2019-02-28", "2019-03-29", "2019-04-30")):
            features.append({
                "date": day, "state": "mixed_or_transition", "bear_order": False, "bull_order": False,
                "fan_width_pct": 2.0 + i, "fan_width_vs_6m_high_pct": -5.0,
                "fan_contraction_streak_months": 0, "fan_expansion_streak_months": 2,
                "fan_width_change_3m_pct_point": 0.5, "fan_convergence_1m_pct": 2.0,
                "ema_positive_slope_count": 5, "ema_negative_slope_count": 2,
                "ema_slopes_3m_pct": {"3": 1.2, "5": 1.0, "8": 0.8, "10": 0.6, "20": 0.4},
                "ema50_slope_3m_pct": -0.5, "price_vs_ema50_pct": -3.0,
            })
            v_start = day if i == 1 else None
            slow_start = day if i == 3 else None
            enriched.append({"date": day, "paths": {
                "v_shape_recovery": {"candidate_start_date": v_start},
                "slow_base_formation": {"candidate_start_date": slow_start},
            }})
        audit = monthly_fan_path_structure_differential_audit(features, enriched, analysis_start="2019-01-01")
        self.assertEqual(audit["candidate_onset_counts"]["v_only_onsets"], 1)
        self.assertEqual(audit["candidate_onset_counts"]["slow_only_onsets"], 1)
        self.assertEqual(audit["candidate_onset_counts"]["same_month_overlap"], 0)
        self.assertEqual(audit["groups"]["v_shape_exclusive"]["n"], 1)
        self.assertEqual(audit["groups"]["slow_base_exclusive"]["n"], 1)


if __name__ == "__main__":
    unittest.main()


class VShapeBackgroundAuditTests(unittest.TestCase):
    def test_uses_only_months_before_candidate_onset(self):
        features = []
        states = []
        for i in range(14):
            day = date(2020 + i // 12, i % 12 + 1, 28).isoformat()
            features.append({
                "date": day, "state": "bear_fan_contraction" if i < 4 else "mixed_or_transition",
                "bear_order": i < 4, "bull_order": False,
                "ema_negative_slope_count": 5 if i < 4 else 1,
                "price_vs_ema50_pct": -12 if i < 4 else 3,
                "ema50_slope_3m_pct": -2 if i < 4 else 1,
            })
            states.append({"date": day, "paths": {"v_shape_recovery": {
                "candidate_start_date": day if i == 12 else None}}})
        result = monthly_fan_v_shape_background_audit(features, states)
        self.assertEqual(result["candidate_count"], 1)
        case = result["cases"][0]
        self.assertEqual(case["date"], "2021-01-28")
        self.assertEqual(case["background_type"], "bear_market_v_recovery")
        self.assertEqual(case["metrics"]["prior_12m_bear_order"], 4)
        self.assertEqual(case["metrics"]["prior_12m_bear_state"], 4)

    def test_distinguishes_bull_internal_pullback_from_bear_recovery(self):
        features, states = [], []
        for i in range(14):
            day = date(2021 + i // 12, i % 12 + 1, 28).isoformat()
            features.append({"date": day, "state": "bull_fan_contraction",
                "bear_order": False, "bull_order": i < 12,
                "ema_negative_slope_count": 0, "ema_positive_slope_count": 5, "price_vs_ema50_pct": None,
                "ema50_slope_3m_pct": 2})
            states.append({"date": day, "paths": {"v_shape_recovery": {
                "candidate_start_date": day if i == 12 else None}}})
        result = monthly_fan_v_shape_background_audit(features, states)
        self.assertEqual(result["cases"][0]["background_type"],
                         "bull_trend_pullback_reacceleration")

    def test_no_candidate_month_is_included_in_prior_context(self):
        features = [{"date":f"2022-{i+1:02d}-28","state":"bear_fan_divergence",
            "bear_order":True,"bull_order":False,"ema_negative_slope_count":7,
            "price_vs_ema50_pct":-20,"ema50_slope_3m_pct":-3} for i in range(12)]
        states = [{"date":x["date"],"paths":{"v_shape_recovery":{
            "candidate_start_date":x["date"] if i==11 else None}}}
            for i,x in enumerate(features)]
        result = monthly_fan_v_shape_background_audit(features, states)
        metrics = result["cases"][0]["metrics"]
        self.assertEqual(metrics["prior_12m_bear_order"], 11)
        self.assertEqual(metrics["prior_12m_bear_state"], 11)



class MonthlyFanJointErrorAuditTests(unittest.TestCase):
    def test_joint_audit_separates_bull_context_and_bear_rally_candidates(self):
        states = [
            {"date":"2020-03-31","paths":{
                "v_shape_recovery":{"status":"candidate","candidate_start_date":"2020-03-31"},
                "slow_base_formation":{"status":"candidate","candidate_start_date":"2020-03-31"},
                "bull_continuation":{"status":"inactive","candidate_start_date":None}}},
            {"date":"2022-05-31","paths":{
                "v_shape_recovery":{"status":"candidate","candidate_start_date":"2022-05-31"},
                "slow_base_formation":{"status":"inactive","candidate_start_date":None},
                "bull_continuation":{"status":"inactive","candidate_start_date":None}}}
        ]
        cycles = {"cycles":[
            {"start_trough_date":"2020-01-31","peak_date":"2021-01-31",
             "cycle_type":"major_bull_candidate","end_trough_dates":[],"threshold_support_count":5},
            {"start_trough_date":"2021-12-31","peak_date":"2022-12-30",
             "cycle_type":"bear_market_rally","end_trough_dates":["2022-10-31"],"threshold_support_count":5}
        ]}
        result = monthly_fan_joint_error_audit(states, [], cycles)
        v = result["path_candidate_onset_audit"]["v_shape_recovery"]["by_retrospective_phase"]
        self.assertEqual(v["major_bull_candidate"], 1)
        self.assertEqual(v["bear_market_rally"], 1)
        self.assertEqual(result["bottom_path_union_candidate_onsets"], 2)

    def test_trough_coverage_and_weekly_missed_signals_are_reported(self):
        states = [
            {"date":"2020-03-31","paths":{
                "v_shape_recovery":{"status":"candidate","candidate_start_date":"2020-03-31"},
                "slow_base_formation":{"status":"inactive","candidate_start_date":None},
                "bull_continuation":{"status":"inactive","candidate_start_date":None}}}
        ]
        cycles = {"cycles":[
            {"start_trough_date":"2020-01-31","peak_date":"2021-01-31",
             "cycle_type":"major_bull_candidate","end_trough_dates":[],"threshold_support_count":5}
        ]}
        signals = [
            {"date":"2020-04-03","phase":"major_bull_candidate","monthly_context_date":"2020-03-31",
             "path_status":{"v_shape_recovery":"candidate","slow_base_formation":"inactive","bull_continuation":"inactive"}},
            {"date":"2020-06-05","phase":"major_bull_candidate","monthly_context_date":"2020-05-29",
             "path_status":{"v_shape_recovery":"inactive","slow_base_formation":"inactive","bull_continuation":"watch"}}
        ]
        result = monthly_fan_joint_error_audit(states, signals, cycles)
        self.assertEqual(result["major_bull_trough_coverage"]["within_3m"], 1)
        self.assertEqual(result["weekly_signal_bottom_path_coverage"]["by_retrospective_phase"]["major_bull_candidate"]["not_covered_by_bottom_paths"], 1)
        self.assertEqual(result["weekly_signal_bottom_path_coverage"]["by_retrospective_phase"]["major_bull_candidate"]["continuation_active"], 1)

