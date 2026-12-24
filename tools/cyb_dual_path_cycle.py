"""V1.2.0 unified dual-path recovery and post-confirmation durability audit.

Research-only. Entry paths converge on one strict weekly bull confirmation.
Path grouping is retrospective; weekly candidate and confirmation flags are causal.
"""


def _episodes(rows, flag):
    groups, active = [], []
    for i, row in enumerate(rows):
        if row.get(flag):
            active.append(i)
        elif active:
            groups.append((active[0], active[-1]))
            active = []
    if active:
        groups.append((active[0], active[-1]))
    return groups


def _candidate_episodes(rows, max_anchor_distance_pct):
    candidates, excluded = [], []
    for flag, kind in (
        ("downside_exhaustion_candidate", "early_exhaustion"),
        ("bottom_base_candidate", "bottom_base"),
    ):
        for start, end in _episodes(rows, flag):
            row = rows[start]
            anchor = row.get("rolling_26w_low_close")
            close = float(row["close"])
            distance = ((close / float(anchor)) - 1) * 100 if anchor and float(anchor) > 0 else None
            record = {
                "kind": kind, "start_index": start, "end_index": end,
                "start_date": row["date"], "end_date": rows[end]["date"],
                "anchor_distance_pct": round(distance, 2) if distance is not None else None,
            }
            if distance is not None and distance > max_anchor_distance_pct:
                excluded.append({
                    "candidate_type": kind, "candidate_date": row["date"],
                    "candidate_close": round(close, 3), "anchor_low": float(anchor),
                    "distance_above_anchor_pct": round(distance, 2),
                    "reason": "candidate_too_far_above_rolling_26w_low",
                })
                continue
            candidates.append(record)
    candidates.sort(key=lambda x: (x["start_index"], x["kind"]))
    return candidates, excluded


def _merge_candidates(rows, candidates, max_gap_weeks):
    merged = []
    for candidate in candidates:
        if (not merged
                or candidate["start_index"] - merged[-1]["last_index"] > max_gap_weeks
                or candidate["start_index"] - merged[-1]["start_index"] > 52):
            merged.append({
                "start_index": candidate["start_index"],
                "last_index": candidate["end_index"],
                "first_date": candidate["start_date"],
                "last_date": candidate["end_date"],
                "candidate_types": [candidate["kind"]],
                "candidate_episodes": [candidate],
            })
        else:
            group = merged[-1]
            group["last_index"] = max(group["last_index"], candidate["end_index"])
            group["last_date"] = rows[group["last_index"]]["date"]
            if candidate["kind"] not in group["candidate_types"]:
                group["candidate_types"].append(candidate["kind"])
            group["candidate_episodes"].append(candidate)
    return merged


def _forward_audit(rows, confirm_index, horizons):
    base = float(rows[confirm_index]["close"])
    result = {}
    for horizon in horizons:
        sample = rows[confirm_index + 1:confirm_index + 1 + horizon]
        closes = [float(x["close"]) for x in sample]
        complete = len(sample) == horizon
        strict_count = sum(bool(x.get("strict_bull_structure")) for x in sample)
        ma40_count = sum(
            x.get("ma40") is not None and float(x["close"]) >= float(x["ma40"])
            for x in sample
        )
        result[str(horizon)] = {
            "complete": complete,
            "observed_weeks": len(sample),
            "return_pct": round((closes[-1] / base - 1) * 100, 2) if complete else None,
            "mfe_pct": round((max(closes) / base - 1) * 100, 2) if closes else None,
            "mae_pct": round((min(closes) / base - 1) * 100, 2) if closes else None,
            "strict_structure_weeks": strict_count,
            "ma40_support_weeks": ma40_count,
            "strict_structure_share_pct": round(strict_count / len(sample) * 100, 1) if sample else None,
            "ma40_support_share_pct": round(ma40_count / len(sample) * 100, 1) if sample else None,
            "drawdown_survival_thresholds": {
                str(threshold): bool(complete and closes and min(closes) >= base * (1 - threshold / 100))
                for threshold in (15, 20, 25)
            },
        }
    return result


