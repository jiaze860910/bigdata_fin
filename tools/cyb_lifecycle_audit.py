"""Full-cycle lifecycle attribution built from causal weekly states.

Weekly state generation is causal. Retrospective phase labels are attached only
afterward for audit and never feed back into the state sequence.
"""


def _date_key(row):
    return row.get("date") or row.get("week_end")


def _group_state_episodes(weekly_states):
    episodes = []
    active = None
    for row in weekly_states or []:
        day = _date_key(row)
        state = row.get("state") or row.get("primary_state") or "neutral"
        if active is None or active["state"] != state:
            if active is not None:
                active["end_date"] = active["last_date"]
                active["end_close"] = active["last_close"]
                active["duration_weeks"] = active["observations"]
                active["status"] = "open_at_data_end" if active["last_date"] == _date_key(weekly_states[-1]) else "transitioned"
                episodes.append(active)
            active = {
                "state": state, "start_date": day, "last_date": day,
                "start_close": float(row.get("close", 0) or 0),
                "last_close": float(row.get("close", 0) or 0),
                "observations": 0,
            }
        active["last_date"] = day
        active["last_close"] = float(row.get("close", 0) or 0)
        active["observations"] += 1
    if active is not None:
        active["end_date"] = active["last_date"]
        active["end_close"] = active["last_close"]
        active["duration_weeks"] = active["observations"]
        active["status"] = "open_at_data_end"
        episodes.append(active)

    mapping = {
        "bull_watch": "early_bull_recovery_watch",
        "bull_confirmed": "major_bull_trend",
        "bear_watch": "top_stalling_or_bear_transition_watch",
        "bear_confirmed": "bear_trend_continuation",
        "recovery_watch": "bottom_recovery_watch",
        "neutral": "unresolved_transition",
    }
    for item in episodes:
        item["lifecycle_stage"] = mapping.get(item["state"], "unclassified")
        item["price_change_pct"] = (
            round((item["end_close"] / item["start_close"] - 1) * 100, 2)
            if item["start_close"] else None
        )
        item.pop("last_date", None)
        item.pop("last_close", None)
        item.pop("observations", None)
    return episodes



def _signal_for_date(phases, signal_date, stage=None):
    for phase in phases or []:
        for signal in phase.get("signals", []):
            if signal.get("signal_date") == signal_date and (stage is None or signal.get("stage") == stage):
                return {
                    "phase_identity": phase.get("identity"),
                    "phase_type": phase.get("phase_type"),
                    "signal": signal,
                }
    return None




