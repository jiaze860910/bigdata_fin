"""Four-way ablation of weekly confirmations, direction locking and monthly gating.

All signal generation is causal. Historical phase labels are used only for attribution.
"""
from datetime import date


def _monthly_active(months, day):
    found = None
    for row in months or []:
        if row.get("date") and row["date"] <= day:
            found = row
        elif row.get("date") and row["date"] > day:
            break
    paths = (found or {}).get("paths") or {}
    return any((paths.get(k) or {}).get("status") in ("candidate", "confirmed")
               for k in ("v_shape_recovery", "slow_base_formation"))


def _episodes(weekly, rolling, bear):
    bull = {x["date"]: bool(x.get("bull_confirmed"))
            for x in (rolling or {}).get("weekly_states", [])}
    bear_flags = {x["date"]: bool(x.get("low_break_plus_strict"))
                  for x in (bear or {}).get("weekly_states", [])}
    out = []
    prev_bull = prev_bear = False
    for d, close in sorted(weekly, key=lambda x: x[0]):
        day = d.isoformat()
        b, s = bull.get(day, False), bear_flags.get(day, False)
        if b and not prev_bull:
            out.append({"date": day, "direction": "bull", "close": round(float(close), 3)})
        if s and not prev_bear:
            out.append({"date": day, "direction": "bear", "close": round(float(close), 3)})
        prev_bull, prev_bear = b, s
    return sorted(out, key=lambda x: (x["date"], x["direction"]))


