"""Event-level deduplication and forward risk audit for ChiNext recovery signals.

Research-only: causal signal dates are clustered without using future prices;
forward outcomes are attached afterward for descriptive evaluation.
"""
from datetime import date


def event_level_recovery_audit(weekly_bars, weekly_signals, weekly_confirmations=None,
                               dedup_windows=(13, 26, 39), horizons=(13, 26, 52)):
    if any(int(x) < 1 for x in dedup_windows) or len(set(dedup_windows)) != len(dedup_windows):
        raise ValueError("dedup windows must be unique positive week counts")
    if any(int(x) < 1 for x in horizons) or len(set(horizons)) != len(horizons):
        raise ValueError("forward horizons must be unique positive week counts")
    bars = sorted(list(weekly_bars or []), key=lambda x: x[0])
    index = {d.isoformat(): i for i, (d, _) in enumerate(bars)}
    signals = sorted([dict(x) for x in (weekly_signals or []) if x.get("date") in index],
                     key=lambda x: x["date"])
    confirmations = sorted([dict(x) for x in (weekly_confirmations or []) if x.get("date") in index],
                           key=lambda x: x["date"])

    def forward(i):
        start = float(bars[i][1])
        out = {}
        for horizon in horizons:
            j = i + int(horizon)
            if j >= len(bars):
                out[str(horizon)] = {"status": "pending", "return_pct": None,
                                     "max_close_drawdown_pct": None}
            else:
                future = [float(x[1]) for x in bars[i + 1:j + 1]]
                out[str(horizon)] = {
                    "status": "complete",
                    "return_pct": round((float(bars[j][1]) / start - 1) * 100, 2),
                    "max_close_drawdown_pct": round((min(future) / start - 1) * 100, 2)
                    if future else 0
                }
        return out

    results = {}
    for window in dedup_windows:
        clusters, current = [], None
        for signal in signals:
            day = date.fromisoformat(signal["date"])
            if current is None or (day - date.fromisoformat(current["last"])).days > int(window) * 7:
                if current:
                    clusters.append(current)
                current = {"first": signal, "last": signal["date"], "items": [signal]}
            else:
                current["last"] = signal["date"]
                current["items"].append(signal)
        if current:
            clusters.append(current)
        events = []
        for cluster in clusters:
            first = cluster["first"]
            i = index[first["date"]]
            statuses = first.get("path_status") or {}
            phase_counts = {}
            for item in cluster["items"]:
                phase = item.get("phase", "unresolved")
                phase_counts[phase] = phase_counts.get(phase, 0) + 1
            linked = [x for x in confirmations if first["date"] <= x["date"] <= cluster["last"]]
            if not linked:
                linked = [x for x in confirmations if 0 <=
                          (date.fromisoformat(x["date"]) - date.fromisoformat(first["date"])).days <= 91]
            events.append({
                "start_date": first["date"], "end_signal_date": cluster["last"],
                "raw_signal_count": len(cluster["items"]),
                "phase_at_first_signal": first.get("phase", "unresolved"),
                "phase_counts_in_cluster": phase_counts,
                "monthly_context_date": first.get("monthly_context_date"),
                "path_status_at_first_signal": statuses,
                "bottom_path_active": any(statuses.get(k) in ("candidate", "confirmed")
                                          for k in ("v_shape_recovery", "slow_base_formation")),
                "continuation_active": statuses.get("bull_continuation") in ("watch", "candidate", "confirmed"),
                "linked_weekly_confirmation": linked[0].get("date") if linked else None,
                "forward_outcomes": forward(i)
            })
        phase_summary = {}
        for phase in ("major_bull_candidate", "bear_market_rally", "unresolved", "unclassified"):
            group = [x for x in events if x["phase_at_first_signal"] == phase]
            if group:
                phase_summary[phase] = {
                    "events": len(group),
                    "bottom_path_events": sum(x["bottom_path_active"] for x in group),
                    "continuation_events": sum(x["continuation_active"] for x in group),
                    "positive_forward_events": {
                        str(h): sum(x["forward_outcomes"][str(h)]["status"] == "complete" and
                                    x["forward_outcomes"][str(h)]["return_pct"] > 0 for x in group)
                        for h in horizons
                    }
                }
        results[str(window)] = {
            "deduplicated_event_count": len(events),
            "raw_signal_count": sum(x["raw_signal_count"] for x in events),
            "phase_summary": phase_summary, "events": events
        }

    cases = {}
    for day in ("2019-09-30", "2021-05-28", "2024-12-20"):
        item = next((x for x in signals if x["date"] == day), None)
        if item:
            i = index[day]
            cases[day] = {
                "phase": item.get("phase"),
                "monthly_context_date": item.get("monthly_context_date"),
                "path_status": item.get("path_status", {}),
                "forward_outcomes": forward(i)
            }
    return {
        "version": "1.4.1", "research_only": True,
        "raw_signal_count": len(signals),
        "dedup_windows_weeks": list(dedup_windows),
        "by_window": results, "diagnostic_cases": cases,
        "method": "周线候选/确认episode起始信号按13/26/39周间隔聚类，每簇以最早信号为代表；对照当时月线路径状态、严格周线确认链接，并统计代表信号后13/26/52周收盘收益及收盘价最大不利回撤。前瞻结果只用于事后风险评价。",
        "limitations": [
            "去重窗口是敏感性区间，不代表唯一正确窗口；簇数不等于独立市场周期数。",
            "前瞻收益和回撤只用周收盘价，不含周内极值、交易成本或可交易性。",
            "事后标签与未来结果不参与信号生成。",
            "小样本正收益计数不是准确率、成功率或概率。",
            "研究版不修改正式规则。"
        ]
    }


