"""Research-only replay: monthly bottom-candidate lifecycle × locked weekly direction."""
from __future__ import annotations
from datetime import date


BOTTOM_KEYS = ("v_shape_recovery", "slow_base_formation")


def _monthly_context(months, day):
    found = None
    for row in months:
        if row.get("date") and row["date"] <= day:
            found = row
        elif row.get("date") and row["date"] > day:
            break
    paths = (found or {}).get("paths") or {}
    snapshots = {}
    for key in BOTTOM_KEYS:
        path = paths.get(key) or {}
        status = path.get("status", "unavailable")
        active = status in ("candidate", "confirmed")
        snapshots[key] = {
            "status": status,
            "candidate_active": active,
            "candidate_start_date": path.get("candidate_start_date") if active else None,
        }
    active_paths = [key for key in BOTTOM_KEYS if snapshots[key]["candidate_active"]]
    return {
        "monthly_context_date": found.get("date") if found else None,
        "paths": snapshots,
        "bottom_candidate_active": bool(active_paths),
        "active_bottom_paths": active_paths,
    }


def monthly_candidate_direction_lock_replay(weekly, rolling_audit, bear_rule_audit,
        monthly_path_states, baseline_direction_lock):
    """Only gate a bear/neutral -> bull direction change; never gate bull continuation.

    The monthly context is the latest completed month available on each weekly date.
    Bear confirmation remains unchanged. This is an isolated research comparison.
    """
    weekly = sorted(list(weekly or []), key=lambda x: x[0])
    months = sorted(list(monthly_path_states or []), key=lambda x: x.get("date", ""))
    bull_by_date = {x["date"]: x for x in (rolling_audit or {}).get("weekly_states", [])}
    bear_by_date = {x["date"]: x for x in (bear_rule_audit or {}).get("weekly_states", [])}
    direction = None
    transitions = []
    blocked = []
    bull_events = []
    conflicts = []
    rows = []
    previous_bull_signal = False

    for d, close in weekly:
        day = d.isoformat()
        bull_row = bull_by_date.get(day)
        bear_row = bear_by_date.get(day)
        if bull_row is None or bear_row is None:
            continue
        bull_signal = bool(bull_row.get("bull_confirmed"))
        bull_event = bull_signal and not previous_bull_signal
        bear_signal = bool(bear_row.get("low_break_plus_strict"))
        context = _monthly_context(months, day)
        before = direction

        if bull_signal and bear_signal:
            conflicts.append({"date": day, "action": "no_direction_change",
                              "reason": "simultaneous_bull_and_bear_confirmation"})
        elif bull_signal:
            if direction == "bull":
                if bull_event:
                    bull_events.append({
                        "date": day, "classification": "bull_continuation",
                        "direction_before": before, "direction_after": direction,
                        **context,
                    })
            elif context["bottom_candidate_active"]:
                transitions.append({
                    "date": day, "from": direction, "to": "bull",
                    "signal": "existing_3_week_bull_confirmation_with_active_monthly_bottom_candidate",
                    "close": round(float(close), 3),
                    **context,
                })
                bull_events.append({
                    "date": day, "classification": "new_cycle_unlock_accepted",
                    "direction_before": before, "direction_after": "bull",
                    **context,
                })
                direction = "bull"
            else:
                if bull_event:
                    blocked.append({
                        "date": day, "from": direction, "to": "bull",
                        "reason": "no_active_monthly_bottom_candidate_at_confirmation",
                        "close": round(float(close), 3),
                        **context,
                    })
                    bull_events.append({
                        "date": day, "classification": "new_cycle_unlock_blocked",
                        "direction_before": before, "direction_after": direction,
                        **context,
                    })
        elif bear_signal and direction != "bear":
            transitions.append({
                "date": day, "from": direction, "to": "bear",
                "signal": "unchanged_prior_13w_low_break_plus_strict_MA40_bear",
                "close": round(float(close), 3),
                **context,
            })
            direction = "bear"

        previous_bull_signal = bull_signal
        rows.append({
            "date": day, "close": round(float(close), 3),
            "bull_confirmation": bull_signal,
            "bear_confirmation_candidate": bear_signal,
            "direction": direction,
            "monthly_bottom_candidate_active": context["bottom_candidate_active"],
            "monthly_context_date": context["monthly_context_date"],
        })

    baseline_transitions = (baseline_direction_lock or {}).get("transitions", [])
    baseline_bull = [x for x in baseline_transitions if x.get("to") == "bull"]
    gated_bull = [x for x in transitions if x.get("to") == "bull"]
    gated_by_date = {x["date"]: x for x in gated_bull}
    weekly_dates = [d.isoformat() for d, _ in weekly]
    delay_comparison = []
    for base in baseline_bull:
        matched = gated_by_date.get(base["date"])
        delay_comparison.append({
            "baseline_date": base["date"],
            "gated_date": matched["date"] if matched else None,
            "additional_delay_days": 0 if matched else None,
            "matched_same_week": bool(matched),
            "baseline_monthly_candidate_active": bool(
                _monthly_context(months, base["date"])["bottom_candidate_active"]),
        })

    phase_attribution = []
    for phase in (rolling_audit or {}).get("phases", []):
        start = date.fromisoformat(phase["start"])
        end = date.fromisoformat(phase["end"]) if phase.get("end") else (
            weekly[-1][0] if weekly else date.fromisoformat(rolling_audit.get("as_of_date", phase["start"]))
        )
        expected = "bull" if phase["type"] == "major_bull" else "bear"
        within = [x for x in transitions if start <= date.fromisoformat(x["date"]) <= end]
        aligned = [x for x in within if x["to"] == expected]
        opposing = [x for x in within if x["to"] != expected]
        phase_attribution.append({
            "phase_type": phase["type"], "start_date": phase["start"],
            "end_date": phase.get("end"), "expected_direction": expected,
            "first_aligned_confirmation_date": aligned[0]["date"] if aligned else None,
            "aligned_delay_weeks": round(
                (date.fromisoformat(aligned[0]["date"]) - start).days / 7, 2) if aligned else None,
            "aligned_confirmation_count": len(aligned),
            "opposing_direction_changes": len(opposing),
        })

    baseline_dates = [x["date"] for x in baseline_transitions]
    gated_dates = [x["date"] for x in transitions]
    event_by_date = {x["date"]: x for x in bull_events}
    case_targets = {
        "2013_initial_recovery": "2013-03-22",
        "2019_recovery_after_candidate_restart": "2019-09-30",
        "2021_mid_bull_false_confirmation": "2021-11-12",
        "2024_recovery": "2024-12-20",
        "2025_short_lived_candidate_followup": "2025-09-12",
        "2026_april_rebound_confirmation": "2026-04-24",
    }
    case_diagnostics = {}
    for label, target in case_targets.items():
        match = event_by_date.get(target)
        case_diagnostics[label] = (
            {"target_date": target, "match_status": "matched", **match}
            if match else {"target_date": target,
                           "match_status": "not_found_as_distinct_bull_confirmation_event"}
        )
    return {
        "version": "1.0.2",
        "as_of_date": rows[-1]["date"] if rows else None,
        "method": (
            "周线原有三周牛市确认和熊市确认条件完全不变。只有方向为bear或neutral/unknown时，"
            "周线牛市确认才要求当周可获得的最近完整月线存在有效V形或慢底候选；"
            "方向已为bull时，牛市确认作为延续事件记录，不要求新底部候选。熊市确认不受月线过滤。"
        ),
        "baseline_transition_count": len(baseline_transitions),
        "gated_transition_count": len(transitions),
        "baseline_transition_dates": baseline_dates,
        "gated_transition_dates": gated_dates,
        "transitions": transitions,
        "blocked_new_cycle_unlocks": blocked,
        "bull_confirmation_events": bull_events,
        "bull_confirmation_event_count": len(bull_events),
        "case_diagnostics": case_diagnostics,
        "bull_continuation_event_count": sum(x["classification"] == "bull_continuation" for x in bull_events),
        "accepted_new_cycle_unlock_count": sum(x["classification"] == "new_cycle_unlock_accepted" for x in bull_events),
        "blocked_new_cycle_unlock_count": len(blocked),
        "bear_transitions_unchanged": [x for x in transitions if x.get("to") == "bear"],
        "bear_transition_dates_match_baseline": (
            [x["date"] for x in baseline_transitions if x.get("to") == "bear"]
            == [x["date"] for x in transitions if x.get("to") == "bear"]
        ),
        "new_cycle_unlock_delay_comparison": delay_comparison,
        "phase_attribution": phase_attribution,
        "latest_direction": direction,
        "latest_state": rows[-1] if rows else None,
        "weekly_states": rows,
        "conflicts": conflicts,
        "causal_monthly_alignment": True,
        "bull_continuation_requires_new_monthly_candidate": False,
        "future_data_used_for_features": False,
        "retrospective_labels_used_for_signal_generation": False,
        "research_only": True,
        "limitations": [
            "月线候选是新周期解锁的研究门槛，不是已验证的正式交易条件。",
            "历史完整熊市转牛市周期数量很少，零延迟或零拦截不代表未来稳定有效。",
            "方向锁定本身已经抑制既有牛市内部的重复牛市确认；月线候选层的增量价值必须与该基线分开评价。",
            "本模块不修改Strategy A、正式六阶段、仓位阈值或cron。",
        ],
    }
