import unittest

from cyb_lifecycle_audit import full_cycle_lifecycle_audit


class FullCycleLifecycleAuditTests(unittest.TestCase):
    def test_causal_states_are_grouped_into_lifecycle_stages(self):
        state_machine = {
            "latest_state": "bear_confirmed",
            "weekly_states": [
                {"date": "2024-01-05", "close": 100, "state": "recovery_watch"},
                {"date": "2024-01-12", "close": 105, "state": "bull_watch"},
                {"date": "2024-01-19", "close": 110, "state": "bull_confirmed"},
                {"date": "2024-01-26", "close": 108, "state": "bull_confirmed"},
                {"date": "2024-02-02", "close": 95, "state": "bear_watch"},
                {"date": "2024-02-09", "close": 90, "state": "bear_confirmed"},
            ],
            "transitions": [
                {"date": "2024-01-12", "from": "recovery_watch", "to": "bull_watch"},
                {"date": "2024-01-19", "from": "bull_watch", "to": "bull_confirmed"},
            ],
        }
        audit = full_cycle_lifecycle_audit(state_machine, {}, {}, {}, "2024-02-09")
        causal = audit["causal_state_machine"]
        self.assertEqual(causal["weekly_observation_count"], 6)
        self.assertEqual(causal["state_episode_count"], 5)
        self.assertEqual(causal["latest_lifecycle_stage"], "bear_trend_continuation")
        self.assertFalse(causal["retrospective_labels_used_for_state_generation"])
        self.assertEqual(causal["episodes"][0]["lifecycle_stage"], "bottom_recovery_watch")
        self.assertEqual(causal["episodes"][2]["duration_weeks"], 2)

    def test_retrospective_phase_labels_are_attribution_only(self):
        state_machine = {
            "weekly_states": [{"date": "2024-01-05", "close": 100, "state": "bull_confirmed"}],
            "transitions": [],
        }
        phase_signal = {"phases": [{
            "phase_type": "major_bull", "identity": "2024-01-01__2024-12-31",
            "start_date": "2024-01-01", "end_date": "2024-12-31",
            "complete": True, "duration_weeks": 52,
            "candidate_delay_weeks": 2, "confirmed_delay_weeks": 5,
            "opposing_episode_count": 1,
            "structural_risk_trigger_dates": {"ma40_below_2w": "2024-10-01"},
        }]}
        labels = {"cycles": [{
            "cycle_type": "bear_market_rally", "start_trough_date": "2024-03-01",
            "peak_date": "2024-04-01", "rise_pct_range": [30, 35],
            "duration_weeks_range": [4, 5], "post_peak_drawdown_pct_range": [-25, -22],
            "threshold_support_count": 4,
        }]}
        audit = full_cycle_lifecycle_audit(state_machine, phase_signal, labels, {})
        retro = audit["retrospective_phase_attribution"]
        self.assertEqual(retro["major_bull_count"], 1)
        self.assertEqual(len(retro["bear_market_rallies"]), 1)
        self.assertTrue(retro["phases"][0]["retrospective_reference_only"])
        self.assertFalse(audit["causal_state_machine"]["retrospective_labels_used_for_state_generation"])

    def test_open_bear_phase_is_not_marked_complete(self):
        bear = {"regimes": [{
            "start_peak_date": "2026-06-18", "end_trough_date": None,
            "status": "open_bear_phase_trough_unconfirmed", "duration_weeks": 27,
        }]}
        audit = full_cycle_lifecycle_audit(
            {"weekly_states": [], "transitions": []}, {}, {}, bear, "2026-12-24"
        )
        self.assertEqual(audit["retrospective_phase_attribution"]["open_bear_phase_count"], 1)
        self.assertIsNone(audit["retrospective_phase_attribution"]["bear_phase_references"][0]["end_trough_date"])


    def test_phase_signals_are_extracted_from_attribution_records(self):
        phase = {
            "phase_type": "major_bull", "identity": "2024-01-01__2025-01-01",
            "start_date": "2024-01-01", "end_date": "2025-01-01",
            "status": "retrospective_cycle_candidate", "duration_weeks": 52,
            "signals": [
                {"stage": "candidate", "direction": "bull", "signal_date": "2024-02-01",
                 "directional_alignment": "with_phase", "weeks_from_phase_start": 4},
                {"stage": "confirmed", "direction": "bull", "signal_date": "2024-03-01",
                 "directional_alignment": "with_phase", "weeks_from_phase_start": 8},
                {"stage": "candidate", "direction": "bear", "signal_date": "2024-07-01",
                 "directional_alignment": "against_phase", "weeks_from_phase_start": 26},
            ],
        }
        audit = full_cycle_lifecycle_audit(
            {"weekly_states": [], "transitions": []}, {"phases": [phase]}, {}, {}
        )
        p = audit["retrospective_phase_attribution"]["phases"][0]
        self.assertEqual(p["first_aligned_candidate"]["signal_date"], "2024-02-01")
        self.assertEqual(p["first_aligned_confirmed"]["signal_date"], "2024-03-01")
        self.assertEqual(p["opposing_episode_count"], 1)
        self.assertEqual(p["candidate_delay_weeks"], 4)
        self.assertEqual(p["confirmed_delay_weeks"], 8)

    def test_only_explicit_open_bear_reference_counts_as_open(self):
        bear = {"regimes": [
            {"status": "historical_bear_phase_candidate", "end_trough_date": "2024-01-01"},
            {"status": "open_bear_phase_trough_unconfirmed", "end_trough_date": None},
        ]}
        audit = full_cycle_lifecycle_audit(
            {"weekly_states": [], "transitions": []}, {}, {}, bear
        )
        self.assertEqual(audit["retrospective_phase_attribution"]["open_bear_phase_count"], 1)



    def test_cycle_identity_deduplicates_same_direction_confirmations(self):
        from cyb_lifecycle_audit import _cycle_identity_audit
        episodes = [
            {"state":"bull_confirmed","start_date":"2013-03-22","end_date":"2013-11-29","duration_weeks":37,"lifecycle_stage":"major_bull_trend","price_change_pct":55},
            {"state":"bear_watch","start_date":"2013-12-06","end_date":"2013-12-20","duration_weeks":3,"lifecycle_stage":"top_stalling_or_bear_transition_watch","price_change_pct":4},
            {"state":"neutral","start_date":"2013-12-27","end_date":"2014-01-03","duration_weeks":2,"lifecycle_stage":"unresolved_transition","price_change_pct":4},
            {"state":"bull_confirmed","start_date":"2014-01-10","end_date":"2014-04-18","duration_weeks":15,"lifecycle_stage":"major_bull_trend","price_change_pct":2},
            {"state":"bear_confirmed","start_date":"2017-01-13","end_date":"2017-09-29","duration_weeks":38,"lifecycle_stage":"bear_trend_continuation","price_change_pct":-2},
            {"state":"recovery_watch","start_date":"2017-10-13","end_date":"2017-11-17","duration_weeks":6,"lifecycle_stage":"bottom_recovery_watch","price_change_pct":-5},
            {"state":"bull_confirmed","start_date":"2019-09-30","end_date":"2021-03-12","duration_weeks":75,"lifecycle_stage":"major_bull_trend","price_change_pct":69},
        ]
        result = _cycle_identity_audit(episodes)
        self.assertEqual(result["cycle_count"], 3)
        self.assertEqual([x["direction"] for x in result["cycles"]], ["bull","bear","bull"])
        self.assertEqual(result["episodes"][0]["cycle_id"], "C01")
        self.assertEqual(result["episodes"][1]["event_role"], "bear_risk_watch_within_bull_cycle")
        self.assertEqual(result["episodes"][3]["cycle_id"], "C01")
        self.assertEqual(result["episodes"][5]["event_role"], "bear_market_recovery_attempt")
        self.assertEqual(result["episodes"][6]["cycle_id"], "C03")
        self.assertFalse(result["retrospective_labels_used_for_cycle_identity"])

    def test_cycle_identity_keeps_preconfirmation_observations_outside_cycles(self):
        from cyb_lifecycle_audit import _cycle_identity_audit
        episodes = [
            {"state":"neutral","start_date":"2013-01-04","end_date":"2013-01-25","duration_weeks":4},
            {"state":"bull_confirmed","start_date":"2013-03-22","end_date":"2013-11-29","duration_weeks":37},
        ]
        result = _cycle_identity_audit(episodes)
        self.assertIsNone(result["episodes"][0]["cycle_id"])
        self.assertEqual(result["episodes"][0]["event_role"], "pre_confirmation_observation")
        self.assertEqual(result["episodes"][1]["cycle_id"], "C01")
        self.assertEqual(result["current_cycle"]["status"], "open_at_data_end")


if __name__ == "__main__":
    unittest.main()