def dual_path_cycle_audit(
    weekly_states, bottom_state_machine=None, regime_states=None,
    merge_windows=(13, 26, 39), horizons=(13, 26, 52),
    max_anchor_distance_pct=20.0
):
    """Reconcile V/direct recovery and base/retest recovery at a shared bull endpoint."""
    if not weekly_states:
        return {"version": "1.2.0", "episode_count": 0, "episodes": [], "research_only": True}
    if any(x < 1 for x in merge_windows) or any(x < 1 for x in horizons):
        raise ValueError("merge windows and horizons must be positive")
    if not 0 < max_anchor_distance_pct <= 100:
        raise ValueError("max anchor distance must be in (0, 100]")

    rows = list(weekly_states)
    date_index = {row["date"]: i for i, row in enumerate(rows)}
    regime_by_date = {x["date"]: x.get("regime", "unresolved_transition")
                      for x in (regime_states or [])}
    candidates, excluded = _candidate_episodes(rows, max_anchor_distance_pct)

    base_by_date = {}
    for event in (bottom_state_machine or {}).get("events", []):
        anchor, close = event.get("anchor_low"), event.get("base_candidate_close")
        if anchor and close and (float(close) / float(anchor) - 1) * 100 <= max_anchor_distance_pct:
            base_by_date[event["base_candidate_date"]] = event

    sensitivity = {
        str(gap): len(_merge_candidates(rows, candidates, gap))
        for gap in merge_windows
    }
    bull_confirmation_starts = [start for start, _ in _episodes(rows, "bull_trend_confirmed")]
    groups = _merge_candidates(rows, candidates, max(merge_windows))
    episodes = []

    used_repair_dates = set()
    used_confirmation_dates = set()
    for group in groups:
        start_i, last_i = group["start_index"], group["last_index"]
        eligible_base_events = [
            event for day, event in base_by_date.items()
            if day in date_index and start_i <= date_index[day] <= last_i
        ]
        base_event = min(
            eligible_base_events,
            key=lambda x: date_index[x["base_candidate_date"]]
        ) if eligible_base_events else None
        exhaustion_first = next(
            (x for x in group["candidate_episodes"] if x["kind"] == "early_exhaustion"), None
        )
        base_first = next(
            (x for x in group["candidate_episodes"] if x["kind"] == "bottom_base"), None
        )

        if base_event and base_event.get("retest_defended") is True and base_event.get("status") == "bull_confirmed":
            path = "base_retest_defended"
        elif base_event and base_event.get("retest_defended") is True and str(base_event.get("status", "")).startswith("failed"):
            path = "base_retest_defended_then_failed"
        elif base_event and base_event.get("retest_defended") is True:
            path = "base_retest_defended_unresolved"
        elif base_event and base_event.get("retest_start_date"):
            path = "base_retest_not_defended"
        elif base_first:
            path = "base_candidate_without_confirmed_retest"
        else:
            path = "early_exhaustion_direct_recovery"

        repair_i = None
        if base_event and base_event.get("reversal_watch_date") in date_index:
            repair_i = date_index[base_event["reversal_watch_date"]]
        else:
            repair_i = next(
                (i for i in range(start_i, min(len(rows), start_i + 53))
                 if rows[i].get("trend_reversal_watch")), None
            )
        repair_already_attributed = False
        if repair_i is not None and rows[repair_i]["date"] in used_repair_dates:
            repair_already_attributed = True
            repair_i = None
        elif repair_i is not None:
            used_repair_dates.add(rows[repair_i]["date"])

        confirm_i = next(
            (i for i in bull_confirmation_starts
             if repair_i is not None and repair_i <= i < min(len(rows), repair_i + 53)
             and rows[i]["date"] not in used_confirmation_dates), None
        )

        if confirm_i is not None:
            used_confirmation_dates.add(rows[confirm_i]["date"])
        if base_event and not base_event.get("retest_confirm_date") and confirm_i is not None:
            path = "early_exhaustion_direct_recovery"
        episode = {
            "episode_start_date": group["first_date"],
            "candidate_window_end_date": group["last_date"],
            "candidate_types": group["candidate_types"],
            "early_exhaustion_date": exhaustion_first["start_date"] if exhaustion_first else None,
            "bottom_base_date": base_first["start_date"] if base_first else None,
            "base_state_machine_status": base_event.get("status") if base_event else None,
            "base_retest_confirm_date": base_event.get("retest_confirm_date") if base_event else None,
            "base_retest_defended": base_event.get("retest_defended") if base_event else None,
            "trend_repair_date": rows[repair_i]["date"] if repair_i is not None else None,
            "trend_repair_already_attributed": repair_already_attributed,
            "shared_strict_bull_confirmation_date": rows[confirm_i]["date"] if confirm_i is not None else None,
            "path": path,
            "regime_at_episode_start_for_attribution_only": regime_by_date.get(group["first_date"], "unresolved_transition"),
            "confirmation_forward_audit": _forward_audit(rows, confirm_i, horizons) if confirm_i is not None else {},
            "path_classification_retrospective_only": True,
            "candidate_signal_dates_are_causal": True,
        }
        episodes.append(episode)

    case_dates = {
        "2019_v_recovery": "2019-02-22",
        "2021_internal_pullback": "2021-03-19",
        "2024_recovery": "2023-12-15",
    }
    comparisons = {
        label: next((x for x in episodes if x["episode_start_date"] <= day <= x["candidate_window_end_date"]), None)
        for label, day in case_dates.items()
    }
    path_counts = {
        path: sum(x["path"] == path for x in episodes)
        for path in sorted({x["path"] for x in episodes})
    }
    return {
        "version": "1.2.0",
        "as_of_date": rows[-1]["date"],
        "method": "先将连续周候选信号压缩为episode，再将早期衰竭与底部构筑候选按时间窗口合并为同一轮恢复事件；V形直接恢复与底部回踩路径共享同一个严格周线牛市确认终点。历史背景仅用于事后归因，未来数据仅用于确认后持续性审计。",
        "merge_window_sensitivity_episode_counts": sensitivity,
        "merge_window_weeks": max(merge_windows),
        "candidate_distance_filter": {
            "reference": "rolling_26w_low_close at candidate week",
            "max_distance_above_anchor_pct": max_anchor_distance_pct,
            "purpose": "排除明显远离当时可见26周低点的候选；实验参数，不是正式信号阈值",
        },
        "excluded_candidate_count": len(excluded),
        "excluded_candidates": excluded,
        "episode_count": len(episodes),
        "path_counts": path_counts,
        "confirmed_episode_count": sum(
            x["shared_strict_bull_confirmation_date"] is not None for x in episodes
        ),
        "episodes": episodes,
        "case_comparison": comparisons,
        "confirmation_durability_method": {
            "horizons_weeks": list(horizons),
            "measures": ["forward_return", "MFE", "MAE", "strict_structure_weeks", "MA40_support_weeks"],
            "survival_thresholds_pct": [15, 20, 25],
            "note": "15/20/25%回撤阈值只用于事后耐久性分类，不是确认当周可用的过滤条件或交易信号。",
        },
        "candidate_signal_generation_is_causal": True,
        "path_grouping_and_path_classification_are_retrospective": True,
        "future_data_used_for_path_grouping_and_post_confirmation_audit_only": True,
        "retrospective_labels_used_for_signal_generation": False,
        "research_only": True,
        "limitations": [
            "事件合并窗口会影响独立事件数，13/26/39周敏感性并列展示；事件数不等于独立周期数。",
            "26周锚点距离过滤为实验性质量门槛，可能漏掉远离低点的快速V形恢复。",
            "严格周线确认沿用现有研究定义，未证明能区分所有牛市与牛市内部反弹。",
            "确认后MAE、收益和结构保持是事后验收，不能反向写入确认当周。",
            "历史背景标签不参与实时路径识别。",
            "不接入策略A、正式六阶段、仓位阈值或cron。",
        ],
    }