def bottom_candidate_precondition_audit(weekly_bars, monthly_path_states, weekly_signals,
                                        weekly_confirmations=None, historical_cycles=None,
                                        lookback_months=(6, 12, 18),
                                        dedup_days=91, horizons=(13, 26, 52)):
    if any(int(x) < 1 for x in lookback_months) or len(set(lookback_months)) != len(lookback_months):
        raise ValueError("lookback months must be unique positive integers")
    if int(dedup_days) < 1:
        raise ValueError("dedup_days must be positive")
    if any(int(x) < 1 for x in horizons) or len(set(horizons)) != len(horizons):
        raise ValueError("horizons must be unique positive week counts")

    bars = sorted(list(weekly_bars or []), key=lambda x: x[0])
    weekly_index = {d.isoformat(): i for i, (d, _) in enumerate(bars)}
    months = sorted(list(monthly_path_states or []), key=lambda x: x.get("date", ""))
    month_dates = [date.fromisoformat(x["date"]) for x in months]
    cycles = (historical_cycles or {}).get("cycles", [])

    def phase_at(day):
        matches = [x for x in cycles if x.get("start_trough_date") and x.get("peak_date")
                   and x["start_trough_date"] <= day <= x["peak_date"]]
        if not matches:
            aftermath = [x for x in cycles if x.get("cycle_type") == "bear_market_rally"
                         and x.get("peak_date") and x["peak_date"] < day
                         and any(t >= day for t in (x.get("end_trough_dates") or []))]
            if aftermath:
                return "bear_market_rally"
        matches.sort(key=lambda x: (0 if x.get("cycle_type") in
            ("major_bull_candidate", "bear_market_rally") else 1,
            -(x.get("threshold_support_count") or 0)))
        return matches[0].get("cycle_type", "unclassified") if matches else "unclassified"

    def future(i):
        base = float(bars[i][1])
        result = {}
        for h in horizons:
            j = i + int(h)
            if j >= len(bars):
                result[str(h)] = {"status": "pending", "return_pct": None,
                                  "max_close_drawdown_pct": None}
            else:
                closes = [float(x[1]) for x in bars[i+1:j+1]]
                result[str(h)] = {"status": "complete",
                    "return_pct": round((float(bars[j][1])/base-1)*100, 2),
                    "max_close_drawdown_pct": round((min(closes)/base-1)*100, 2) if closes else 0}
        return result

    signals = sorted([dict(x) for x in (weekly_signals or [])
                      if x.get("date") in weekly_index], key=lambda x: x["date"])
    # Cluster adjacent weekly watch/confirmation episodes so repeated snapshots do not
    # inflate the number of apparent independent observations.
    clusters, current = [], None
    for signal in signals:
        d = date.fromisoformat(signal["date"])
        if current is None or (d-date.fromisoformat(current["last_date"])).days > dedup_days:
            if current:
                clusters.append(current)
            current = {"first": signal, "last_date": signal["date"], "signals": [signal]}
        else:
            current["last_date"] = signal["date"]
            current["signals"].append(signal)
    if current:
        clusters.append(current)

    confirmation_dates = sorted([x.get("date") for x in (weekly_confirmations or [])
                                  if x.get("date") in weekly_index])
    events = []
    for cluster in clusters:
        first = cluster["first"]
        day = date.fromisoformat(first["date"])
        mi = max((i for i, md in enumerate(month_dates) if md <= day), default=None)
        candidate_dates = {"v_shape_recovery": [], "slow_base_formation": []}
        if mi is not None:
            for j in range(mi + 1):
                row = months[j]
                for key in candidate_dates:
                    status = ((row.get("paths") or {}).get(key) or {}).get("status")
                    if status in ("candidate", "confirmed"):
                        candidate_dates[key].append(row["date"])
        gate = {}
        for lookback in lookback_months:
            cutoff = day.replace(day=1)
            # Calendar-month boundary, independent of day count.
            y, m = cutoff.year, cutoff.month - int(lookback) + 1
            while m <= 0:
                y -= 1
                m += 12
            start = date(y, m, 1)
            v_dates = [x for x in candidate_dates["v_shape_recovery"]
                       if start <= date.fromisoformat(x) <= day]
            s_dates = [x for x in candidate_dates["slow_base_formation"]
                       if start <= date.fromisoformat(x) <= day]
            gate[str(lookback)] = {
                "pass": bool(v_dates or s_dates),
                "v_shape_candidate_dates": v_dates,
                "slow_base_candidate_dates": s_dates,
                "latest_candidate_date": max(v_dates+s_dates) if v_dates or s_dates else None
            }
        i = weekly_index[first["date"]]
        nearby_conf = [x for x in confirmation_dates if first["date"] <= x <= cluster["last_date"]]
        if not nearby_conf:
            nearby_conf = [x for x in confirmation_dates if 0 <=
                (date.fromisoformat(x)-day).days <= 91]
        events.append({
            "date": first["date"], "end_signal_date": cluster["last_date"],
            "raw_signal_count": len(cluster["signals"]),
            "signal_state": first.get("state"),
            "phase": phase_at(first["date"]),
            "lookback_gate": gate,
            "linked_strict_confirmation": nearby_conf[0] if nearby_conf else None,
            "forward_outcomes": future(i)
        })

    by_window = {}
    for lookback in lookback_months:
        passed = [e for e in events if e["lookback_gate"][str(lookback)]["pass"]]
        rejected = [e for e in events if not e["lookback_gate"][str(lookback)]["pass"]]
        phase_summary = {}
        for phase in ("major_bull_candidate", "bear_market_rally", "unclassified"):
            group = [e for e in events if e["phase"] == phase]
            if group:
                phase_summary[phase] = {
                    "events": len(group),
                    "gate_pass": sum(e["lookback_gate"][str(lookback)]["pass"] for e in group),
                    "gate_reject": sum(not e["lookback_gate"][str(lookback)]["pass"] for e in group),
                    "positive_forward_events": {str(h): sum(
                        e["forward_outcomes"][str(h)]["status"] == "complete" and
                        e["forward_outcomes"][str(h)]["return_pct"] > 0 for e in group)
                        for h in horizons}
                }
        years = {}
        for event in events:
            year = event["date"][:4]
            row = years.setdefault(year, {"events": 0, "gate_pass": 0, "gate_reject": 0,
                                          "phases": {}, "positive_52w": 0, "complete_52w": 0})
            row["events"] += 1
            passed_event = event["lookback_gate"][str(lookback)]["pass"]
            row["gate_pass"] += int(passed_event)
            row["gate_reject"] += int(not passed_event)
            row["phases"][event["phase"]] = row["phases"].get(event["phase"], 0) + 1
            outcome = event["forward_outcomes"].get("52", {})
            if outcome.get("status") == "complete":
                row["complete_52w"] += 1
                row["positive_52w"] += int(outcome["return_pct"] > 0)
        by_window[str(lookback)] = {
            "events": len(events), "gate_pass": len(passed), "gate_reject": len(rejected),
            "phase_summary": phase_summary, "chronological_year_cohorts": years,
            "events_detail": [{k: e[k] for k in ("date", "phase", "lookback_gate",
                "linked_strict_confirmation", "forward_outcomes")} for e in events]
        }

    confirmation_audit = []
    for day in confirmation_dates:
        d = date.fromisoformat(day)
        mi = max((i for i, md in enumerate(month_dates) if md <= d), default=None)
        row = {"date": day, "phase": phase_at(day), "lookback_gate": {}}
        for lookback in lookback_months:
            cutoff = d.replace(day=1)
            y, m = cutoff.year, cutoff.month-int(lookback)+1
            while m <= 0:
                y -= 1
                m += 12
            start = date(y, m, 1)
            found = []
            if mi is not None:
                for monthly in months[:mi+1]:
                    md = date.fromisoformat(monthly["date"])
                    if start <= md <= d and any(
                        ((monthly.get("paths") or {}).get(key) or {}).get("status") in ("candidate", "confirmed")
                        for key in ("v_shape_recovery", "slow_base_formation")):
                        found.append(monthly["date"])
            row["lookback_gate"][str(lookback)] = {"pass": bool(found), "candidate_months": found}
        row["forward_outcomes"] = future(weekly_index[day])
        confirmation_audit.append(row)

    diagnostics = {}
    for target in ("2019-09-30", "2021-05-28", "2024-12-20"):
        found = next((e for e in events if e["date"] == target), None)
        if found:
            diagnostics[target] = found

    return {
        "version": "1.4.2", "research_only": True,
        "raw_weekly_signal_count": len(signals), "deduplicated_event_count": len(events),
        "dedup_days": int(dedup_days), "lookback_months": list(lookback_months),
        "by_lookback": by_window, "strict_confirmation_audit": confirmation_audit,
        "diagnostic_cases": diagnostics,
        "method": "每个周线候选/确认事件只使用信号日及以前已经完成的月线EMA路径状态；在6/12/18个自然月窗口内，若V形或慢底路径曾达到candidate/confirmed，则通过底部候选前置门槛。周线信号按91天聚类，每簇以最早信号为代表。按事件发生年份顺序报告滚动留出队列，不在全样本上拟合门槛。严格周线确认另行审计其前置候选覆盖。事后周期标签和未来收益仅用于结果评价。",
        "limitations": [
            "年度队列是时间顺序留出审计，不是经过训练/优化的统计模型；候选窗口为预设敏感性参数。",
            "候选状态本身来自研究路径，不能等同于真实底部或未来牛市概率。",
            "历史周期标签来自事后重建，仅用于分组，不参与信号生成。",
            "前瞻收益和最大不利回撤仅使用周收盘价，不包含周内波动、成本与可交易性。",
            "历史事件数量少且彼此相关，计数不是准确率、成功率或概率。",
            "本研究不修改正式策略A、六阶段、仓位阈值或cron。"
        ]
    }