def _deep_drawdown_event_audit(daily_ohlc, weekly_states, entry_threshold=0.20,
                               exit_threshold=0.10, window=252,
                               analysis_start="2013-01-01"):
    """Independent drawdown-risk events; never changes causal bull/bear states.

    Entry is a close at least entry_threshold below the rolling window high.
    Exit is a recovery to within exit_threshold of the rolling window high.
    Peak-to-trough extrema are descriptive hindsight fields; trigger_date is
    the first observable entry date and is the only event start used causally.
    """
    daily = sorted(daily_ohlc or [], key=lambda x: str(x[0]))
    weekly = sorted(weekly_states or [], key=lambda x: _date_key(x))
    if not daily:
        return {
            "method": "252交易日滚动高点回撤达到20%触发；回撤收窄至10%以内结束。仅为风险事件，不切换主周期。",
            "event_count": 0, "events": [], "research_only": True,
        }

    states_by_date = [(_date_key(x), x.get("state") or x.get("primary_state") or "neutral")
                      for x in weekly]

    def state_at(day):
        value = None
        for state_day, state in states_by_date:
            if state_day <= day:
                value = state
            else:
                break
        return value

    events = []
    active = None
    for i, row in enumerate(daily):
        day = str(row[0])[:10]
        if day < analysis_start:
            continue
        close = float(row[1])
        start = max(0, i - window + 1)
        peak_row = max(daily[start:i + 1], key=lambda x: float(x[1]))
        peak_day = str(peak_row[0])[:10]
        peak_close = float(peak_row[1])
        drawdown = close / peak_close - 1 if peak_close else 0.0

        if active is None and drawdown <= -entry_threshold:
            active = {
                "peak_date_at_trigger": peak_day,
                "peak_close_at_trigger": round(peak_close, 3),
                "trigger_date": day,
                "trigger_close": round(close, 3),
                "trigger_drawdown_pct": round(drawdown * 100, 2),
                "max_rolling_drawdown_pct": round(drawdown * 100, 2),
                "max_drawdown_date": day,
                "max_drawdown_peak_date": peak_day,
                "observations": 1,
            }
            active["state_at_trigger"] = state_at(day)
        elif active is not None:
            active["observations"] += 1
            if drawdown < active["max_rolling_drawdown_pct"] / 100:
                active["max_rolling_drawdown_pct"] = round(drawdown * 100, 2)
                active["max_drawdown_date"] = day
                active["max_drawdown_peak_date"] = peak_day
            if drawdown >= -exit_threshold:
                active["end_date"] = day
                active["end_drawdown_pct"] = round(drawdown * 100, 2)
                active["status"] = "recovered_to_exit_band"
                events.append(active)
                active = None

    if active is not None:
        active["status"] = "open_at_data_end"
        events.append(active)

    for event in events:
        trigger = event["trigger_date"]
        event_end = event.get("end_date") or str(daily[-1][0])[:10]
        state_now = event.get("state_at_trigger")
        later_watch = trigger if state_now == "bear_watch" else next(
            (d for d, s in states_by_date
             if trigger <= d <= event_end and s == "bear_watch"), None
        )
        later_confirmed = trigger if state_now == "bear_confirmed" else next(
            (d for d, s in states_by_date
             if trigger <= d <= event_end and s == "bear_confirmed"), None
        )
        event["first_bear_watch_within_event"] = later_watch
        event["first_bear_confirmed_within_event"] = later_confirmed
        if later_watch:
            from datetime import date as _date
            event["days_to_bear_watch"] = (_date.fromisoformat(later_watch) -
                                           _date.fromisoformat(trigger)).days
        if later_confirmed:
            from datetime import date as _date
            event["days_to_bear_confirmed"] = (_date.fromisoformat(later_confirmed) -
                                               _date.fromisoformat(trigger)).days

    sensitivity = []
    for threshold in (0.20, 0.25, 0.30):
        open_event = None
        threshold_events = []
        for i, row in enumerate(daily):
            day = str(row[0])[:10]
            if day < analysis_start:
                continue
            start = max(0, i - window + 1)
            peak_row = max(daily[start:i + 1], key=lambda x: float(x[1]))
            dd = float(row[1]) / float(peak_row[1]) - 1 if float(peak_row[1]) else 0.0
            if open_event is None and dd <= -threshold:
                open_event = {"trigger_date": day, "max_drawdown_pct": round(dd * 100, 2)}
            elif open_event is not None:
                if dd * 100 < open_event["max_drawdown_pct"]:
                    open_event["max_drawdown_pct"] = round(dd * 100, 2)
                    open_event["max_drawdown_date"] = day
                if dd >= -exit_threshold:
                    open_event["end_date"] = day
                    threshold_events.append(open_event)
                    open_event = None
        if open_event is not None:
            open_event["status"] = "open_at_data_end"
            threshold_events.append(open_event)
        sensitivity.append({
            "entry_threshold_pct": -threshold * 100,
            "exit_threshold_pct": -exit_threshold * 100,
            "event_count": len(threshold_events),
            "open_event_count": sum(x.get("status") == "open_at_data_end" for x in threshold_events),
            "events": threshold_events,
        })

    return {
        "method": (
            "独立风险事件定义：收盘价相对过去252个交易日滚动最高收盘价回撤达到20%触发；"
            "相对滚动高点回撤收窄至10%以内结束。trigger_date为当时可观察的触发日；"
            "最大回撤日期/幅度为事后描述。此层不修改因果周线状态、不定义牛熊主周期。"
        ),
        "entry_threshold_pct": -entry_threshold * 100,
        "exit_threshold_pct": -exit_threshold * 100,
        "rolling_window_trading_days": window,
        "event_count": len(events),
        "events": events,
        "threshold_sensitivity": sensitivity,
        "retrospective_extrema_used_for_live_trigger": False,
        "changes_causal_cycle_identity": False,
        "research_only": True,
    }


