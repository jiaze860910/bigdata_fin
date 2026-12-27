"""Start-date sensitivity audit for the research-only weekly direction-lock state machine.

Signal flags are generated once with the existing causal weekly rules. This module
changes only the state-machine replay start, not indicator definitions or thresholds.
"""
from datetime import date, timedelta


DEFAULT_START_DATES = (
    "2013-01-01", "2014-01-01", "2015-06-12", "2016-01-01",
    "2018-01-01", "2019-01-01", "2020-01-01", "2021-08-06",
    "2022-01-01", "2023-01-01", "2024-09-13", "2025-01-01",
    "2026-01-01", "2026-10-01", "2026-11-01", "2026-12-01",
)


def direction_lock_start_date_sensitivity(weekly, rolling_audit, bear_rule_audit,
                                           start_dates=DEFAULT_START_DATES,
                                           warmup_weeks=40):
    weekly = sorted(list(weekly or []), key=lambda x: x[0])
    bull = {x["date"]: bool(x.get("bull_confirmed"))
            for x in (rolling_audit or {}).get("weekly_states", [])}
    bear = {x["date"]: bool(x.get("low_break_plus_strict"))
            for x in (bear_rule_audit or {}).get("weekly_states", [])}

    def replay(from_index, stop_index=None):
        direction = None
        transitions = []
        end = len(weekly) if stop_index is None else min(stop_index, len(weekly))
        for i in range(max(0, from_index), end):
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

    baseline_direction, baseline_transitions = replay(0)
    baseline_by_date = {x["date"]: x for x in baseline_transitions}
    results = []
    for raw_start in start_dates:
        start = date.fromisoformat(raw_start)
        index = next((i for i, (d, _) in enumerate(weekly) if d >= start), len(weekly))
        if index >= len(weekly):
            continue
        actual_start = weekly[index][0].isoformat()
        reset_direction, reset_transitions = replay(index)
        reset_after = [x for x in reset_transitions if x["date"] >= actual_start]

        warm_index = max(0, index - max(0, int(warmup_weeks)))
        warm_direction, warm_transitions = replay(warm_index, index)
        warmup_initial_direction = warm_direction
        warm_final_direction, warm_after_transitions = replay_with_seed(
            weekly, bull, bear, index, warmup_initial_direction)
        baseline_at_start = None
        for event in baseline_transitions:
            if event["date"] < actual_start:
                baseline_at_start = event["to"]
            else:
                break
        baseline_future = [x for x in baseline_transitions if x["date"] >= actual_start]
        baseline_future_keys = {(x["date"], x["to"]) for x in baseline_future}
        reset_extra_initialization_events = [
            x for x in reset_after if (x["date"], x["to"]) not in baseline_future_keys
        ]
        warmup_direction_matches_baseline_at_start = (
            warmup_initial_direction == baseline_at_start
        )

        results.append({
            "requested_start_date": raw_start,
            "actual_start_date": actual_start,
            "baseline_direction_at_start": baseline_at_start,
            "reset_at_start": {
                "latest_direction": reset_direction,
                "transition_count_after_start": len(reset_after),
                "transitions": reset_after,
                "initialization_only_first_transition": bool(reset_after),
            },
            "warmup_40_weeks": {
                "warmup_start_date": weekly[warm_index][0].isoformat(),
                "warmup_initial_direction_at_start": warmup_initial_direction,
                "latest_direction": warm_final_direction,
                "transition_count_after_start": len(warm_after_transitions),
                "transitions": warm_after_transitions,
            },
            "baseline_future_transitions": baseline_future,
            "reset_extra_initialization_events": reset_extra_initialization_events,
            "reset_matches_baseline_future_dates": (
                [x["date"] for x in reset_after] == [x["date"] for x in baseline_future]),
            "warmup_direction_matches_baseline_at_start": warmup_direction_matches_baseline_at_start,
            "warmup_matches_baseline_future_dates": (
                [x["date"] for x in warm_after_transitions] ==
                [x["date"] for x in baseline_future]),
            "reset_latest_matches_full_history": reset_direction == baseline_direction,
            "warmup_latest_matches_full_history": warm_final_direction == baseline_direction,
        })

    return {
        "version": "1.0.0",
        "as_of_date": weekly[-1][0].isoformat() if weekly else None,
        "full_history_latest_direction": baseline_direction,
        "full_history_transition_dates": [x["date"] for x in baseline_transitions],
        "full_history_transition_count": len(baseline_transitions),
        "warmup_weeks": int(warmup_weeks),
        "start_date_scenarios": results,
        "reset_latest_match_count": sum(x["reset_latest_matches_full_history"] for x in results),
        "warmup_latest_match_count": sum(x["warmup_latest_matches_full_history"] for x in results),
        "reset_scenarios_with_extra_initialization": sum(
            bool(x["reset_extra_initialization_events"]) for x in results),
        "reset_extra_initialization_event_count": sum(
            len(x["reset_extra_initialization_events"]) for x in results),
        "warmup_initial_direction_match_count": sum(
            x["warmup_direction_matches_baseline_at_start"] for x in results),
        "warmup_future_transition_match_count": sum(
            x["warmup_matches_baseline_future_dates"] for x in results),
        "scenario_count": len(results),
        "state_persistence_requirement": (
            "方向锁定是有记忆的状态机。短窗口重放若丢失此前方向状态，可能把首次信号"
            "误记为新切换；40周预热只能恢复窗口内出现过的方向确认，不能保证恢复更早建立且"
            "长期未被反向确认的状态。正式运行应持久保存方向状态，或从足够完整的历史因果数据重建。"
        ),
        "causal_signal_flags_reused": True,
        "indicator_rules_changed": False,
        "retrospective_labels_used_for_signal_generation": False,
        "research_only": True,
        "limitations": [
            "本测试改变状态机回放起点，不重新计算指标；不等同于完全没有历史数据的新市场初始化。",
            "40周预热用于检验有限历史窗口的状态恢复能力，不是推荐的正式预热长度。",
            "历史方向状态的持久化/重建策略需与正式系统实现分开审查。",
            "结果不构成准确率或概率，不修改Strategy A、正式六阶段、仓位阈值或Cron。",
        ],
    }


def replay_with_seed(weekly, bull, bear, start_index, initial_direction):
    direction = initial_direction
    transitions = []
    for i in range(start_index, len(weekly)):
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