def four_scheme_incremental_ablation(weekly, rolling, bear, monthly_states,
                                     direction_lock, combined):
    """Compare raw episode clusters, locked direction changes, monthly-only gate,
    and monthly gate + direction lock using identical weekly inputs.
    """
    raw_events = _episodes(weekly, rolling, bear)
    monthly = sorted(list(monthly_states or []), key=lambda x: x.get("date", ""))
    bull_by_date = {x["date"]: bool(x.get("bull_confirmed"))
                    for x in (rolling or {}).get("weekly_states", [])}
    bear_by_date = {x["date"]: bool(x.get("low_break_plus_strict"))
                    for x in (bear or {}).get("weekly_states", [])}

    # Monthly-only: retain each bear trigger episode; admit a bull episode only
    # once an eligible completed-month candidate exists during that same
    # continuous weekly bull episode. No directional memory is carried forward.
    monthly_events = []
    prev_bull = prev_bear = False
    bull_episode_open = False
    bull_episode_admitted = False
    for d, close in sorted(weekly, key=lambda x: x[0]):
        day = d.isoformat()
        b, s = bull_by_date.get(day, False), bear_by_date.get(day, False)
        active = _monthly_active(monthly, day)
        if b and not prev_bull:
            bull_episode_open, bull_episode_admitted = True, False
        if b and bull_episode_open and active and not bull_episode_admitted:
            monthly_events.append({"date": day, "direction": "bull",
                                   "close": round(float(close), 3),
                                   "reason": "monthly_candidate_admitted"})
            bull_episode_admitted = True
        if s and not prev_bear:
            monthly_events.append({"date": day, "direction": "bear",
                                   "close": round(float(close), 3),
                                   "reason": "unchanged_bear_episode"})
        if not b:
            bull_episode_open, bull_episode_admitted = False, False
        prev_bull, prev_bear = b, s
    monthly_events.sort(key=lambda x: (x["date"], x["direction"]))

    locked_events = list((direction_lock or {}).get("transitions", []))
    combined_events = list((combined or {}).get("transitions", []))

    def summary(events, kind):
        bulls = [x for x in events if (x.get("direction") if kind == "episodes"
                 else x.get("to")) == "bull"]
        bears = [x for x in events if (x.get("direction") if kind == "episodes"
                 else x.get("to")) == "bear"]
        return {"event_count": len(events), "bull_event_count": len(bulls),
                "bear_event_count": len(bears),
                "event_dates": [x.get("date") for x in events]}

    scenarios = {
        "raw_weekly": {"name": "原始周线确认（不锁方向）",
                       **summary(raw_events, "episodes"), "events": raw_events},
        "direction_lock": {"name": "仅周线方向锁定",
                           **summary(locked_events, "transitions"), "events": locked_events},
        "monthly_gate_only": {"name": "仅月线候选门槛（不锁方向）",
                              **summary(monthly_events, "episodes"), "events": monthly_events},
        "monthly_plus_lock": {"name": "月线候选 + 周线方向锁定",
                              **summary(combined_events, "transitions"), "events": combined_events},
    }

    # Historical phases are strictly post-hoc attribution; never used above.
    phases = (rolling or {}).get("phases", [])
    for scenario in scenarios.values():
        aligned = opposing = 0
        phase_rows = []
        for phase in phases:
            start = date.fromisoformat(phase["start"])
            end = date.fromisoformat(phase["end"]) if phase.get("end") else (
                weekly[-1][0] if weekly else start)
            expected = "bull" if phase.get("type") == "major_bull" else "bear"
            subset = []
            for event in scenario["events"]:
                day = date.fromisoformat(event["date"])
                if start <= day <= end:
                    direction = event.get("direction", event.get("to"))
                    subset.append(event)
                    if direction == expected:
                        aligned += 1
                    else:
                        opposing += 1
            phase_rows.append({"phase_type": phase.get("type"),
                               "start_date": phase["start"], "end_date": phase.get("end"),
                               "event_count": len(subset),
                               "opposing_event_count": sum(
                                   (x.get("direction", x.get("to")) != expected) for x in subset)})
        scenario["posthoc_phase_attribution"] = phase_rows
        scenario["posthoc_aligned_event_count"] = aligned
        scenario["posthoc_opposing_event_count"] = opposing

    key_dates = {
        "2013恢复": "2013-03-22", "2016熊市确认": "2016-03-04",
        "2019恢复": "2019-09-30", "2021中期反弹": "2021-11-12",
        "2022熊市确认": "2022-03-11", "2024恢复": "2024-12-20",
        "2025短暂候选后": "2025-09-12", "2026年4月反弹": "2026-04-24",
        "2026熊市确认": "2026-10-23",
    }
    cases = {}
    for label, target in key_dates.items():
        cases[label] = {"reference_date": target, "scenarios": {}}
        for key, scenario in scenarios.items():
            matches = [x for x in scenario["events"]
                       if abs((date.fromisoformat(x["date"]) -
                               date.fromisoformat(target)).days) <= 7]
            cases[label]["scenarios"][key] = [
                {"date": x["date"], "direction": x.get("direction", x.get("to"))}
                for x in matches]
    lock_dates = [x["date"] for x in locked_events]
    combined_dates = [x["date"] for x in combined_events]
    return {
        "version": "1.0.0",
        "as_of_date": (weekly[-1][0].isoformat() if weekly else None),
        "scenarios": scenarios,
        "key_event_comparison": cases,
        "incremental_monthly_vs_lock": {
            "direction_lock_transition_count": len(locked_events),
            "monthly_plus_lock_transition_count": len(combined_events),
            "same_transition_dates": lock_dates == combined_dates,
            "additional_monthly_blocked_unlocks": len(
                (combined or {}).get("blocked_new_cycle_unlocks", [])),
            "additional_delay_days": 0 if lock_dates == combined_dates else None,
        },
        "monthly_only_semantics": (
            "不保存牛熊方向状态；熊市触发按连续触发段首周记录。每个连续周线牛市确认段，"
            "从该段开始至结束期间首次出现当时已完成月线有效底部候选时记录一次；"
            "若该段始终没有候选则不记录。候选只在该段内有效，不跨周线确认段延续。"),
        "causal_weekly_inputs": True,
        "completed_month_only": True,
        "retrospective_labels_used_for_signal_generation": False,
        "event_clusters_not_independent_samples": True,
        "research_only": True,
        "limitations": [
            "事件簇和方向切换次数不是准确率、成功率或概率。",
            "月线门槛仅约束新牛市确认，不阻断已处于牛市的延续；本消融的月线单独方案不保留方向状态。",
            "完整牛熊周期样本有限，历史阶段只用于事后归因。",
            "本模块不修改Strategy A、正式六阶段、仓位阈值或Cron。",
        ],
    }
