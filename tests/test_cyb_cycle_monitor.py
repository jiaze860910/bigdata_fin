import importlib.util
import sys
import unittest  # CI stability and regime regression suite.
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

SPEC = importlib.util.spec_from_file_location("cyb", Path("tools/cyb_cycle_monitor.py"))
cyb = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cyb)

def series(values):
    start = date(2020, 1, 1)
    return [(start + timedelta(days=i), float(v)) for i, v in enumerate(values)]

class CycleMonitorTests(unittest.TestCase):
    def test_insufficient_rows_rejected_by_loader_not_engine(self):
        with self.assertRaises(ValueError):
            cyb.run([])

    def test_rebound_breaking_trough_is_failed(self):
        # 252 sessions, then 80% drawdown, new low, 20% rebound, then trough break.
        values = [100.0] * 251 + [80.0, 70.0, 84.0, 69.0]
        result = cyb.run(series(values))
        self.assertGreaterEqual(result["failed_count"], 1)
        self.assertEqual(result["events"][-1]["result"], "候选谷底被跌破")

    def test_pullback_new_low_clears_old_recovery_signal(self):
        # Enter deep phase at 80, trough 70, rebound to 84.
        # 10% pullback, recover 75%, then a lower pullback low must clear signal.
        values = [100.0] * 251 + [80.0, 70.0, 84.0, 75.0, 82.0, 74.0]
        result = cyb.run(series(values))
        self.assertEqual(result["state"], "回撤修复")
        self.assertIsNone(result["current"]["recovery75_date"])


    def test_frozen_baseline_on_real_chinext_history(self):
        data_path = Path("real_data/01_指数数据/cyb_index_daily.csv")
        result = cyb.run(cyb.load_rows(data_path))
        self.assertEqual(result["data_start"], "2010-06-01")
        self.assertGreaterEqual(result["data_end"], "2026-03-31")
        self.assertGreaterEqual(result["trading_days"], 3843)
        self.assertGreaterEqual(result["rebound_no"], 13)
        self.assertEqual(result["event_count"], result["confirmed_count"] + result["failed_count"])
        self.assertLessEqual(result["confirmed_count"], result["rebound_no"])
        self.assertLessEqual(result["failed_count"], result["rebound_no"])
        self.assertIn(result["state"], {"正常观察", "深跌跟踪", "超跌反弹", "回撤修复", "确认后跟踪"})
        self.assertTrue(result["latest_close"] > 0)
        self.assertTrue(result["current"] is not None)


    def test_position_strategy_stage_targets_and_reduction_steps(self):
        from cyb_position_strategy import target_position
        self.assertEqual(target_position({"state": "正常观察"}), 0.0)
        self.assertEqual(target_position({"state": "深跌跟踪", "rebound_progress_pct": 0}), 0.0)
        self.assertEqual(target_position({"state": "深跌跟踪", "rebound_progress_pct": 10}), 0.10)
        self.assertEqual(target_position({"state": "深跌跟踪", "rebound_progress_pct": 50}), 0.20)
        self.assertEqual(target_position({"state": "深跌跟踪", "rebound_progress_pct": 90}), 0.30)
        self.assertEqual(target_position({"state": "超跌反弹"}), 0.60)
        self.assertEqual(target_position({"state": "回撤修复"}), 0.80)
        self.assertEqual(target_position({"state": "确认后跟踪", "post_confirmation_drawdown_pct": 0}), 1.0)
        self.assertEqual(target_position({"state": "确认后跟踪", "post_confirmation_drawdown_pct": 5}), 0.80)
        self.assertEqual(target_position({"state": "确认后跟踪", "post_confirmation_drawdown_pct": 10}), 0.60)
        self.assertEqual(target_position({"state": "确认后跟踪", "post_confirmation_drawdown_pct": 15}), 0.30)
        self.assertEqual(target_position({"state": "确认后跟踪", "post_confirmation_drawdown_pct": 20}), 0.0)

    def test_strategy_backtest_uses_previous_close_position(self):
        from cyb_position_strategy import portfolio_metrics
        metrics = portfolio_metrics([100, 110, 100], [0.0, 1.0, 0.5])
        # Day 2 uses day-1 0% exposure; day 3 uses day-2 100% exposure.
        self.assertAlmostEqual(metrics["ending_equity"], 0.9091, places=4)
        costly = portfolio_metrics([100, 110, 100], [0.0, 1.0, 0.5], one_way_cost_bps=10)
        self.assertLess(costly["ending_equity"], metrics["ending_equity"])
        self.assertEqual(costly["one_way_cost_bps"], 10)


    def test_regime_analysis_uses_prior_data_and_has_three_buckets(self):
        from cyb_position_strategy import regime_analysis
        history = []
        closes = [100.0] * 260
        closes += [100.0 * (1.002 ** i) for i in range(1, 260)]
        closes += [closes[-1] * (0.998 ** i) for i in range(1, 260)]
        for i, close in enumerate(closes):
            history.append({"date": (date(2010,1,1)+timedelta(days=i)).isoformat(), "close": close})
        positions = [0.5] * len(history)
        result = regime_analysis(history, positions, cost_bps=10)
        self.assertEqual(set(result["regime_summary"]), {"牛市", "震荡市", "熊市"})
        self.assertTrue(result["annual_returns"])
        self.assertEqual(result["cost_bps"], 10)


    def test_time_split_validation_resets_equity_and_uses_prior_position(self):
        from cyb_position_strategy import split_period_validation
        history = [
            {"date":"2019-12-30","close":100.0},
            {"date":"2019-12-31","close":100.0},
            {"date":"2020-01-02","close":110.0},
            {"date":"2020-01-03","close":121.0},
        ]
        positions = [0.0, 1.0, 1.0, 1.0]
        result = split_period_validation(history, positions, split_year=2020)
        validation = result["validation"]
        self.assertEqual(validation["trading_days"], 2)
        self.assertEqual(validation["initial_position_pct"], 100.0)
        self.assertAlmostEqual(validation["strategy_cost_sensitivity"][0]["total_return_pct"], 21.0)
        self.assertEqual(validation["strategy_cost_sensitivity"][3]["one_way_cost_bps"], 10)
        self.assertIn("不是严格独立", result["caveat"])


    def test_rolling_stability_annual_and_three_year_windows(self):
        from cyb_position_strategy import rolling_stability_analysis
        history = [
            {"date":"2019-12-30","close":100.0},
            {"date":"2019-12-31","close":100.0},
            {"date":"2020-01-02","close":110.0},
            {"date":"2020-12-31","close":121.0},
            {"date":"2021-12-31","close":110.0},
            {"date":"2022-12-30","close":121.0},
        ]
        positions = [0.0, 1.0, 1.0, 0.5, 0.5, 1.0]
        result = rolling_stability_analysis(history, positions, cost_bps=10, rolling_years=3)
        self.assertEqual([x["year"] for x in result["annual"]], [2019, 2020, 2021, 2022])
        self.assertEqual(result["rolling"][-1]["window"], "2020-2022")
        self.assertEqual(result["rolling"][-1]["start"], "2020-01-02")
        self.assertEqual(result["rolling"][-1]["cost_bps"], 10)
        self.assertGreaterEqual(result["rolling"][-1]["max_drawdown_pct"], 0)
        self.assertIn("不是独立样本外", result["caveat"])



    def test_return_concentration_analysis_compounds_years_and_identifies_peak(self):
        from cyb_position_strategy import return_concentration_analysis
        history = [
            {"date":"2020-01-01","close":100.0},
            {"date":"2020-12-31","close":200.0},
            {"date":"2021-12-31","close":100.0},
        ]
        positions = [1.0, 1.0, 1.0]
        result = return_concentration_analysis(history, positions, cost_bps=0)
        self.assertEqual(result["strongest_year"], 2020)
        self.assertEqual(result["strongest_year_return_pct"], 100.0)
        self.assertEqual(result["full_period_return_pct"], 0.0)
        self.assertEqual(result["full_period_return_if_strongest_year_flat_pct"], -50.0)
        self.assertEqual([x["return_pct"] for x in result["annual_contributions"]], [100.0, -50.0])

    def test_primary_source_is_preferred_when_current(self):
        from update_cyb_data import select_latest_source, SOURCE
        today = date(2026, 12, 14)
        primary = {date(2026, 12, 14): {"close": 2322.64}}
        def backup_must_not_run():
            raise AssertionError("backup should not be called when primary is current")
        bars, source = select_latest_source(primary, backup_must_not_run, today)
        self.assertIs(bars, primary)
        self.assertEqual(source, SOURCE)

    def test_newer_backup_is_selected_when_primary_lags(self):
        from update_cyb_data import select_latest_source, BACKUP_SOURCE
        today = date(2026, 12, 14)
        primary = {date(2026, 12, 11): {"close": 2316.96}}
        backup = {date(2026, 12, 14): {"close": 2322.64}}
        bars, source = select_latest_source(primary, lambda: backup, today)
        self.assertIs(bars, backup)
        self.assertEqual(source, BACKUP_SOURCE)

    def test_backup_failure_keeps_primary_and_does_not_fake_freshness(self):
        from update_cyb_data import select_latest_source, SOURCE
        today = date(2026, 12, 14)
        primary = {date(2026, 12, 11): {"close": 2316.96}}
        def failed_backup():
            raise RuntimeError("network unavailable")
        bars, source = select_latest_source(primary, failed_backup, today)
        self.assertIs(bars, primary)
        self.assertEqual(source, SOURCE)
        self.assertLess(max(bars), today)

    def test_backup_not_selected_when_not_newer_than_primary(self):
        from update_cyb_data import select_latest_source, SOURCE
        today = date(2026, 12, 14)
        primary = {date(2026, 12, 11): {"close": 2316.96}}
        backup = {date(2026, 12, 10): {"close": 2300.0}}
        bars, source = select_latest_source(primary, lambda: backup, today)
        self.assertIs(bars, primary)
        self.assertEqual(source, SOURCE)

    def test_eastmoney_parser_reads_unadjusted_daily_close_field(self):
        from update_cyb_data import parse_eastmoney_bars
        rows = []
        start = date(2025, 1, 1)
        for i in range(250):
            day = start + timedelta(days=i)
            rows.append(f"{day.isoformat()},1.0,2.5,3.0,0.5,100,200")
        bars = parse_eastmoney_bars({"data": {"klines": rows}})
        self.assertEqual(len(bars), 250)
        self.assertEqual(bars[start]["close"], 2.5)
        self.assertEqual(bars[start]["date"], start.isoformat())

    def test_eastmoney_parser_rejects_empty_payload(self):
        from update_cyb_data import parse_eastmoney_bars
        with self.assertRaises(RuntimeError):
            parse_eastmoney_bars({"data": {"klines": []}})

    def test_china_trading_calendar_excludes_weekends_and_public_holidays(self):
        from update_cyb_data import expected_cn_trading_weekdays
        # Official 2026 exchange closures; adjusted statutory work weekends
        # remain closed because the stock exchanges do not open on weekends.
        cases = [
            (date(2026, 1, 1), date(2026, 1, 5), [date(2026, 1, 5)]),
            (date(2026, 2, 14), date(2026, 2, 24), [date(2026, 2, 24)]),
            (date(2026, 4, 3), date(2026, 4, 7), [date(2026, 4, 7)]),
            (date(2026, 5, 1), date(2026, 5, 6), [date(2026, 5, 6)]),
            (date(2026, 6, 18), date(2026, 6, 22), [date(2026, 6, 22)]),
            (date(2026, 9, 30), date(2026, 10, 10), [date(2026, 10, 8), date(2026, 10, 9)]),
        ]
        for start, end, expected in cases:
            with self.subTest(start=start, end=end):
                self.assertEqual(expected_cn_trading_weekdays(start, end), expected)

    def test_china_trading_calendar_fails_closed_for_unpublished_future_year(self):
        from update_cyb_data import expected_cn_trading_weekdays
        with self.assertRaises(NotImplementedError):
            expected_cn_trading_weekdays(date(2026, 12, 31), date(2027, 1, 4))

    def test_forward_tracking_is_idempotent_and_ignores_older_dates(self):
        import json
        import tempfile
        from update_forward_tracking import update_ledger
        strategy = {
            "data_end": "2026-12-14", "cycle_state": "深跌跟踪",
            "current_target_position_pct": 10,
            "strategy": {"total_return_pct": 12, "max_drawdown_pct": 20, "cagr_pct": 5, "average_exposure_pct": 40, "one_way_turnover_pct": 100},
            "cost_sensitivity": [{"one_way_cost_bps": 10, "total_return_pct": 11}],
            "rolling_stability": {"rolling": [{"window": "2024-2026", "total_return_pct": 10}]},
        }
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / "strategy.json"
            lp = Path(tmp) / "ledger.json"
            sp.write_text(json.dumps(strategy), encoding="utf-8")
            first = update_ledger(sp, lp)
            again = update_ledger(sp, lp)
            self.assertEqual(first["snapshot_count"], 1)
            self.assertEqual(again["snapshot_count"], 1)
            strategy["data_end"] = "2026-12-15"
            strategy["cycle_state"] = "超跌反弹"
            strategy["current_target_position_pct"] = 60
            strategy["strategy"]["max_drawdown_pct"] = 24
            sp.write_text(json.dumps(strategy), encoding="utf-8")
            changed = update_ledger(sp, lp)
            alert_types = {a["type"] for a in changed["snapshots"][-1]["alerts"]}
            self.assertEqual(alert_types, {"周期阶段变化", "建议仓位变化", "历史最大回撤恶化"})
            # A new trading date must append without replacing the prior observation.
            self.assertEqual(changed["snapshot_count"], 2)
            self.assertEqual([row["date"] for row in changed["snapshots"]], ["2026-12-14", "2026-12-15"])
            repeated_latest = update_ledger(sp, lp)
            self.assertEqual(repeated_latest["snapshot_count"], 2)
            self.assertEqual([row["date"] for row in repeated_latest["snapshots"]], ["2026-12-14", "2026-12-15"])
            strategy["data_end"] = "2026-12-11"
            sp.write_text(json.dumps(strategy), encoding="utf-8")
            before = lp.read_text(encoding="utf-8")
            stale = update_ledger(sp, lp)
            self.assertEqual(stale["_update_status"], "stale_snapshot_ignored")
            self.assertEqual(stale["latest_date"], "2026-12-15")
            self.assertEqual(lp.read_text(encoding="utf-8"), before)


    def test_position_strategy_exact_tier_boundaries(self):
        from cyb_position_strategy import target_position
        # Rebound progress is measured as a percentage of the full +20% rebound.
        self.assertEqual(target_position({"state": "深跌跟踪", "rebound_progress_pct": 0}), 0.0)
        self.assertEqual(target_position({"state": "深跌跟踪", "rebound_progress_pct": 33.333333}), 0.10)
        self.assertEqual(target_position({"state": "深跌跟踪", "rebound_progress_pct": 33.333334}), 0.20)
        self.assertEqual(target_position({"state": "深跌跟踪", "rebound_progress_pct": 66.666666}), 0.20)
        self.assertEqual(target_position({"state": "深跌跟踪", "rebound_progress_pct": 66.666667}), 0.30)
        self.assertEqual(target_position({"state": "深跌跟踪", "rebound_progress_pct": 99.999}), 0.30)
        # At +20% the cycle engine changes state to 超跌反弹; this branch is tested separately.
        self.assertEqual(target_position({"state": "超跌反弹"}), 0.60)



    def test_etf_execution_metrics_apply_previous_close_position_and_cost(self):
        from cyb_etf_execution import portfolio_metrics
        result = portfolio_metrics([100.0, 110.0, 100.0], [0.0, 1.0, 0.5], 10)
        # Day 2 is fully invested from the position established at day 1 close.
        self.assertAlmostEqual(result["ending_equity"], 0.90773, places=5)
        self.assertEqual(result["position_change_count"], 2)
        self.assertEqual(result["one_way_cost_bps"], 10)

    def test_etf_execution_requires_matched_sessions(self):
        from cyb_etf_execution import evaluate_fund
        with self.assertRaises(RuntimeError):
            evaluate_fund(
                {"code": "159915", "name": "test", "benchmark": "399006",
                 "management_fee_pct": 0.15, "custody_fee_pct": 0.05,
                 "inception": "2011-09-20", "role": "test"},
                [{"date": "2020-01-01", "close": 1.0, "amount": 1.0}],
                []
            )


    def test_etf_cash_yield_applies_only_to_uninvested_weight(self):
        from cyb_etf_execution import portfolio_metrics
        zero = portfolio_metrics([100.0, 100.0, 100.0], [0.0, 0.0, 0.0], 0, 0.0)
        cash = portfolio_metrics([100.0, 100.0, 100.0], [0.0, 0.0, 0.0], 0, 2.0)
        invested = portfolio_metrics([100.0, 100.0, 100.0], [1.0, 1.0, 1.0], 0, 2.0)
        self.assertAlmostEqual(zero["ending_equity"], 1.0, places=8)
        self.assertGreater(cash["ending_equity"], 1.0)
        self.assertAlmostEqual(invested["ending_equity"], 1.0, places=8)
        self.assertEqual(cash["cash_yield_annual_pct_assumption"], 2.0)

    def test_etf_liquidity_screen_calculates_participation_and_capacity(self):
        from cyb_etf_execution import liquidity_metrics
        bars = [
            {"close": 100.0, "amount": 1000000.0},
            {"close": 100.0, "amount": 1000000.0},
            {"close": 100.0, "amount": 2000000.0},
        ]
        result = liquidity_metrics(bars, [0.0, 0.5, 1.0], 100000.0)
        self.assertEqual(result["traded_sessions"], 2)
        self.assertEqual(result["measured_trade_sessions"], 2)
        self.assertAlmostEqual(result["max_participation_pct"], 5.0, places=4)
        self.assertAlmostEqual(result["p95_participation_pct"], 5.0, places=4)
        self.assertAlmostEqual(result["aum_capacity_target_p95_cny"], 20000.0, places=2)
        self.assertEqual([x["max_participation_pct"] for x in result["capacity_scenarios"]], [0.5, 1.0, 2.0])
        self.assertAlmostEqual(result["capacity_scenarios"][0]["aum_capacity_p95_cny"], 10000.0, places=2)
        self.assertAlmostEqual(result["capacity_scenarios"][2]["aum_capacity_p95_cny"], 40000.0, places=2)
        self.assertIn("0.5", result["sessions_over_threshold_pct"])
        self.assertIn("2.0", result["sessions_over_threshold_pct"])

    def test_etf_cost_components_are_separate_and_additive(self):
        from cyb_etf_execution import portfolio_metrics
        parts = {"commission": 2.5, "spread": 2.0, "slippage": 1.0}
        result = portfolio_metrics([100.0, 100.0], [0.0, 1.0], 0, 0.0, parts)
        self.assertEqual(result["cost_components_bps_per_side"], parts)
        self.assertEqual(result["total_cost_bps_per_side"], 5.5)
        self.assertAlmostEqual(result["ending_equity"], 0.99945, places=7)


    def test_regime_analysis_compares_strategy_with_buy_and_hold(self):
        from cyb_position_strategy import regime_analysis
        history = []
        closes = [100.0] * 260
        closes += [100.0 * (1.002 ** i) for i in range(1, 260)]
        closes += [closes[-1] * (0.998 ** i) for i in range(1, 260)]
        for i, close in enumerate(closes):
            history.append({"date": (date(2010,1,1)+timedelta(days=i)).isoformat(), "close": close})
        result = regime_analysis(history, [0.5] * len(history), cost_bps=10)
        for row in result["regime_summary"].values():
            self.assertIn("benchmark_100pct", row)
            self.assertIn("excess_return_pct", row)
            if row["days"]:
                self.assertIsNotNone(row["benchmark_100pct"]["return_pct"])


    def test_state_attribution_reports_turnover_and_transitions(self):
        from cyb_position_strategy import state_attribution_analysis
        history = [
            {"date":"2020-01-01","close":100.0,"state":"正常观察"},
            {"date":"2020-01-02","close":110.0,"state":"深跌跟踪"},
            {"date":"2020-01-03","close":100.0,"state":"深跌跟踪"},
            {"date":"2020-01-04","close":105.0,"state":"超跌反弹"},
        ]
        result = state_attribution_analysis(history, [0.0, 0.1, 0.2, 0.6], cost_bps=10)
        self.assertEqual(result["transition_count"], 2)
        self.assertEqual(result["state_rows"][0]["days"], 2)
        self.assertIn("正常观察→深跌跟踪", [x["transition"] for x in result["transition_matrix"]])
        self.assertTrue(all("estimated_cost_drag_pct" in x for x in result["state_rows"]))


    def test_state_episode_analysis_splits_contiguous_states(self):
        from cyb_position_strategy import state_episode_analysis
        history = [
            {"date":"2020-01-01","close":100.0,"state":"正常观察"},
            {"date":"2020-01-02","close":110.0,"state":"深跌跟踪"},
            {"date":"2020-01-03","close":90.0,"state":"深跌跟踪"},
            {"date":"2020-01-04","close":90.0,"state":"超跌反弹"},
            {"date":"2020-01-05","close":91.0,"state":"超跌反弹"},
        ]
        result = state_episode_analysis(history, [0.0, 0.1, 0.2, 0.6, 0.6], cost_bps=10)
        self.assertEqual(result["episode_count"], 3)
        self.assertEqual(result["worst_strategy_episodes"][0]["state"], "深跌跟踪")
        self.assertIn("benchmark_return_pct", result["worst_strategy_episodes"][0])


    def test_recovery_exposure_sensitivity_only_caps_recovery_state(self):
        from cyb_position_strategy import recovery_exposure_sensitivity
        history = [
            {"date":"2020-01-01","close":100.0,"state":"正常观察"},
            {"date":"2020-01-02","close":90.0,"state":"回撤修复"},
            {"date":"2020-01-03","close":80.0,"state":"回撤修复"},
            {"date":"2020-01-04","close":100.0,"state":"确认后跟踪"},
        ]
        result = recovery_exposure_sensitivity(history, [0.0, 0.8, 0.8, 1.0], cost_bps=10)
        scenarios = result["scenarios"]
        self.assertEqual(len(scenarios), 4)
        self.assertEqual(scenarios[0]["scenario"], "原策略：回撤修复80%")
        self.assertLess(scenarios[1]["average_exposure_pct"], scenarios[0]["average_exposure_pct"])
        self.assertEqual(scenarios[1]["position_change_count"], 2)
        self.assertIn("period_breakdown", scenarios[1])


    def test_recovery_sensitivity_periods_include_prior_close_and_benchmark(self):
        from cyb_position_strategy import recovery_exposure_sensitivity
        history = [
            {"date":"2019-12-31","close":100.0,"state":"正常观察"},
            {"date":"2020-01-02","close":90.0,"state":"回撤修复"},
            {"date":"2020-01-03","close":95.0,"state":"回撤修复"},
            {"date":"2020-12-31","close":100.0,"state":"确认后跟踪"},
        ]
        result = recovery_exposure_sensitivity(history, [0.0, 0.8, 0.8, 1.0], cost_bps=10)
        period = result["scenarios"][1]["period_breakdown"][-1]
        self.assertEqual(period["start"], "2020-01-02")
        self.assertEqual(period["trading_days"], 3)
        self.assertIn("benchmark_100pct", period)
        self.assertIn("excess_return_pct", period)


    def test_deep_tracking_progress_analysis_uses_first_touch_per_episode(self):
        from cyb_position_strategy import deep_tracking_progress_analysis
        history = [
            {"date":"2020-01-01","close":100.0,"state":"正常观察","rebound_progress_pct":None},
            {"date":"2020-01-02","close":100.0,"state":"深跌跟踪","rebound_progress_pct":10.0},
            {"date":"2020-01-03","close":105.0,"state":"深跌跟踪","rebound_progress_pct":20.0},
            {"date":"2020-01-04","close":110.0,"state":"深跌跟踪","rebound_progress_pct":40.0},
            {"date":"2020-01-05","close":108.0,"state":"超跌反弹","rebound_progress_pct":None},
            {"date":"2020-01-06","close":120.0,"state":"深跌跟踪","rebound_progress_pct":80.0},
            {"date":"2020-01-07","close":126.0,"state":"正常观察","rebound_progress_pct":None},
        ]
        result = deep_tracking_progress_analysis(history, horizons=(1,))
        self.assertEqual(result["episode_count"], 2)
        self.assertEqual([x["episode_samples"] for x in result["bins"]], [1, 1, 1])
        self.assertEqual(result["bins"][0]["forward_1d"]["average_return_pct"], 5.0)
        self.assertEqual(result["bins"][1]["forward_1d"]["average_return_pct"], -1.82)
        self.assertEqual(result["bins"][2]["forward_1d"]["average_return_pct"], 5.0)


    def test_deep_tracking_position_sensitivity_changes_only_deep_tracking_tiers(self):
        from cyb_position_strategy import deep_tracking_position_sensitivity
        history = [
            {"date":"2019-12-30","close":100.0,"state":"正常观察","rebound_progress_pct":None},
            {"date":"2019-12-31","close":100.0,"state":"深跌跟踪","rebound_progress_pct":10.0},
            {"date":"2020-01-02","close":100.0,"state":"深跌跟踪","rebound_progress_pct":33.333333},
            {"date":"2020-01-03","close":100.0,"state":"深跌跟踪","rebound_progress_pct":66.666667},
            {"date":"2020-01-06","close":100.0,"state":"超跌反弹","rebound_progress_pct":None},
        ]
        baseline = [0.0, 0.10, 0.20, 0.30, 0.60]
        result = deep_tracking_position_sensitivity(history, baseline, cost_bps=10)
        self.assertEqual(len(result["scenarios"]), 3)
        self.assertEqual(result["scenarios"][0]["average_exposure_pct"], 22.0)
        self.assertEqual(result["scenarios"][1]["average_exposure_pct"], 26.0)
        self.assertEqual(result["scenarios"][2]["average_exposure_pct"], 23.0)
        self.assertEqual(result["scenarios"][0]["one_way_cost_bps"], 10)
        self.assertEqual(result["scenarios"][1]["period_breakdown"][1]["start"], "2020-01-02")
        self.assertEqual(result["scenarios"][1]["period_breakdown"][1]["trading_days"], 3)
        self.assertIn("benchmark_100pct", result["scenarios"][1]["period_breakdown"][0])

    def test_deep_tracking_position_sensitivity_preserves_zero_progress_and_other_states(self):
        from cyb_position_strategy import deep_tracking_position_sensitivity
        history = [
            {"date":"2019-12-30","close":100.0,"state":"正常观察","rebound_progress_pct":None},
            {"date":"2019-12-31","close":100.0,"state":"深跌跟踪","rebound_progress_pct":0.0},
            {"date":"2020-01-02","close":100.0,"state":"深跌跟踪","rebound_progress_pct":20.0},
            {"date":"2020-01-03","close":100.0,"state":"回撤修复","rebound_progress_pct":None},
        ]
        result = deep_tracking_position_sensitivity(history, [0.0, 0.0, 0.10, 0.80], cost_bps=10)
        early = result["scenarios"][1]
        self.assertEqual(early["average_exposure_pct"], 25.0)
        self.assertEqual(early["one_way_turnover_pct"], 80.0)


    def test_rebound_failure_diagnostics_separates_failed_and_confirmed_events(self):
        from cyb_position_strategy import rebound_failure_diagnostics
        history = [
            {"date":"2020-01-01","close":100.0},
            {"date":"2020-01-02","close":110.0},
            {"date":"2020-01-03","close":105.0},
            {"date":"2020-01-06","close":100.0},
            {"date":"2020-01-07","close":120.0},
            {"date":"2020-01-08","close":115.0},
            {"date":"2020-01-09","close":125.0},
        ]
        events = [
            {"result":"候选谷底被跌破","trough_close":100.0,"rebound_start":"2020-01-02",
             "rebound_peak":120.0,"pullback_low":105.0,"recovery75_date":None,"end_date":"2020-01-06"},
            {"result":"正式确认","trough_close":100.0,"rebound_start":"2020-01-07",
             "rebound_peak":125.0,"pullback_low":115.0,"recovery75_date":"2020-01-08",
             "confirmation_date":"2020-01-09"},
        ]
        result = rebound_failure_diagnostics(events, history)
        failed = result["groups"]["失败反弹"]
        confirmed = result["groups"]["正式确认"]
        self.assertEqual(failed["episodes"], 1)
        self.assertEqual(confirmed["episodes"], 1)
        self.assertEqual(failed["average_max_rebound_pct"], 20.0)
        self.assertEqual(confirmed["average_max_rebound_pct"], 25.0)
        self.assertEqual(failed["recovery75_rate_pct"], 0.0)
        self.assertEqual(confirmed["recovery75_rate_pct"], 100.0)


    def test_rebound_landmark_validation_uses_only_post_landmark_outcomes(self):
        from cyb_position_strategy import rebound_landmark_validation
        history = []
        for i in range(90):
            # Deterministic synthetic path with a rising first rebound and a weaker second rebound.
            close = 100.0 + i * 0.3
            history.append({"date": (date(2020,1,1)+timedelta(days=i)).isoformat(), "close": close})
        events = [
            {"result":"候选谷底被跌破","trough_close":100.0,"rebound_start":"2020-01-06","end_date":"2020-02-15"},
            {"result":"正式确认","trough_close":100.0,"rebound_start":"2020-01-21","confirmation_date":"2020-03-10"},
        ]
        result = rebound_landmark_validation(events, history, horizons=(5,10))
        self.assertEqual([x["horizon_trading_days"] for x in result["landmarks"]], [5,10])
        self.assertEqual(result["landmarks"][0]["eligible_episodes"], 2)
        self.assertEqual(result["landmarks"][0]["groups"]["失败反弹"]["episodes"], 1)
        self.assertEqual(result["landmarks"][0]["groups"]["正式确认"]["episodes"], 1)
        self.assertIn("close_vs_sma20_pct", result["landmarks"][1]["groups"]["失败反弹"])
        self.assertIn("截面之后才失败", result["method"])

    def test_rebound_landmark_validation_excludes_events_resolved_before_landmark(self):
        from cyb_position_strategy import rebound_landmark_validation
        history = [
            {"date":(date(2020,1,1)+timedelta(days=i)).isoformat(),"close":100.0+i}
            for i in range(30)
        ]
        events = [
            {"result":"候选谷底被跌破","trough_close":100.0,"rebound_start":"2020-01-02","end_date":"2020-01-05"}
        ]
        result = rebound_landmark_validation(events, history, horizons=(5,))
        self.assertEqual(result["landmarks"][0]["eligible_episodes"], 0)
        self.assertEqual(result["landmarks"][0]["groups"]["失败反弹"]["episodes"], 0)


    def test_rebound_rule_confusion_reports_fixed_rule_metrics(self):
        from cyb_position_strategy import rebound_rule_confusion
        history = [
            {"date":(date(2020,1,1)+timedelta(days=i)).isoformat(),"close":100.0+i*0.6}
            for i in range(120)
        ]
        events = [
            {"result":"候选谷底被跌破","trough_close":100.0,"rebound_start":"2020-03-05","end_date":"2020-04-20"},
            {"result":"正式确认","trough_close":100.0,"rebound_start":"2020-03-05","confirmation_date":"2020-04-25"},
        ]
        result = rebound_rule_confusion(events, history, horizons=(5,))
        row = result["results"][0]
        self.assertEqual(row["episodes"], 2)
        self.assertEqual(row["confusion"]["true_positive"], 1)
        self.assertEqual(row["confusion"]["false_positive"], 1)
        self.assertEqual(row["precision_pct"], 50.0)
        self.assertEqual(row["recall_pct"], 100.0)
        self.assertIn("不在本样本内寻优", result["method"])


    def test_rebound_event_time_split_uses_one_landmark_per_event_and_later_holdout(self):
        from cyb_position_strategy import rebound_event_time_split_validation
        history = [
            {"date":(date(2020,1,1)+timedelta(days=i)).isoformat(),"close":100.0+i*0.6}
            for i in range(220)
        ]
        events = []
        for n in range(10):
            start_i = 60 + n*12
            end_i = start_i + 14
            events.append({
                "result":"正式确认" if n % 2 == 0 else "候选谷底被跌破",
                "rebound_start":history[start_i]["date"],
                "confirmation_date":history[end_i]["date"] if n % 2 == 0 else None,
                "end_date":history[end_i]["date"] if n % 2 else None,
            })
        result = rebound_event_time_split_validation(events, history)
        self.assertEqual(result["total_eligible_episodes"], 10)
        self.assertEqual(result["train"]["episodes"], 7)
        self.assertEqual(result["test"]["episodes"], 3)
        self.assertLess(result["train"]["date_range"]["last_rebound_start"],
                        result["test"]["date_range"]["first_rebound_start"])
        self.assertTrue(all(x["days_from_signal_to_outcome"] == 4 for x in result["records"]))
        self.assertIn("每个反弹事件只取", result["method"])


    def test_event_split_pullback_structure_uses_only_landmark_history(self):
        from cyb_position_strategy import rebound_event_time_split_validation
        closes = [100.0] * 70 + [100.0, 104.0, 110.0, 108.0, 105.0, 106.0, 107.0, 108.0, 107.0, 107.0, 107.0, 107.0, 107.0, 107.0, 107.0, 107.0]
        history = [
            {"date":(date(2020,1,1)+timedelta(days=i)).isoformat(),"close":v}
            for i,v in enumerate(closes)
        ]
        start_i = 70
        end_i = start_i + 15
        event = {
            "result":"正式确认",
            "rebound_start":history[start_i]["date"],
            "confirmation_date":history[end_i]["date"],
            "trough_close":90.0,
        }
        result = rebound_event_time_split_validation([event], history, horizon=10)
        row = result["records"][0]
        self.assertEqual(row["landmark_date"], history[start_i+10]["date"])
        self.assertTrue(row["pullback_observed"])
        self.assertAlmostEqual(row["pullback_depth_pct"], round((1-107/110)*100,2))
        self.assertAlmostEqual(row["pullback_low_vs_trough_pct"], round((105/90-1)*100,2))
        self.assertFalse(row["recovered_75pct_of_pullback"])
        self.assertEqual(row["outcome_date"], history[end_i]["date"])


    def test_rebound_structure_combo_uses_known_trough_and_rebound_start(self):
        from cyb_position_strategy import rebound_event_time_split_validation
        closes = [100.0] * 70 + [100.0, 104.0, 110.0, 108.0, 105.0, 106.0, 107.0, 108.0, 107.0, 109.0, 108.0, 107.0, 107.0, 107.0, 107.0, 107.0]
        history = [
            {"date":(date(2020,1,1)+timedelta(days=i)).isoformat(),"close":v}
            for i,v in enumerate(closes)
        ]
        start_i = 70
        end_i = start_i + 15
        event = {
            "result":"正式确认",
            "rebound_start":history[start_i]["date"],
            "confirmation_date":history[end_i]["date"],
            "trough_close":90.0,
        }
        result = rebound_event_time_split_validation([event], history, horizon=10)
        row = result["records"][0]
        self.assertGreater(row["pullback_low_vs_trough_pct"], 0)
        self.assertGreater(row["pullback_low_vs_rebound_start_pct"], 0)
        self.assertTrue(row["reclaimed_rebound_start_close"])
        self.assertTrue(row["recovered_50pct_of_pullback"])
        self.assertTrue(row["structure_combo_candidate"])

    def test_position_stability_scenarios_do_not_mutate_formal_rule(self):
        from cyb_position_strategy import position_stability_analysis, target_position
        history = [
            {"date": "2024-01-01", "close": 100, "state": "深跌跟踪", "rebound_progress_pct": 32.9},
            {"date": "2024-01-02", "close": 101, "state": "深跌跟踪", "rebound_progress_pct": 33.4},
            {"date": "2024-01-03", "close": 102, "state": "深跌跟踪", "rebound_progress_pct": 33.5},
            {"date": "2024-01-04", "close": 101, "state": "深跌跟踪", "rebound_progress_pct": 33.2},
            {"date": "2024-01-05", "close": 100, "state": "深跌跟踪", "rebound_progress_pct": 32.8},
            {"date": "2024-01-08", "close": 103, "state": "正常观察", "rebound_progress_pct": None},
        ]
        baseline = [target_position(x) for x in history]
        result = position_stability_analysis(history, baseline, cost_bps=10)
        self.assertFalse(result["formal_rule_changed"])
        self.assertEqual([x["scenario"] for x in result["scenarios"]],
                         ["A 现行单日切换", "B 连续2日确认", "C ±0.5个百分点缓冲"])
        self.assertEqual(result["scenarios"][0]["position_change_count"], 3)
        self.assertEqual(result["scenarios"][1]["latest_target_position_pct"], 0.0)
        self.assertEqual(target_position({"state": "深跌跟踪", "rebound_progress_pct": 33.4}), 0.20)

    def test_position_stability_rejects_invalid_parameters(self):
        from cyb_position_strategy import position_stability_analysis
        with self.assertRaises(ValueError):
            position_stability_analysis([{"close": 1}], [0.0], buffer_points=-0.1)


    def test_forward_tracking_records_daily_abc_targets_and_divergence_alert(self):
        import json
        import tempfile
        from update_forward_tracking import update_ledger
        strategy = {
            "data_end": "2026-12-15", "cycle_state": "深跌跟踪",
            "current_target_position_pct": 20,
            "strategy": {"total_return_pct": 12, "max_drawdown_pct": 20, "cagr_pct": 5, "average_exposure_pct": 40, "one_way_turnover_pct": 100},
            "cost_sensitivity": [{"one_way_cost_bps": 10, "total_return_pct": 11}],
            "position_stability_analysis": {"scenarios": [
                {"scenario": "A 现行单日切换", "latest_target_position_pct": 20},
                {"scenario": "B 连续2日确认", "latest_target_position_pct": 10},
                {"scenario": "C ±0.5个百分点缓冲", "latest_target_position_pct": 10},
            ]},
        }
        with tempfile.TemporaryDirectory() as tmp:
            sp, lp = Path(tmp)/"strategy.json", Path(tmp)/"ledger.json"
            sp.write_text(json.dumps(strategy, ensure_ascii=False), encoding="utf-8")
            first = update_ledger(sp, lp)
            snap = first["snapshots"][-1]
            self.assertEqual(snap["position_stability"]["A_formal_pct"], 20)
            self.assertEqual(snap["position_stability"]["B_confirm_2d_pct"], 10)
            self.assertEqual(snap["position_stability"]["C_buffer_pct"], 10)
            self.assertEqual(snap["position_stability"]["divergent_scenarios_vs_formal"], ["B", "C"])
            self.assertEqual(snap["position_stability"]["max_gap_pct_points"], 10)
            strategy["data_end"] = "2026-12-16"
            strategy["current_target_position_pct"] = 10
            strategy["position_stability_analysis"]["scenarios"][1]["latest_target_position_pct"] = 10
            strategy["position_stability_analysis"]["scenarios"][2]["latest_target_position_pct"] = 10
            sp.write_text(json.dumps(strategy, ensure_ascii=False), encoding="utf-8")
            second = update_ledger(sp, lp)
            alert_types = {x["type"] for x in second["snapshots"][-1]["alerts"]}
            self.assertIn("实验档位与正式规则分歧变化", alert_types)
            self.assertEqual(second["snapshot_count"], 2)


    def test_freshness_gate_allows_only_verified_current_data(self):
        from datetime import datetime
        from cyb_freshness_gate import evaluate_freshness
        now = datetime(2026, 12, 18, 20, 0)
        for status in (
            {"freshness_status": "current", "status": "updated"},
            {"freshness_status": "current", "status": "already_current"},
        ):
            decision = evaluate_freshness(status, now)
            self.assertTrue(decision["fresh"])
            self.assertEqual(decision["freshness_gate"], "passed")
            self.assertEqual(decision["strategy_refresh"], "allowed")

    def test_freshness_gate_blocks_stale_and_preserves_last_valid_strategy(self):
        from datetime import datetime
        from cyb_freshness_gate import evaluate_freshness
        after_close = datetime(2026, 12, 18, 20, 0)
        stale = evaluate_freshness({"freshness_status": "stale", "status": "stale_no_new_rows"}, after_close)
        self.assertFalse(stale["fresh"])
        self.assertEqual(stale["freshness_gate"], "blocked")
        self.assertEqual(stale["strategy_refresh"], "skipped_preserve_last_valid")
        self.assertEqual(stale["gate_phase"], "stale_after_close")
        unverified = evaluate_freshness({"freshness_status": "unknown", "status": "calendar_unavailable"}, after_close)
        self.assertFalse(unverified["fresh"])
        self.assertEqual(unverified["strategy_refresh"], "skipped_preserve_last_valid")
        self.assertEqual(unverified["gate_phase"], "calendar_or_source_unverified")

    def test_freshness_gate_marks_preclose_stale_as_awaiting_close(self):
        from datetime import datetime
        from cyb_freshness_gate import evaluate_freshness
        decision = evaluate_freshness({"freshness_status": "stale", "status": "stale_no_new_rows"}, datetime(2026, 12, 18, 16, 0))
        self.assertFalse(decision["fresh"])
        self.assertEqual(decision["gate_phase"], "awaiting_close")


    def test_update_status_distinguishes_stale_noop_from_current(self):
        from update_cyb_data import classify_update_status
        self.assertEqual(classify_update_status(0, 1), "stale_no_new_rows")
        self.assertEqual(classify_update_status(0, 0), "already_current")
        self.assertEqual(classify_update_status(3, 1), "updated")
        self.assertEqual(classify_update_status(0, None), "calendar_unavailable")

    def test_preclose_freshness_cutoff_uses_previous_completed_session(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from update_cyb_data import expected_data_cutoff_date
        china = ZoneInfo("Asia/Shanghai")
        self.assertEqual(
            expected_data_cutoff_date(datetime(2026, 12, 23, 1, 37, tzinfo=china)).isoformat(),
            "2026-12-22",
        )
        self.assertEqual(
            expected_data_cutoff_date(datetime(2026, 12, 23, 17, 59, tzinfo=china)).isoformat(),
            "2026-12-22",
        )
        self.assertEqual(
            expected_data_cutoff_date(datetime(2026, 12, 23, 18, 0, tzinfo=china)).isoformat(),
            "2026-12-23",
        )


if __name__ == "__main__":
    unittest.main()