def causal_dual_path_replay(weekly_states, bottom_state_machine=None, exhaustion_grace_weeks=3):
    """V1.2.1 as-of replay: publish each path's state only on the week it becomes observable."""
    if exhaustion_grace_weeks < 1:
        raise ValueError("exhaustion_grace_weeks must be positive")
    bottom_rows = {
        row["date"]: row for row in (bottom_state_machine or {}).get("weekly_states", [])
    }
    path_a = "bear_trend"
    exhaustion_age = 0
    previous_bull = False
    snapshots, transitions, confirmations = [], [], []
    for row in weekly_states:
        day = row["date"]
        close = float(row["close"])
        exhaustion = bool(row.get("downside_exhaustion_candidate"))
        repair = bool(row.get("trend_reversal_watch"))
        bull = bool(row.get("bull_trend_confirmed"))
        bearish = bool(
            row.get("ma20") is not None and row.get("ma40") is not None
            and close < float(row["ma20"]) < float(row["ma40"])
        )
        old_a = path_a
        if path_a == "bear_trend":
            if exhaustion:
                path_a, exhaustion_age = "exhaustion_watch", 0
        elif path_a == "exhaustion_watch":
            if repair:
                path_a = "trend_repair_watch"
            elif bearish:
                path_a, exhaustion_age = "bear_trend", 0
            elif exhaustion:
                exhaustion_age = 0
            else:
                exhaustion_age += 1
                if exhaustion_age >= exhaustion_grace_weeks:
                    path_a = "bear_trend"
        elif path_a == "trend_repair_watch":
            if bull:
                path_a = "bull_confirmed"
            elif bearish:
                path_a = "bear_trend"
        elif path_a == "bull_confirmed" and bearish:
            path_a = "bear_trend"
        if path_a != old_a:
            transitions.append({"date": day, "path": "A_direct_recovery",
                                "from": old_a, "to": path_a, "close": round(close, 3)})

        b_row = bottom_rows.get(day, {})
        path_b = b_row.get("state", "not_available")
        if path_b != "not_available" and snapshots:
            prior_b = snapshots[-1]["path_b_state"]
            if path_b != prior_b:
                transitions.append({"date": day, "path": "B_base_retest",
                                    "from": prior_b, "to": path_b, "close": round(close, 3)})
        if bull and not previous_bull:
            owners = []
            if path_a == "bull_confirmed":
                owners.append("A_direct_recovery")
            if path_b == "bull_confirmed":
                owners.append("B_base_retest")
            confirmations.append({"date": day, "close": round(close, 3),
                                  "path_owners": owners or ["unattributed"],
                                  "counted_once": True})
        snapshots.append({
            "date": day, "close": round(close, 3),
            "path_a_state": path_a, "path_b_state": path_b,
            "exhaustion_signal": exhaustion, "trend_repair_signal": repair,
            "strict_bull_signal": bull,
            "information_cutoff": day,
            "uses_future_data": False,
        })
        previous_bull = bull
    return {
        "version": "1.2.1",
        "as_of_date": weekly_states[-1]["date"] if weekly_states else None,
        "weekly_snapshots": snapshots,
        "transition_count": len(transitions), "transitions": transitions,
        "unique_confirmation_count": len(confirmations),
        "confirmations": confirmations,
        "causal_replay": True,
        "future_data_used_for_live_state": False,
        "retrospective_path_grouping_used": False,
        "research_only": True,
        "limitations": [
            "路径A为衰竭观察→趋势修复→共同严格周线确认的直接恢复实验；不是正式周期规则。",
            "路径B复用独立因果底部回踩状态机；其状态只在对应周末可见后记录。",
            "路径A与路径B可能同周触发确认；确认按日期只记录一次，并保留路径归属。",
            "确认后的13/26/52周收益与MAE只在独立事后审计中计算，不参与当周状态。",
        ],
    }