def bottom_candidate_lifecycle_audit(monthly_path_states, weekly_signals,
                                      dedup_days=91, expiry_months=(3, 6, 9, 12, 18),
                                      as_of_date=None, analysis_start="2013-01-01"):
    """Research candidate expiry/invalidation using only completed monthly states."""
    if int(dedup_days) < 1:
        raise ValueError("dedup_days must be positive")
    if any(int(x) < 1 for x in expiry_months) or len(set(expiry_months)) != len(expiry_months):
        raise ValueError("expiry months must be unique positive integers")

    months = sorted(list(monthly_path_states or []), key=lambda x: x.get("date", ""))
    month_dates = [date.fromisoformat(x["date"]) for x in months]
    path_names = ("v_shape_recovery", "slow_base_formation")

    def month_age(start, end):
        a, b = date.fromisoformat(start), date.fromisoformat(end)
        return (b.year - a.year) * 12 + b.month - a.month

    def deterioration_at(index, start_date, streak):
        start_index = next((i for i, d in enumerate(month_dates)
                            if d >= date.fromisoformat(start_date)), None)
        if start_index is None:
            return None
        run = 0
        for i in range(start_index, index + 1):
            row = months[i]
            ema20 = row.get("ema20_slope_3m_pct")
            price50 = row.get("price_vs_ema50_pct")
            bad = (int(row.get("ema_negative_slope_count") or 0) >= 5 and
                   ema20 is not None and float(ema20) < 0 and
                   price50 is not None and float(price50) < 0)
            run = run + 1 if bad else 0
            if run >= streak:
                return row["date"]
        return None

    def latest_episode(key, index):
        starts = []
        for j in range(index + 1):
            p = (months[j].get("paths") or {}).get(key) or {}
            start = p.get("candidate_start_date")
            if p.get("status") in ("candidate", "confirmed") and start and start not in starts:
                starts.append(start)
        if not starts:
            return None
        start = max(starts)
        active_rows = []
        for j in range(index + 1):
            p = (months[j].get("paths") or {}).get(key) or {}
            if p.get("candidate_start_date") == start and p.get("status") in ("candidate", "confirmed"):
                active_rows.append(j)
        last_active_index = active_rows[-1]
        current_path = (months[index].get("paths") or {}).get(key) or {}
        state_active = (current_path.get("status") in ("candidate", "confirmed") and
                        current_path.get("candidate_start_date") == start)
        next_row = months[last_active_index + 1] if last_active_index + 1 < len(months) else None
        next_status = ((next_row.get("paths") or {}).get(key) or {}).get("status") if next_row else "pending"
        return {
            "candidate_start_date": start,
            "age_months": month_age(start, months[index]["date"]),
            "current_status": current_path.get("status", "inactive"),
            "state_active": state_active,
            "last_active_month": months[last_active_index]["date"],
            "state_end_status": next_status,
            "deterioration_2m_date": deterioration_at(index, start, 2),
            "deterioration_3m_date": deterioration_at(index, start, 3)
        }

    def snapshot(day):
        d = date.fromisoformat(day)
        mi = max((i for i, md in enumerate(month_dates) if md <= d), default=None)
        if mi is None:
            return {"signal_date": day, "monthly_context_date": None,
                    "paths": {}, "current_path_states": {},
                    "latest_episodes": {}, "expiry": {}}
        row = months[mi]
        active = {}
        latest = {}
        current_path_states = {}
        for key in path_names:
            current_path = (row.get("paths") or {}).get(key) or {}
            current_path_states[key] = {
                "status": current_path.get("status", "unavailable"),
                "watch": bool(current_path.get("watch", False)),
                "candidate": bool(current_path.get("candidate", False)),
                "candidate_start_date": current_path.get("candidate_start_date"),
                "streak_months": int(current_path.get("streak_months") or 0),
            }
            episode = latest_episode(key, mi)
            if episode:
                latest[key] = episode
                if episode["state_active"]:
                    active[key] = episode
        expiry = {}
        for ttl in expiry_months:
            age_valid = {k: v for k, v in latest.items() if v["age_months"] <= int(ttl)}
            state_valid = {k: v for k, v in age_valid.items() if v["state_active"]}
            pass2 = [k for k, v in state_valid.items() if not v["deterioration_2m_date"]]
            pass3 = [k for k, v in state_valid.items() if not v["deterioration_3m_date"]]
            expiry[str(ttl)] = {
                "active_path_count": len(active),
                "age_valid_paths": sorted(age_valid),
                "state_active_paths": sorted(state_valid),
                "pass_with_2m_invalidation": sorted(pass2),
                "pass_with_3m_invalidation": sorted(pass3),
                "pass_2m": bool(pass2), "pass_3m": bool(pass3)
            }
        return {"signal_date": day, "monthly_context_date": row["date"],
                "paths": active, "current_path_states": current_path_states,
                "latest_episodes": latest, "expiry": expiry}

    signals = sorted([dict(x) for x in (weekly_signals or [])
                      if x.get("date")], key=lambda x: x["date"])
    clusters, current = [], None
    for signal in signals:
        d = date.fromisoformat(signal["date"])
        if current is None or (d - date.fromisoformat(current["last"]["date"])).days > dedup_days:
            if current:
                clusters.append(current)
            current = {"first": signal, "last": signal, "signals": [signal]}
        else:
            current["last"] = signal
            current["signals"].append(signal)
    if current:
        clusters.append(current)

    events = []
    for cluster in clusters:
        first, last = cluster["first"], cluster["last"]
        events.append({
            "event_start_date": first["date"], "event_end_date": last["date"],
            "raw_signal_count": len(cluster["signals"]),
            "phase": first.get("phase", "unclassified"),
            "early_warning_snapshot": snapshot(first["date"]),
            "latest_signal_snapshot": snapshot(last["date"])
        })

    episodes = {}
    for i, row in enumerate(months):
        for key in path_names:
            p = (row.get("paths") or {}).get(key) or {}
            start = p.get("candidate_start_date")
            if (p.get("status") not in ("candidate", "confirmed") or not start
                    or start < analysis_start):
                continue
            episode = episodes.setdefault((key, start), {
                "path": key, "candidate_start_date": start,
                "first_active_month": row["date"], "last_active_month": row["date"],
                "active_months": 0
            })
            episode["last_active_month"] = row["date"]
            episode["active_months"] += 1
    lifecycle = []
    for (key, start), episode in sorted(episodes.items(), key=lambda x: (x[0][1], x[0][0])):
        last_index = next(i for i, row in enumerate(months) if row["date"] == episode["last_active_month"])
        next_row = months[last_index + 1] if last_index + 1 < len(months) else None
        episode["next_month_status"] = ((next_row.get("paths") or {}).get(key) or {}).get("status") if next_row else "pending"
        episode["ended_by_state_machine"] = bool(next_row and episode["next_month_status"] not in ("candidate", "confirmed"))
        episode["first_deterioration_2m_date"] = deterioration_at(len(months) - 1, start, 2) if months else None
        episode["first_deterioration_3m_date"] = deterioration_at(len(months) - 1, start, 3) if months else None
        lifecycle.append(episode)

    # Make candidate restarts explicit. Slow-base candidates may reactivate
    # within the same 12-month compression-watch window; a fresh watch trigger
    # starts a new window and therefore a new candidate-generation context.
    restart_summary = {}
    for key in path_names:
        path_episodes = sorted(
            [x for x in lifecycle if x["path"] == key],
            key=lambda x: (x["first_active_month"], x["candidate_start_date"])
        )
        previous = None
        same_window_reactivations = 0
        new_window_restarts = 0
        for sequence, episode in enumerate(path_episodes, 1):
            episode["episode_sequence"] = sequence
            episode["previous_candidate_start_date"] = previous["candidate_start_date"] if previous else None
            episode["gap_months_from_previous_active"] = (
                month_age(previous["last_active_month"], episode["first_active_month"])
                if previous else None
            )
            last_index = next(i for i, row in enumerate(months)
                              if row["date"] == episode["first_active_month"])
            if key == "slow_base_formation":
                watch_age, watch_start = 0, None
                for j in range(last_index + 1):
                    watch = ((months[j].get("paths") or {}).get(key) or {}).get("watch", False)
                    if watch:
                        watch_age, watch_start = 1, months[j]["date"]
                    elif watch_age:
                        watch_age += 1
                        if watch_age > 12:
                            watch_age, watch_start = 0, None
                episode["watch_window_start_date"] = watch_start
                episode["watch_window_age_months"] = watch_age
                prior_watch_start = previous.get("watch_window_start_date") if previous else None
                same_window = bool(previous and watch_start and watch_start == prior_watch_start)
                episode["restart_type"] = (
                    "first_candidate" if previous is None else
                    "reactivation_within_same_watch_window" if same_window else
                    "new_watch_window_restart"
                )
                if same_window:
                    same_window_reactivations += 1
                elif previous:
                    new_window_restarts += 1
            else:
                episode["watch_window_start_date"] = None
                episode["watch_window_age_months"] = None
                episode["restart_type"] = "first_candidate" if previous is None else "new_candidate_after_prior_episode"

            next_status = episode.get("next_month_status")
            if next_status == "pending":
                episode["termination_reason"] = "pending_at_data_end"
            elif next_status == "watch":
                episode["termination_reason"] = "candidate_condition_lost_watch_remains"
            elif next_status == "inactive":
                episode["termination_reason"] = "candidate_and_watch_inactive"
            else:
                episode["termination_reason"] = "candidate_state_changed"
            previous = episode

        restart_summary[key] = {
            "candidate_episode_count": len(path_episodes),
            "restart_count": max(0, len(path_episodes) - 1),
            "same_watch_window_reactivations": same_window_reactivations,
            "new_watch_window_restarts": new_window_restarts,
        }

    summary = {}
    for ttl in expiry_months:
        rows = [e["latest_signal_snapshot"]["expiry"][str(ttl)] for e in events]
        summary[str(ttl)] = {
            "events": len(events),
            "historical_episode_paths": sum(bool(x["age_valid_paths"]) for x in rows),
            "active_paths": sum(bool(x["state_active_paths"]) for x in rows),
            "age_valid": sum(bool(x["age_valid_paths"]) for x in rows),
            "pass_2m_invalidation": sum(x["pass_2m"] for x in rows),
            "pass_3m_invalidation": sum(x["pass_3m"] for x in rows),
            "reject_2m_invalidation": sum(not x["pass_2m"] for x in rows),
            "reject_3m_invalidation": sum(not x["pass_3m"] for x in rows)
        }

    effective_as_of = as_of_date or (months[-1]["date"] if months else None)
    current_snapshot = snapshot(effective_as_of) if effective_as_of else {
        "signal_date": None, "monthly_context_date": None, "paths": {},
        "current_path_states": {}, "latest_episodes": {}, "expiry": {}
    }

    diagnostics = {}
    for target in ("2019-09-30", "2021-05-28", "2024-12-20", "2025-08-08"):
        found = next((e for e in events if e["event_start_date"] == target), None)
        if found:
            diagnostics[target] = found

    return {
        "version": "1.4.5", "research_only": True,
        "as_of_date": effective_as_of, "analysis_start": analysis_start,
        "dedup_days": int(dedup_days), "expiry_months": list(expiry_months),
        "deterioration_streaks": [2, 3],
        "event_count": len(events), "events": events,
        "expiry_sensitivity": summary, "candidate_lifecycle": lifecycle,
        "candidate_restart_summary": restart_summary,
        "current_snapshot": current_snapshot,
        "diagnostic_cases": diagnostics,
        "method": "候选生命周期仅统计2013-01-01及之后启动的candidate/confirmed事件，较早月线仅作EMA预热与信号日前历史背景；只使用信号日前最近一个已完成自然月。有效条件要求候选仍处于candidate/confirmed、年龄未超过3/6/9/12/18个月，并且没有连续2/3个完整月同时出现EMA负斜率数≥5、EMA20三月斜率<0、价格低于EMA50。另行记录候选条件中断、慢底12个月观察窗口内再激活、观察窗口重启及最新完整月状态。每个91天事件簇展示最早预警和最后信号时点。事后标签不参与信号生成。",
        "limitations": [
            "有效期窗口和结构恶化组合均为敏感性实验，不是冻结门槛。",
            "候选状态机转为watch可能代表阶段推进或条件消失，不等同于熊市确认。",
            "结构恶化要求EMA50价格偏离数据可用；缺失不视为恶化或通过证据。",
            "样本量小、事件聚类相关；计数不是准确率、成功率或概率。",
            "不修改正式策略A、正式六阶段、仓位阈值或cron。"
        ]
    }




