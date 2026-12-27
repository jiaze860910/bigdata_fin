"""Start-date and warmup-length sensitivity audit for the research-only weekly direction-lock state machine."""
from datetime import date

DEFAULT_START_DATES = (
    "2013-01-01", "2014-01-01", "2015-06-12", "2016-01-01",
    "2018-01-01", "2019-01-01", "2020-01-01", "2021-08-06",
    "2022-01-01", "2023-01-01", "2024-09-13", "2025-01-01",
    "2026-01-01", "2026-10-01", "2026-11-01", "2026-12-01",
)
DEFAULT_WARMUP_WINDOWS = tuple(range(13, 41)) + (52, 78, 104)


def _replay(weekly, bull, bear, start_index, initial_direction=None, stop_index=None):
    direction, transitions = initial_direction, []
    end = len(weekly) if stop_index is None else min(stop_index, len(weekly))
    for i in range(max(0, start_index), end):
        d, close = weekly[i]
        key = d.isoformat()
        b, s = bull.get(key, False), bear.get(key, False)
        if b and s:
            continue
        if b and direction != "bull":
            transitions.append({"date": key, "from": direction, "to": "bull",
                                "close": round(float(close), 3)})
            direction = "bull"
        elif s and direction != "bear":
            transitions.append({"date": key, "from": direction, "to": "bear",
                                "close": round(float(close), 3)})
            direction = "bear"
    return direction, transitions



def dense_rolling_start_date_audit(weekly, rolling_audit, bear_rule_audit,
                                   warmup_windows=tuple(range(13, 105))):
    """Stress every observed weekly start date; retain only aggregate and failure details."""
    weekly = sorted(list(weekly or []), key=lambda x: x[0])
    bull = {x["date"]: bool(x.get("bull_confirmed"))
            for x in (rolling_audit or {}).get("weekly_states", [])}
    bear = {x["date"]: bool(x.get("low_break_plus_strict"))
            for x in (bear_rule_audit or {}).get("weekly_states", [])}
    _, baseline = _replay(weekly, bull, bear, 0)
    windows = tuple(sorted({int(x) for x in warmup_windows if int(x) >= 0}))
    baseline_keys = [(x["date"], x["to"]) for x in baseline]
    rows = []
    for index, (start_date, _) in enumerate(weekly):
        start_key = start_date.isoformat()
        baseline_direction = None
        for event in baseline:
            if event["date"] < start_key:
                baseline_direction = event["to"]
            else:
                break
        future_keys = [(x["date"], x["to"]) for x in baseline if x["date"] >= start_key]
        for window in windows:
            warm_index = max(0, index - window)
            seeded, _ = _replay(weekly, bull, bear, warm_index, stop_index=index)
            latest, after = _replay(weekly, bull, bear, index, initial_direction=seeded)
            actual_keys = [(x["date"], x["to"]) for x in after]
            direction_ok = seeded == baseline_direction
            transitions_ok = actual_keys == future_keys
            latest_ok = latest == (baseline[-1]["to"] if baseline else None)
            if not (direction_ok and transitions_ok and latest_ok):
                rows.append({
                    "start_date": start_key, "warmup_weeks": window,
                    "baseline_direction": baseline_direction,
                    "recovered_direction": seeded,
                    "direction_match": direction_ok,
                    "transition_dates_match": transitions_ok,
                    "extra_transitions": [x for x in actual_keys if x not in future_keys],
                    "missing_transitions": [x for x in future_keys if x not in actual_keys],
                    "latest_direction_match": latest_ok,
                })
    summary = {}
    for window in windows:
        failures = [x for x in rows if x["warmup_weeks"] == window]
        summary[str(window)] = {
            "warmup_weeks": window,
            "start_dates_tested": len(weekly),
            "fully_matching_start_dates": len(weekly) - len(failures),
            "failed_start_dates": len(failures),
            "direction_mismatch_count": sum(not x["direction_match"] for x in failures),
            "transition_mismatch_count": sum(not x["transition_dates_match"] for x in failures),
            "failure_examples": failures[:12],
        }
    shortest = next((w for w in windows
                     if summary[str(w)]["fully_matching_start_dates"] == len(weekly)), None)
    return {
        "start_date_method": "every observed weekly bar",
        "start_dates_tested": len(weekly),
        "tested_warmup_windows_weeks": list(windows),
        "warmup_window_summary": summary,
        "shortest_fully_matching_window_weeks": shortest,
        "failure_rows_retained": len(rows),
        "failure_rows": rows,
        "research_only": True,
    }

