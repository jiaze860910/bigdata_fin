"""Causal bottom-to-bull reversal state machine; research-only."""
from statistics import mean


def bottom_reversal_state_machine_audit(
    weekly_states, regime_states=None, rebound_pct=0.08, pullback_pct=0.05,
    anchor_tolerance_pct=0.02, min_rebound_weeks=3, max_retest_weeks=26,
    candidate_grace_weeks=3, max_reversal_watch_weeks=26, horizons=(13, 26, 52)
):
    """Run a strictly causal weekly sequence from downside exhaustion to bull confirmation."""
    if not 0 < rebound_pct < 1 or not 0 < pullback_pct < 1:
        raise ValueError("rebound and pullback thresholds must be between 0 and 1")
    if not 0 <= anchor_tolerance_pct < 0.2:
        raise ValueError("anchor tolerance must be in [0, 0.2)")
    if (min_rebound_weeks < 1 or max_retest_weeks < 1 or candidate_grace_weeks < 1
            or max_reversal_watch_weeks < 1):
        raise ValueError("week parameters must be positive")
    if any(h < 1 for h in horizons):
        raise ValueError("forward horizons must be positive")

    regime_by_date = {x["date"]: x.get("regime", "unresolved_transition")
                      for x in (regime_states or [])}
    state = "bear_trend"
    rows, transitions, events = [], [], []
    active_event = None
    anchor = peak = retest_low = None
    base_index = None
    inactive_weeks = 0
    reversal_watch_index = None
    previous_close = None

    def transition(day, new_state, reason, close):
        nonlocal state
        if new_state == state:
            return
        transitions.append({"date": day, "from": state, "to": new_state,
                            "reason": reason, "close": round(float(close), 3)})
        state = new_state

    for i, row in enumerate(weekly_states):
        day = row["date"]
        close = float(row["close"])
        exhaustion = bool(row.get("downside_exhaustion_candidate"))
        base = bool(row.get("bottom_base_candidate"))
        reversal = bool(row.get("trend_reversal_watch"))
        bull = bool(row.get("bull_trend_confirmed"))
        bearish_structure = bool(
            row.get("ma20") is not None and row.get("ma40") is not None
            and close < float(row["ma20"]) < float(row["ma40"])
            and not row.get("ma20_rising_4w", False)
        )
        reason = None

        if state == "bear_trend":
            if base:
                anchor = float(row["rolling_26w_low_close"]) if row.get("rolling_26w_low_close") else None
                peak = close
                retest_low = None
                base_index = i
                active_event = {
                    "base_candidate_date": day, "base_candidate_close": round(close, 3),
                    "anchor_low": round(anchor, 3) if anchor else None,
                    "regime_at_signal": regime_by_date.get(day, "unresolved_transition"),
                    "rebound_date": None, "retest_start_date": None,
                    "retest_confirm_date": None, "retest_defended": None,
                    "higher_low": None, "reversal_watch_date": None,
                    "bull_confirmation_date": None, "failure_date": None,
                    "failure_reason": None, "status": "base_candidate_open"
                }
                events.append(active_event)
                transition(day, "base_watch", "bottom_base_candidate", close)
                reason = "bottom_base_candidate"
            elif exhaustion:
                inactive_weeks = 0
                transition(day, "exhaustion_watch", "downside_exhaustion_candidate", close)
                reason = "downside_exhaustion_candidate"

        elif state == "exhaustion_watch":
            if base:
                anchor = float(row["rolling_26w_low_close"]) if row.get("rolling_26w_low_close") else None
                peak = close
                retest_low = None
                base_index = i
                active_event = {
                    "base_candidate_date": day, "base_candidate_close": round(close, 3),
                    "anchor_low": round(anchor, 3) if anchor else None,
                    "regime_at_signal": regime_by_date.get(day, "unresolved_transition"),
                    "rebound_date": None, "retest_start_date": None,
                    "retest_confirm_date": None, "retest_defended": None,
                    "higher_low": None, "reversal_watch_date": None,
                    "bull_confirmation_date": None, "failure_date": None,
                    "failure_reason": None, "status": "base_candidate_open"
                }
                events.append(active_event)
                transition(day, "base_watch", "bottom_base_candidate", close)
                reason = "bottom_base_candidate"
                inactive_weeks = 0
            elif exhaustion:
                inactive_weeks = 0
            else:
                inactive_weeks += 1
                if inactive_weeks >= candidate_grace_weeks:
                    transition(day, "bear_trend", "exhaustion_candidate_revoked", close)
                    reason = "candidate_revoked"

        elif state in ("base_watch", "rebound_watch", "retest_watch"):
            if active_event is None or anchor is None:
                transition(day, "bear_trend", "missing_bottom_anchor", close)
                reason = "missing_bottom_anchor"
            elif base_index is not None and i - base_index > max_retest_weeks:
                active_event.update({"status": "failed_timeout", "failure_date": day,
                                     "failure_reason": "retest_sequence_timeout"})
                transition(day, "bear_trend", "retest_sequence_timeout", close)
                reason = "retest_sequence_timeout"
                active_event = None
            elif close < anchor * (1 - anchor_tolerance_pct):
                if active_event is not None:
                    active_event.update({"status": "failed_anchor_break", "failure_date": day,
                                         "failure_reason": "prior_low_broken"})
                transition(day, "bear_trend", "prior_low_broken", close)
                reason = "prior_low_broken"
                active_event = None
                anchor = peak = retest_low = None
                base_index = None
            elif state == "base_watch":
                peak = max(float(peak or close), close)
                if close >= anchor * (1 + rebound_pct) and base_index is not None and i - base_index >= min_rebound_weeks:
                    active_event["rebound_date"] = day
                    active_event["rebound_peak_close"] = round(peak, 3)
                    transition(day, "rebound_watch", "rebound_threshold_reached", close)
                    reason = "rebound_threshold_reached"
            elif state == "rebound_watch":
                peak = max(float(peak or close), close)
                if close <= peak * (1 - pullback_pct):
                    retest_low = close
                    active_event["retest_start_date"] = day
                    active_event["retest_low_close"] = round(close, 3)
                    transition(day, "retest_watch", "pullback_to_retest_zone", close)
                    reason = "pullback_to_retest_zone"
            elif state == "retest_watch":
                retest_low = min(float(retest_low), close)
                active_event["retest_low_close"] = round(retest_low, 3)
                if previous_close is not None and close > previous_close:
                    defended = retest_low >= anchor * (1 - anchor_tolerance_pct)
                    higher = retest_low > anchor
                    active_event.update({
                        "retest_confirm_date": day, "retest_defended": defended,
                        "higher_low": higher,
                        "retest_to_anchor_pct": round((retest_low / anchor - 1) * 100, 2),
                    })
                    if defended:
                        active_event["status"] = "retest_defended"
                        transition(day, "retest_defended", "prior_low_defended", close)
                        reason = "prior_low_defended"
                    else:
                        active_event.update({"status": "failed_anchor_break", "failure_date": day,
                                             "failure_reason": "prior_low_not_defended"})
                        transition(day, "bear_trend", "prior_low_not_defended", close)
                        reason = "prior_low_not_defended"
                        active_event = None

        elif state == "retest_defended":
            if active_event is not None and reversal:
                active_event["reversal_watch_date"] = day
                reversal_watch_index = i
                transition(day, "reversal_watch", "trend_repair_after_defended_retest", close)
                reason = "trend_repair_after_defended_retest"
            elif active_event is not None and anchor is not None and close < anchor * (1 - anchor_tolerance_pct):
                active_event.update({"status": "failed_after_retest", "failure_date": day,
                                     "failure_reason": "anchor_lost_after_retest"})
                transition(day, "bear_trend", "anchor_lost_after_retest", close)
                reason = "anchor_lost_after_retest"
                active_event = None

        elif state == "reversal_watch":
            if bull and active_event is not None:
                active_event["bull_confirmation_date"] = day
                active_event["status"] = "bull_confirmed"
                transition(day, "bull_confirmed", "strict_weekly_bull_structure", close)
                reason = "strict_weekly_bull_structure"
            elif active_event is not None and anchor is not None and close < anchor * (1 - anchor_tolerance_pct):
                active_event.update({"status": "failed_reversal", "failure_date": day,
                                     "failure_reason": "anchor_lost_during_reversal"})
                transition(day, "bear_trend", "anchor_lost_during_reversal", close)
                reason = "anchor_lost_during_reversal"
                active_event = None
            elif (active_event is not None and reversal_watch_index is not None
                  and i - reversal_watch_index > max_reversal_watch_weeks):
                active_event.update({"status": "failed_reversal_timeout", "failure_date": day,
                                     "failure_reason": "reversal_confirmation_timeout"})
                transition(day, "bear_trend", "reversal_confirmation_timeout", close)
                reason = "reversal_confirmation_timeout"
                active_event = None

        elif state == "bull_confirmed":
            if bearish_structure:
                transition(day, "bear_trend", "weekly_bear_structure_reappeared", close)
                reason = "weekly_bear_structure_reappeared"
                active_event = None
                anchor = peak = retest_low = None
                base_index = None

        rows.append({
            "date": day, "close": round(close, 3), "state": state,
            "transition_reason": reason, "bottom_base_candidate": base,
            "downside_exhaustion_candidate": exhaustion,
            "trend_reversal_watch": reversal, "bull_trend_confirmed": bull,
            "regime_at_date_for_attribution_only": regime_by_date.get(day, "unresolved_transition")
        })
        previous_close = close

    date_index = {x["date"]: i for i, x in enumerate(weekly_states)}
    for event in events:
        base_i = date_index[event["base_candidate_date"]]
        for milestone, day_key in (
            ("rebound", "rebound_date"), ("retest", "retest_confirm_date"),
            ("reversal_watch", "reversal_watch_date"), ("bull_confirmation", "bull_confirmation_date"),
            ("failure", "failure_date")
        ):
            milestone_day = event.get(day_key)
            event["weeks_base_to_" + milestone] = (
                date_index[milestone_day] - base_i if milestone_day in date_index else None
            )
        for milestone, day_key in (
            ("base_candidate", "base_candidate_date"), ("retest", "retest_confirm_date"),
            ("reversal_watch", "reversal_watch_date"), ("bull_confirmation", "bull_confirmation_date")
        ):
            day = event.get(day_key)
            if not day:
                event.setdefault("forward", {})[milestone] = {
                    str(h): {"complete": False, "observed_weeks": 0, "return_pct": None}
                    for h in horizons
                }
                continue
            idx = next(k for k, x in enumerate(weekly_states) if x["date"] == day)
            base_close = float(weekly_states[idx]["close"])
            future = weekly_states[idx + 1:]
            result = {}
            for h in horizons:
                sample = future[:h]
                complete = len(sample) == h
                result[str(h)] = {
                    "complete": complete, "observed_weeks": len(sample),
                    "return_pct": round((float(sample[-1]["close"]) / base_close - 1) * 100, 2)
                    if complete else None,
                    "mfe_pct": round((max(float(x["close"]) for x in sample) / base_close - 1) * 100, 2)
                    if sample else None,
                    "mae_pct": round((min(float(x["close"]) for x in sample) / base_close - 1) * 100, 2)
                    if sample else None
                }
            event.setdefault("forward", {})[milestone] = result

    counts = {}
    for item in rows:
        counts[item["state"]] = counts.get(item["state"], 0) + 1
    transition_counts = {}
    for item in transitions:
        key = item["from"] + "->" + item["to"]
        transition_counts[key] = transition_counts.get(key, 0) + 1
    by_regime = {}
    for event in events:
        bucket = by_regime.setdefault(event["regime_at_signal"], {
            "base_candidate_events": 0, "retest_defended_events": 0,
            "reversal_watch_events": 0, "bull_confirmed_events": 0,
            "failed_events": 0
        })
        bucket["base_candidate_events"] += 1
        bucket["retest_defended_events"] += int(event.get("retest_defended") is True)
        bucket["reversal_watch_events"] += int(event.get("reversal_watch_date") is not None)
        bucket["bull_confirmed_events"] += int(event.get("bull_confirmation_date") is not None)
        bucket["failed_events"] += int(event.get("status", "").startswith("failed"))
    summary = {
        "base_candidate_events": len(events),
        "retest_defended_events": sum(x.get("retest_defended") is True for x in events),
        "higher_low_events": sum(x.get("higher_low") is True for x in events),
        "reversal_watch_events": sum(x.get("reversal_watch_date") is not None for x in events),
        "bull_confirmed_events": sum(x.get("bull_confirmation_date") is not None for x in events),
        "failed_events": sum(x.get("status", "").startswith("failed") for x in events),
        "open_events": sum(x.get("status") == "base_candidate_open" for x in events),
        "by_regime_at_candidate": by_regime
    }
    return {
        "method": "逐周因果状态机：下跌衰竭→底部构筑候选→反弹→回踩→守住前低→趋势修复→严格周线牛市确认。每周最多发生一次状态转移；历史牛熊背景只用于事后归因。前瞻收益仅用于事后验收。",
        "as_of_date": rows[-1]["date"] if rows else None,
        "parameters": {
            "rebound_pct": rebound_pct * 100, "pullback_pct": pullback_pct * 100,
            "anchor_tolerance_pct": anchor_tolerance_pct * 100,
            "min_rebound_weeks": min_rebound_weeks,
            "max_retest_weeks": max_retest_weeks,
            "candidate_grace_weeks": candidate_grace_weeks,
            "max_reversal_watch_weeks": max_reversal_watch_weeks,
            "forward_horizons_weeks": list(horizons)
        },
        "causal_signal_generation": True,
        "retrospective_labels_used_for_signal_generation": False,
        "state_counts": counts, "transition_counts": transition_counts,
        "transition_count": len(transitions), "transitions": transitions,
        "events": events, "summary": summary, "weekly_states": rows,
        "research_only": True,
        "limitations": [
            "回踩确认使用当周收盘高于前一周收盘，仅是最低限度的反转证据，不代表结构性底部。",
            "前低锚点为候选周当时可见的滚动26周最低收盘，不是事后最终最低点。",
            "反弹8%、回撤5%、前低容差2%及时间窗口均为实验参数，未冻结或校准。",
            "历史背景标签只用于结果归因，不参与当周信号生成。",
            "前瞻收益、MFE和MAE为事后评价，不是实时可用信息；未完成期限不外推。",
            "不接入策略A、正式六阶段、仓位阈值或cron。"
        ]
    }
