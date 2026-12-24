"""V1.1.9 causal bottom-path comparison and post-confirmation persistence audit."""


def bottom_pathway_comparison_audit(weekly_states, regime_states=None, horizons=(13, 26, 52), state_machine_events=None):
    """Compare base and early-exhaustion paths; future data is retrospective only."""
    regimes = {x["date"]: x.get("regime", "unresolved_transition")
               for x in (regime_states or [])}
    rows = list(weekly_states)
    dates = [x["date"] for x in rows]
    close = [float(x["close"]) for x in rows]

    if state_machine_events is not None:
        state_events = {x["base_candidate_date"]: x for x in state_machine_events}
        base_indices = [dates.index(day) for day in state_events if day in dates]
    else:
        state_events = {}
        base_indices = []
        last = -10_000
        for i, row in enumerate(rows):
            if row.get("bottom_base_candidate") and i - last > 26:
                base_indices.append(i)
                last = i

    # Independent early-warning cohort; exclude only near-duplicates of a base candidate.
    exhaustion_indices = []
    last = -10_000
    for i, row in enumerate(rows):
        if not row.get("downside_exhaustion_candidate"):
            continue
        if any(abs(i - j) <= 8 for j in base_indices):
            continue
        if i - last > 26:
            exhaustion_indices.append(i)
            last = i

    def analyze(i, cohort, state_event=None):
        row = rows[i]
        state_event = state_event or {}
        anchor = float(row.get("rolling_26w_low_close") or close[i])
        peak = close[i]
        rebound_i = retest_i = None
        reversal_i = dates.index(state_event["reversal_watch_date"]) if state_event.get("reversal_watch_date") in dates else None
        confirm_i = dates.index(state_event["bull_confirmation_date"]) if state_event.get("bull_confirmation_date") in dates else None
        for j in range(i + 1, min(len(rows), i + 53)):
            peak = max(peak, close[j])
            if reversal_i is None and rows[j].get("trend_reversal_watch"):
                reversal_i = j
            if confirm_i is None and rows[j].get("bull_trend_confirmed"):
                confirm_i = j
            if rebound_i is None and close[j] >= anchor * 1.08:
                rebound_i = j
            if (rebound_i is not None and retest_i is None
                    and (reversal_i is None or j < reversal_i)
                    and (confirm_i is None or j < confirm_i)
                    and close[j] <= peak * 0.95):
                retest_i = j

        status = str(state_event.get("status", ""))
        if rebound_i is None:
            path = "no_8pct_rebound"
        elif retest_i is None and (reversal_i is not None or confirm_i is not None):
            path = "v_shaped_or_direct_recovery"
        elif retest_i is not None and state_event.get("retest_defended") is True:
            path = "retest_defended_then_confirmed" if status == "bull_confirmed" else (
                "retest_defended_then_failed" if status.startswith("failed") else "retest_defended_unresolved")
        elif retest_i is not None and status.startswith("failed"):
            path = "retest_failed_or_revoked"
        elif retest_i is not None:
            path = "retest_structure_unconfirmed"
        else:
            path = "rebound_without_confirmation"

        signal = row
        event = {
            "candidate_type": cohort,
            "candidate_date": dates[i],
            "candidate_close": round(close[i], 3),
            "anchor_low": round(anchor, 3),
            "regime_at_candidate_for_attribution_only": regimes.get(dates[i], "unresolved_transition"),
            "path_classification_retrospective_only": path,
            "state_machine_status": state_event.get("status"),
            "state_machine_failure_reason": state_event.get("failure_reason"),
            "rebound_date": dates[rebound_i] if rebound_i is not None else None,
            "retest_date": dates[retest_i] if retest_i is not None else None,
            "reversal_watch_date": dates[reversal_i] if reversal_i is not None else None,
            "bull_confirmation_date": dates[confirm_i] if confirm_i is not None else None,
            "signal_time_structure": {
                key: signal.get(key) for key in (
                    "drawdown_from_52w_high_pct", "weeks_since_26w_low",
                    "current_4w_return_pct", "previous_4w_return_pct",
                    "recent_8w_volatility_pct", "volatility_ratio",
                    "ma20", "ma40", "ma60", "ma20_rising_4w",
                    "strict_bull_structure", "bull_confirmation_run_weeks"
                )
            },
            "forward_after_confirmation": {}
        }
        if confirm_i is not None:
            base = close[confirm_i]
            future = close[confirm_i + 1:]
            for h in horizons:
                sample = future[:h]
                complete = len(sample) == h
                event["forward_after_confirmation"][str(h)] = {
                    "complete": complete,
                    "observed_weeks": len(sample),
                    "return_pct": round((sample[-1] / base - 1) * 100, 2) if complete else None,
                    "mfe_pct": round((max(sample) / base - 1) * 100, 2) if sample else None,
                    "mae_pct": round((min(sample) / base - 1) * 100, 2) if sample else None,
                    "below_ma40_weeks": sum(
                        1 for k, value in enumerate(sample, confirm_i + 1)
                        if rows[k].get("ma40") is not None and value < float(rows[k]["ma40"])
                    )
                }
        return event

    base_events = [analyze(i, "bottom_base_candidate", state_events.get(dates[i]))
                   for i in base_indices]
    exhaustion_events = [analyze(i, "downside_exhaustion_candidate")
                         for i in exhaustion_indices]
    all_events = base_events + exhaustion_events

    def count_paths(events):
        counts = {}
        for event in events:
            key = event["path_classification_retrospective_only"]
            counts[key] = counts.get(key, 0) + 1
        return counts

    case_2021 = next((x for x in base_events if x["candidate_date"] == "2021-03-19"), None)
    case_2024 = next((x for x in base_events if x["candidate_date"] == "2024-04-03"), None)
    return {
        "version": "1.1.9",
        "method": "两类候选并行：底部构筑候选沿用V1.1.8唯一状态机事件；下跌衰竭候选独立分组，探索较早V形/直接恢复路径。路径分类使用候选日之后价格，仅作事后归因；信号时结构只使用当周可见数据。",
        "candidate_event_count": len(all_events),
        "bottom_base_candidate_count": len(base_events),
        "early_exhaustion_candidate_count": len(exhaustion_events),
        "path_counts_retrospective_only": count_paths(all_events),
        "bottom_base_path_counts": count_paths(base_events),
        "early_exhaustion_path_counts": count_paths(exhaustion_events),
        "events": all_events,
        "2021_vs_2024_case_comparison": {
            "2021-03-19": case_2021,
            "2024-04-03": case_2024,
            "comparison_available": bool(case_2021 and case_2024)
        },
        "v_shape_path_observed": any(x["path_classification_retrospective_only"] == "v_shaped_or_direct_recovery" for x in exhaustion_events),
        "causal_signal_time_features_only": True,
        "future_data_used_only_for_path_and_forward_attribution": True,
        "research_only": True,
        "limitations": [
            "路径分类是事后诊断，不可当作实时信号或成功率。",
            "下跌衰竭候选与底部构筑候选是不同成熟度的观察队列，不可直接混合计算成功率。",
            "13/26/52周未满期限标记为不完整，不外推。",
            "事件之间可能属于同一宏观周期，不是独立统计样本。",
            "不接入策略A、正式六阶段、仓位阈值或cron。"
        ]
    }