def full_cycle_lifecycle_audit(
    state_machine, phase_signal_audit, historical_cycle_labels,
    bear_phase_audit, as_of_date=None, daily_ohlc=None
):
    """Assemble causal state runs and retrospective phase attribution separately."""
    weekly = list((state_machine or {}).get("weekly_states", []))
    transitions = list((state_machine or {}).get("transitions", []))
    episodes = _group_state_episodes(weekly)

    cycle_identity = _cycle_identity_audit(episodes)
    deep_drawdown_events = _deep_drawdown_event_audit(daily_ohlc, weekly)

    stage_counts = {}
    for item in episodes:
        stage = item["lifecycle_stage"]
        stage_counts[stage] = stage_counts.get(stage, 0) + 1

    transition_counts = {}
    for item in transitions:
        key = item.get("from", "unknown") + "->" + item.get("to", "unknown")
        transition_counts[key] = transition_counts.get(key, 0) + 1

    retrospective_phases = []
    for phase in (phase_signal_audit or {}).get("phases", []):
        signals = list(phase.get("signals", []))
        aligned_candidates = [x for x in signals
                              if x.get("stage") == "candidate"
                              and x.get("directional_alignment") == "with_phase"]
        aligned_confirmed = [x for x in signals
                             if x.get("stage") == "confirmed"
                             and x.get("directional_alignment") == "with_phase"]
        opposing = [x for x in signals if x.get("directional_alignment") == "against_phase"]
        retrospective_phases.append({
            "phase_type": phase.get("phase_type"),
            "identity": phase.get("identity"),
            "start_date": phase.get("start_date"),
            "end_date": phase.get("end_date"),
            "status": phase.get("status"),
            "complete": phase.get("end_date") is not None,
            "duration_weeks": phase.get("duration_weeks"),
            "first_aligned_candidate": aligned_candidates[0] if aligned_candidates else None,
            "first_aligned_confirmed": aligned_confirmed[0] if aligned_confirmed else None,
            "candidate_delay_weeks": (
                aligned_candidates[0].get("weeks_from_phase_start") if aligned_candidates else None
            ),
            "confirmed_delay_weeks": (
                aligned_confirmed[0].get("weeks_from_phase_start") if aligned_confirmed else None
            ),
            "opposing_episode_count": len(opposing),
            "opposing_candidate_count": sum(x.get("stage") == "candidate" for x in opposing),
            "opposing_confirmed_count": sum(x.get("stage") == "confirmed" for x in opposing),
            "signal_counts": phase.get("signal_counts", {}),
            "structural_risk_trigger_dates": phase.get("structural_risk_trigger_dates", {}),
            "structural_risk_trigger_dates_after_transition_buffer":
                phase.get("structural_risk_trigger_dates_after_transition_buffer", {}),
            "first_with_phase_signal": phase.get("first_with_phase_signal"),
            "first_with_phase_signal_delay_weeks": phase.get("first_with_phase_signal_delay_weeks"),
            "retrospective_reference_only": True,
        })

    internal_rallies = []
    for item in (historical_cycle_labels or {}).get("cycles", []):
        if item.get("cycle_type") == "bear_market_rally":
            internal_rallies.append({
                "start_date": item.get("start_trough_date"),
                "peak_date": item.get("peak_date"),
                "rise_pct_range": item.get("rise_pct_range"),
                "duration_weeks_range": item.get("duration_weeks_range"),
                "subsequent_drawdown_pct_range": item.get("post_peak_drawdown_pct_range"),
                "threshold_support_count": item.get("threshold_support_count"),
                "retrospective_label": "bear_market_rally",
                "retrospective_only": True,
            })

    bear_phases = (bear_phase_audit or {}).get("regimes", [])
    latest_episode = episodes[-1] if episodes else None
    latest_state = (state_machine or {}).get("latest_state")
    latest_week = weekly[-1] if weekly else None
    counts = {
        "bull_watch": sum(x["state"] == "bull_watch" for x in episodes),
        "bull_confirmed": sum(x["state"] == "bull_confirmed" for x in episodes),
        "bear_watch": sum(x["state"] == "bear_watch" for x in episodes),
        "bear_confirmed": sum(x["state"] == "bear_confirmed" for x in episodes),
        "recovery_watch": sum(x["state"] == "recovery_watch" for x in episodes),
        "neutral": sum(x["state"] == "neutral" for x in episodes),
    }
    return {
        "version": "1.2.5",
        "as_of_date": as_of_date or (_date_key(latest_week) if latest_week else None),
        "cycle_identity_audit": cycle_identity,
        "deep_drawdown_event_audit": deep_drawdown_events,
        "causal_state_machine": {
            "weekly_observation_count": len(weekly),
            "state_episode_count": len(episodes),
            "state_episode_counts": counts,
            "lifecycle_stage_episode_counts": stage_counts,
            "transition_count": len(transitions),
            "transition_counts": transition_counts,
            "latest_state": latest_state or (latest_week or {}).get("state"),
            "latest_lifecycle_stage": latest_episode.get("lifecycle_stage") if latest_episode else None,
            "episodes": episodes,
            "transitions": transitions,
            "retrospective_labels_used_for_state_generation": False,
        },
        "retrospective_phase_attribution": {
            "phase_count": len(retrospective_phases),
            "major_bull_count": sum(x["phase_type"] == "major_bull" for x in retrospective_phases),
            "bear_market_count": sum(x["phase_type"] == "bear_market" for x in retrospective_phases),
            "phases": retrospective_phases,
            "bear_market_rallies": internal_rallies,
            "open_bear_phase_count": sum(
                x.get("status") == "open_bear_phase_trough_unconfirmed"
                for x in bear_phases
            ),
            "bear_phase_references": [
                {
                    "start_peak_date": x.get("start_peak_date"),
                    "end_trough_date": x.get("end_trough_date"),
                    "drawdown_pct": x.get("drawdown_pct"),
                    "duration_weeks": x.get("duration_weeks"),
                    "status": x.get("status"),
                    "as_of_date": x.get("as_of_date"),
                    "retrospective_only": True,
                }
                for x in bear_phases
            ],
        },
        "case_checks": {
            "2019_recovery_confirmation": _signal_for_date(
                (phase_signal_audit or {}).get("phases", []), "2019-09-30", "confirmed"
            ),
            "2021_internal_bull_confirmation": _signal_for_date(
                (phase_signal_audit or {}).get("phases", []), "2021-05-28", "confirmed"
            ),
            "2024_recovery_confirmation": _signal_for_date(
                (phase_signal_audit or {}).get("phases", []), "2024-12-20", "confirmed"
            ),
            "2026_open_bear_phase": next(
                (x for x in bear_phases
                 if x.get("status") == "open_bear_phase_trough_unconfirmed"), None
            ),
        },
        "method": (
            "生命周期实时阶段只由full_cycle_state_machine逐周状态生成：bull_watch=早期恢复观察，"
            "bull_confirmed=上涨趋势，bear_watch=顶部钝化/熊市转换观察，"
            "bear_confirmed=熊市延续，recovery_watch=底部恢复观察，neutral=未决过渡。"
            "历史牛熊阶段与熊市反弹标签仅在生成后用于归因，不反向修改实时状态。"
        ),
        "limitations": [
            "状态机阶段是研究版因果状态，不是正式六阶段，也不接入策略A。",
            "顶部钝化/熊市转换观察是风险观察状态，不等于事后最高点已被实时识别。",
            "历史牛熊周期与熊市反弹标签依赖事后拐点和跨阈值审计，仅用于归因。",
            "同一轮行情可能出现多个候选或确认episode；事件数量不等于独立周期数。",
            "开放熊市没有确认谷底，不得视为完整熊市周期已完成。",
            "本模块不修改策略A、正式六阶段、仓位阈值或cron。",
        ],
        "research_only": True,
    }