def direction_lock_start_date_sensitivity(
    weekly, rolling_audit, bear_rule_audit, start_dates=DEFAULT_START_DATES,
    warmup_weeks=40, warmup_windows=DEFAULT_WARMUP_WINDOWS,
):
    weekly = sorted(list(weekly or []), key=lambda x: x[0])
    bull = {x["date"]: bool(x.get("bull_confirmed"))
            for x in (rolling_audit or {}).get("weekly_states", [])}
    bear = {x["date"]: bool(x.get("low_break_plus_strict"))
            for x in (bear_rule_audit or {}).get("weekly_states", [])}
    baseline_direction, baseline_transitions = _replay(weekly, bull, bear, 0)
    windows = tuple(sorted({int(x) for x in warmup_windows if int(x) >= 0}))
    results = []

    for raw_start in start_dates:
        start = date.fromisoformat(raw_start)
        index = next((i for i, (d, _) in enumerate(weekly) if d >= start), len(weekly))
        if index >= len(weekly):
            continue
        actual_start = weekly[index][0].isoformat()
        reset_direction, reset_after = _replay(weekly, bull, bear, index)
        baseline_at_start = None
        for event in baseline_transitions:
            if event["date"] < actual_start:
                baseline_at_start = event["to"]
            else:
                break
        baseline_future = [x for x in baseline_transitions if x["date"] >= actual_start]
        baseline_keys = [(x["date"], x["to"]) for x in baseline_future]
        reset_keys = [(x["date"], x["to"]) for x in reset_after]
        reset_extra = [x for x in reset_after if (x["date"], x["to"]) not in baseline_keys]
        window_results = {}

        for window in windows:
            warm_index = max(0, index - window)
            warm_direction, _ = _replay(weekly, bull, bear, warm_index, stop_index=index)
            latest, after = _replay(weekly, bull, bear, index, initial_direction=warm_direction)
            keys = [(x["date"], x["to"]) for x in after]
            extra = [x for x in keys if x not in baseline_keys]
            missing = [x for x in baseline_keys if x not in keys]
            window_results[str(window)] = {
                "warmup_start_date": weekly[warm_index][0].isoformat(),
                "warmup_weeks_available": index - warm_index,
                "direction_at_start": warm_direction,
                "direction_matches_baseline_at_start": warm_direction == baseline_at_start,
                "latest_direction": latest,
                "latest_direction_matches_full_history": latest == baseline_direction,
                "future_transition_dates_match": keys == baseline_keys,
                "future_transition_count": len(after),
                "extra_transitions": extra,
                "missing_transitions": missing,
                "transitions": after,
            }

        results.append({
            "requested_start_date": raw_start,
            "actual_start_date": actual_start,
            "baseline_direction_at_start": baseline_at_start,
            "reset_at_start": {"latest_direction": reset_direction,
                               "transition_count_after_start": len(reset_after),
                               "transitions": reset_after},
            "reset_extra_initialization_events": reset_extra,
            "reset_matches_baseline_future_dates": reset_keys == baseline_keys,
            "warmup_window_results": window_results,
        })

    dense_audit = dense_rolling_start_date_audit(weekly, rolling_audit, bear_rule_audit,
                                               warmup_windows=tuple(range(13, 105)))
    summary = {}
    for window in windows:
        rows = [x["warmup_window_results"][str(window)] for x in results]
        summary[str(window)] = {
            "warmup_weeks": window, "scenario_count": len(rows),
            "start_direction_match_count": sum(x["direction_matches_baseline_at_start"] for x in rows),
            "future_transition_match_count": sum(x["future_transition_dates_match"] for x in rows),
            "latest_direction_match_count": sum(x["latest_direction_matches_full_history"] for x in rows),
            "scenarios_with_extra_transitions": sum(bool(x["extra_transitions"]) for x in rows),
            "scenarios_with_missing_transitions": sum(bool(x["missing_transitions"]) for x in rows),
            "extra_transition_count": sum(len(x["extra_transitions"]) for x in rows),
            "missing_transition_count": sum(len(x["missing_transitions"]) for x in rows),
            "fully_matching_scenarios": sum(
                x["direction_matches_baseline_at_start"] and
                x["future_transition_dates_match"] and
                x["latest_direction_matches_full_history"] for x in rows),
        }

    return {
        "version": "1.2.0",
        "as_of_date": weekly[-1][0].isoformat() if weekly else None,
        "full_history_latest_direction": baseline_direction,
        "full_history_transition_dates": [x["date"] for x in baseline_transitions],
        "full_history_transition_count": len(baseline_transitions),
        "tested_warmup_windows_weeks": list(windows),
        "warmup_window_summary": summary,
        "dense_rolling_start_date_audit": dense_audit,
        "start_date_scenarios": results,
        "scenario_count": len(results),
        "reset_scenarios_with_extra_initialization": sum(bool(x["reset_extra_initialization_events"]) for x in results),
        "reset_extra_initialization_event_count": sum(len(x["reset_extra_initialization_events"]) for x in results),
        "default_40_week_compatibility": {
            "warmup_weeks": int(warmup_weeks), "summary": summary.get(str(int(warmup_weeks)))},
        "state_persistence_requirement": (
            "方向锁定是有记忆的状态机。短窗口重放若丢失此前方向状态，可能把首次信号"
            "误记为新切换；正式运行应持久保存方向状态，或从足够完整的历史因果数据重建。"),
        "causal_signal_flags_reused": True, "indicator_rules_changed": False,
        "retrospective_labels_used_for_signal_generation": False, "research_only": True,
        "limitations": [
            "本测试改变状态机回放起点，不重新计算指标；不等同于完全没有历史数据的新市场初始化。",
            "逐周起点压力测试及13至104周预热窗口比较仅覆盖当前历史样本，不构成正式预热长度标准。",
            "即使某窗口在16个历史起点全部匹配，也不保证其他市场阶段或未来数据上普遍成立。",
            "事件数量和窗口匹配数不代表准确率、成功率或统计概率。",
            "正式运行优先持久化方向状态；历史重建方案仍需单独审查。",
            "结果不修改Strategy A、正式六阶段、仓位阈值或Cron。",
        ],
    }


def replay_with_seed(weekly, bull, bear, start_index, initial_direction):
    return _replay(weekly, bull, bear, start_index, initial_direction=initial_direction)