def bottom_candidate_exit_classification_audit(monthly_path_states, horizons=(3, 6, 12),
                                                analysis_start="2013-01-01",
                                                classification_window_months=12,
                                                min_negative_slope_count=5,
                                                deterioration_streak_months=2,
                                                min_positive_slope_count=5):
    """Classify candidate exits with a bounded, causal post-exit evidence window."""
    if any(int(x) < 1 for x in horizons) or len(set(horizons)) != len(horizons):
        raise ValueError("horizons must be unique positive integers")
    if int(classification_window_months) < 1:
        raise ValueError("classification window must be positive")
    if int(min_negative_slope_count) < 1 or int(min_positive_slope_count) < 1 or int(deterioration_streak_months) < 1:
        raise ValueError("slope counts and deterioration streak must be positive")
    months = sorted([x for x in (monthly_path_states or [])
                     if x.get("date", "") >= analysis_start], key=lambda x: x.get("date", ""))
    path_keys = ("v_shape_recovery", "slow_base_formation")
    episodes = {}
    for i, row in enumerate(months):
        for key in path_keys:
            path = (row.get("paths") or {}).get(key) or {}
            start_date = path.get("candidate_start_date")
            if path.get("status") not in ("candidate", "confirmed") or not start_date or start_date < analysis_start:
                continue
            item = episodes.setdefault((key, start_date), {
                "path": key, "candidate_start_date": start_date,
                "last_active_index": i, "active_months": 0
            })
            item["last_active_index"] = i
            item["active_months"] += 1

    def deterioration(row):
        return (int(row.get("ema_negative_slope_count") or 0) >= 5
                and row.get("ema20_slope_3m_pct") is not None
                and float(row["ema20_slope_3m_pct"]) < 0
                and row.get("price_vs_ema50_pct") is not None
                and float(row["price_vs_ema50_pct"]) < 0)

    results = []
    for item in sorted(episodes.values(), key=lambda x: (x["candidate_start_date"], x["path"])):
        end_i = item["last_active_index"]
        exit_i = end_i + 1
        base_fields = {"path": item["path"], "candidate_start_date": item["candidate_start_date"],
                       "active_months": item["active_months"], "last_active_month": months[end_i]["date"]}
        if exit_i >= len(months):
            results.append({**base_fields, "exit_month": None, "exit_status": "pending",
                "classification": "pending", "evidence": ["尚无候选退出后的完整月线"],
                "forward_outcomes": {str(h): {"status": "pending", "return_pct": None,
                    "max_drawdown_pct": None} for h in horizons}})
            continue
        exit_row = months[exit_i]
        exit_status = ((exit_row.get("paths") or {}).get(item["path"]) or {}).get("status", "inactive")
        evidence_rows = months[exit_i:min(len(months), exit_i + int(classification_window_months))]
        deterioration_streak, deterioration_date = 0, None
        for row in evidence_rows:
            deterioration_streak = deterioration_streak + 1 if deterioration(row) else 0
            if deterioration_streak >= int(deterioration_streak_months):
                deterioration_date = row["date"]
                break
        progression_date = None
        for row in evidence_rows:
            continuation = ((row.get("paths") or {}).get("bull_continuation") or {}).get("status")
            ema20 = (row.get("ema") or {}).get("20")
            slope = row.get("ema20_slope_3m_pct")
            close = row.get("close")
            positive_slope_count = int(row.get("ema_positive_slope_count") or 0)
            positive_structure = (slope is not None and float(slope) > 0
                and ((ema20 is not None and close is not None and float(close) > float(ema20))
                     or positive_slope_count >= int(min_positive_slope_count)))
            if continuation in ("candidate", "confirmed") or positive_structure:
                progression_date = row["date"]
                break
        if deterioration_date and progression_date:
            classification = "mixed_conflicting_evidence"
            evidence = ["退出后观察窗口内出现趋势推进证据", "同一观察窗口内也出现达到设定长度的连续月线结构恶化"]
        elif deterioration_date:
            classification = "structural_break"
            evidence = ["退出后观察窗口内连续达到设定月数满足EMA负斜率广度、EMA20下行且价格低于EMA50"]
        elif progression_date:
            classification = "trend_progression"
            evidence = ["退出前后12个月内出现多头延续候选/确认，或价格站上EMA20且EMA20斜率转正"]
        else:
            classification = "neutral_unresolved"
            evidence = ["观察窗口内尚无足够趋势推进或结构破坏证据"]
        outcomes, base = {}, float(exit_row.get("close") or 0)
        for horizon in horizons:
            target_i = exit_i + int(horizon)
            if target_i >= len(months) or base <= 0:
                outcomes[str(horizon)] = {"status": "pending", "return_pct": None, "max_drawdown_pct": None}
            else:
                window = [float(x["close"]) for x in months[exit_i + 1:target_i + 1] if x.get("close") is not None]
                outcomes[str(horizon)] = {"status": "complete",
                    "return_pct": round((float(months[target_i]["close"]) / base - 1) * 100, 2),
                    "max_drawdown_pct": round((min(window) / base - 1) * 100, 2) if window else 0}
        results.append({**base_fields, "exit_month": exit_row["date"], "exit_status": exit_status,
            "classification": classification, "classification_window_months": int(classification_window_months),
            "min_negative_slope_count": int(min_negative_slope_count),
            "deterioration_streak_months": int(deterioration_streak_months),
            "min_positive_slope_count": int(min_positive_slope_count),
            "progression_evidence_date": progression_date, "structural_break_date": deterioration_date,
            "evidence": evidence, "forward_outcomes": outcomes})
    labels = ("trend_progression", "structural_break", "mixed_conflicting_evidence",
              "neutral_unresolved", "pending")
    counts = {label: sum(x["classification"] == label for x in results) for label in labels}
    return {"version": "1.4.5", "research_only": True, "analysis_start": analysis_start,
        "classification_window_months": int(classification_window_months),
        "min_negative_slope_count": int(min_negative_slope_count),
        "deterioration_streak_months": int(deterioration_streak_months),
        "min_positive_slope_count": int(min_positive_slope_count),
        "candidate_exit_count": len(results), "classification_counts": counts, "events": results,
        "method": "按每条路径最后一个candidate/confirmed完整月确定退出点；从退出后的第一个完整月开始观察至多设定月数的局部窗口，防止多年后的行情反转污染退出原因。趋势推进证据为多头延续candidate/confirmed，或EMA20三月斜率转正且至少5条快线EMA斜率转正；结构破坏要求连续两个月EMA负斜率数≥5、EMA20三月斜率<0且价格低于EMA50。两类证据同窗出现归为冲突；无证据则中性未决。仅统计2013-01-01之后启动的候选。",
        "limitations": ["退出分类为研究版回溯审计，不是退出当时即可获得的实时判断。",
            "多头延续状态与价格/均线结构证据并非独立证据，不能重复计权。",
            "局部观察窗和结构门槛均为敏感性实验，不冻结为正式规则。",
            "前瞻收益和回撤使用月收盘价，不含月内极值、成本或可交易性。",
            "V形与慢底可能属于同一恢复过程，路径计数不是独立事件数。",
            "不修改策略A、正式六阶段、仓位阈值或cron。"]}