def _cycle_identity_audit(episodes):
    """Assign causal main-cycle IDs only when the opposite trend is confirmed."""
    annotated = []
    cycles = []
    active = None
    sequence = 0

    def close_cycle(end_date, status):
        if active is None:
            return
        active["end_date"] = end_date
        active["status"] = status
        active["episode_count"] = len(active["episodes"])
        active["duration_weeks_observed"] = sum(
            int(x.get("duration_weeks", 0) or 0) for x in active["episodes"]
        )
        active["episodes"] = [
            {k: x.get(k) for k in (
                "state", "start_date", "end_date", "duration_weeks",
                "lifecycle_stage", "event_role", "price_change_pct"
            )}
            for x in active["episodes"]
        ]
        cycles.append(active)

    for episode in episodes:
        state = episode.get("state")
        direction = "bull" if state == "bull_confirmed" else (
            "bear" if state == "bear_confirmed" else None
        )
        if direction and (active is None or active["direction"] != direction):
            if active is not None:
                close_cycle(episode.get("start_date"), "confirmed_opposite_cycle")
            sequence += 1
            active = {
                "cycle_id": f"C{sequence:02d}", "direction": direction,
                "anchor_date": episode.get("start_date"), "anchor_state": state,
                "end_date": None, "status": "open_at_data_end", "episodes": [],
            }

        if active is None:
            item = dict(episode)
            item["cycle_id"] = None
            item["event_role"] = "pre_confirmation_observation"
        else:
            if state == "bull_confirmed" and active["direction"] == "bull":
                role = "major_bull_confirmed"
            elif state == "bear_confirmed" and active["direction"] == "bear":
                role = "major_bear_confirmed"
            elif state == "bear_watch" and active["direction"] == "bull":
                role = "bear_risk_watch_within_bull_cycle"
            elif state == "recovery_watch" and active["direction"] == "bear":
                role = "bear_market_recovery_attempt"
            elif state == "bull_watch" and active["direction"] == "bear":
                role = "bull_recovery_watch_within_bear_cycle"
            elif state == "neutral":
                role = "unresolved_transition_within_cycle"
            elif state == "bear_watch" and active["direction"] == "bear":
                role = "bear_cycle_retest_or_continuation_watch"
            elif state == "bull_watch" and active["direction"] == "bull":
                role = "bull_cycle_pullback_or_recovery_watch"
            else:
                role = "same_cycle_intermediate_event"
            item = dict(episode)
            item["cycle_id"] = active["cycle_id"]
            item["event_role"] = role
            active["episodes"].append(item)
        annotated.append(item)

    if active is not None:
        close_cycle(episodes[-1].get("end_date") if episodes else None, "open_at_data_end")

    return {
        "method": (
            "主周期只在因果周线状态首次确认相反方向时切换：bull_confirmed启动牛周期，"
            "bear_confirmed启动熊周期；同方向重复确认不新建周期。bear_watch、recovery_watch、"
            "bull_watch和neutral均作为当前已确认主周期的子事件。首次确认前记录为周期外观察。"
            "不使用事后峰谷标签或未来数据决定当周归属。"
        ),
        "cycle_count": len(cycles), "cycles": cycles,
        "episode_count": len(annotated),
        "pre_confirmation_episode_count": sum(x["cycle_id"] is None for x in annotated),
        "episodes": annotated,
        "current_cycle": next((x for x in cycles if x["status"] == "open_at_data_end"), None),
        "retrospective_labels_used_for_cycle_identity": False,
        "research_only": True,
    }