def bottom_candidate_exit_robustness_audit(monthly_path_states, analysis_start="2013-01-01"):
    """Stress-test exit classifications across predeclared windows and thresholds."""
    configs = []
    for window in (3, 6, 12):
        for negative_count in (4, 5, 6):
            for deterioration_streak in (2, 3):
                for positive_count in (4, 5, 6):
                    configs.append({
                        "window": window, "negative_count": negative_count,
                        "deterioration_streak": deterioration_streak,
                        "positive_count": positive_count
                    })
    runs = []
    for cfg in configs:
        audit = bottom_candidate_exit_classification_audit(
            monthly_path_states, horizons=(3, 6, 12), analysis_start=analysis_start,
            classification_window_months=cfg["window"],
            min_negative_slope_count=cfg["negative_count"],
            deterioration_streak_months=cfg["deterioration_streak"],
            min_positive_slope_count=cfg["positive_count"])
        runs.append((cfg, audit))
    event_maps = {}
    for cfg, audit in runs:
        for event in audit["events"]:
            key = (event["path"], event["candidate_start_date"])
            event_maps.setdefault(key, []).append({
                "config": cfg, "classification": event["classification"],
                "exit_month": event.get("exit_month")
            })
    events = []
    for (path, start_date), observations in sorted(event_maps.items(), key=lambda x: (x[0][1], x[0][0])):
        counts = {}
        for item in observations:
            counts[item["classification"]] = counts.get(item["classification"], 0) + 1
        dominant = max(counts, key=counts.get)
        stable_count = counts[dominant]
        events.append({
            "path": path, "candidate_start_date": start_date,
            "config_count": len(observations), "classification_counts": counts,
            "dominant_classification": dominant,
            "dominant_share_pct": round(stable_count / len(observations) * 100, 1),
            "classification_stable": len(counts) == 1,
            "exit_months": sorted(set(x["exit_month"] for x in observations if x["exit_month"]))
        })
    total = len(runs)
    aggregate = {}
    for _, audit in runs:
        for label, count in audit["classification_counts"].items():
            aggregate[label] = aggregate.get(label, 0) + count
    aggregate = {k: {"event_config_observations": v,
                     "share_pct": round(v / max(1, sum(aggregate.values())) * 100, 1)}
                 for k, v in aggregate.items()}
    cohort = {}
    for event in events:
        year = event["candidate_start_date"][:4]
        slot = cohort.setdefault(year, {"event_count": 0, "fully_stable_events": 0,
                                         "mean_dominant_share_pct": 0.0})
        slot["event_count"] += 1
        slot["fully_stable_events"] += int(event["classification_stable"])
        slot["mean_dominant_share_pct"] += event["dominant_share_pct"]
    for slot in cohort.values():
        slot["mean_dominant_share_pct"] = round(slot["mean_dominant_share_pct"] / slot["event_count"], 1)
    diagnostics = {}
    for year in ("2019", "2021", "2024", "2025"):
        diagnostics[year] = [x for x in events if x["candidate_start_date"].startswith(year)]
    return {
        "version": "1.4.5", "research_only": True,
        "configuration_count": total, "classification_observation_count": sum(
            len(audit["events"]) for _, audit in runs),
        "sensitivity_grid": {
            "classification_windows_months": [3, 6, 12],
            "min_negative_slope_count": [4, 5, 6],
            "deterioration_streak_months": [2, 3],
            "min_positive_slope_count": [4, 5, 6]
        },
        "aggregate_classification_mix": aggregate,
        "event_stability": events, "year_cohorts": cohort,
        "key_year_diagnostics": diagnostics,
        "interpretation": "dominant_share_pct是预设参数组合中该事件被归入主导类别的比例，只表示规则敏感性稳定程度，不是市场概率、成功率或准确率。年度队列仅用于时间顺序分层检查，没有用未来年份调参。",
        "limitations": [
            "参数组合是压力测试网格，不是训练或优化后的最佳门槛。",
            "同一恢复过程的V形与慢底记录可能重叠，不能视为独立周期。",
            "年度分组样本很少，不能据此推断泛化能力。",
            "退出分类使用退出后完整月线，是回溯研究，不是实时退出信号。",
            "不修改策略A、正式六阶段、仓位阈值或cron。"
        ]
    }
