"""周线严格确认 × 月线EMA路径跨层事件审计（研究版，V1.4.6）。"""
from __future__ import annotations
from datetime import date

PATH_KEYS = ("v_shape_recovery", "slow_base_formation", "bull_continuation")
BOTTOM_KEYS = ("v_shape_recovery", "slow_base_formation")

def _forward_outcome(closes, index, horizon):
    sample = closes[index + 1:index + 1 + horizon]
    complete = len(sample) == horizon
    return {"complete": complete, "observed_weeks": len(sample),
        "return_pct": round((sample[-1] / closes[index] - 1) * 100, 2) if complete and sample else None,
        "mfe_pct": round((max(sample) / closes[index] - 1) * 100, 2) if sample else None,
        "mae_pct": round(min(0.0, (min(sample) / closes[index] - 1) * 100), 2) if sample else None}

def _median(values):
    ordered = sorted(float(x) for x in values if x is not None)
    if not ordered:
        return None
    middle = len(ordered) // 2
    value = ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2
    return round(value, 2)


def _cohort_outcome_summary(events, weekly_index, dedup_windows, horizons):
    """Descriptive forward outcomes by as-of monthly path, after event de-duplication."""
    result = {}
    cohort_names = ("bottom_path_candidate", "bull_continuation_only", "neither")
    for window in dedup_windows:
        selected = []
        last_index = None
        for event in events:
            index = weekly_index[event["confirmation_date"]]
            if last_index is None or index - last_index >= int(window):
                selected.append(event)
                last_index = index
        groups = {name: [] for name in cohort_names}
        for event in selected:
            if event["bottom_path_coverage_at_confirmation"]:
                cohort = "bottom_path_candidate"
            elif event["bull_continuation_context"]:
                cohort = "bull_continuation_only"
            else:
                cohort = "neither"
            groups[cohort].append(event)
        window_result = {}
        for cohort, cohort_events in groups.items():
            horizon_result = {}
            for horizon in horizons:
                matured = [event["forward_outcomes"][str(horizon)]
                           for event in cohort_events
                           if event["forward_outcomes"][str(horizon)]["complete"]]
                returns = [x["return_pct"] for x in matured]
                horizon_result[str(horizon)] = {
                    "matured_event_count": len(matured),
                    "median_return_pct": _median(returns),
                    "median_mae_pct": _median([x["mae_pct"] for x in matured]),
                    "median_mfe_pct": _median([x["mfe_pct"] for x in matured]),
                    "positive_return_event_count": sum(x > 0 for x in returns),
                }
            window_result[cohort] = {
                "event_count": len(cohort_events),
                "horizons": horizon_result,
            }
        result[str(window)] = {
            "selected_event_count": len(selected),
            "cohorts": window_result,
        }
    return result


def weekly_monthly_cross_layer_audit(weekly_states, monthly_path_states,
        strict_confirmation_path_audit=None, confirmation_quality_audit=None,
        horizons=(13, 26, 52), dedup_windows=(13, 26, 39), analysis_start="2013-01-01"):
    """Link each first weekly strict-bull confirmation to the latest completed month."""
    weekly = sorted(list(weekly_states or []), key=lambda x: x["date"])
    months = sorted(list(monthly_path_states or []), key=lambda x: x["date"])
    if any(int(h) < 1 for h in horizons) or any(int(w) < 1 for w in dedup_windows):
        raise ValueError("horizons and dedup_windows must be positive")
    if any("date" not in x or "close" not in x for x in weekly):
        raise ValueError("weekly_states must contain date and close")
    if not weekly:
        return {"version":"1.4.7","as_of_date":None,"confirmation_event_count":0,
            "events":[],"dedup_sensitivity":{},"case_diagnostics":{},
            "research_only":True,"future_data_used_for_features":False}
    weekly_index = {row["date"]: i for i,row in enumerate(weekly)}
    closes = [float(row["close"]) for row in weekly]
    confirmations = {}
    for item in strict_confirmation_path_audit or []:
        day = item.get("date")
        if day and day >= analysis_start:
            confirmations.setdefault(day, {}).update({"source_monthly_path_audit":True,
                "phase":item.get("phase"),"reported_monthly_context_date":item.get("monthly_context_date"),
                "reported_paths":item.get("paths") or {}})
    for item in (confirmation_quality_audit or {}).get("events", []):
        day = item.get("confirmation_date")
        if day and day >= analysis_start:
            confirmations.setdefault(day, {}).update({"source_confirmation_quality_audit":True,
                "as_of_features":item.get("as_of_features") or {},
                "forward_outcomes_from_source":item.get("forward_outcomes") or {}})
    def latest_month(day):
        found = None
        for row in months:
            if row["date"] <= day: found = row
            else: break
        return found
    events = []
    for day in sorted(confirmations):
        if day not in weekly_index: continue
        i = weekly_index[day]
        context = latest_month(day)
        context_index = months.index(context) if context is not None else -1
        trailing = months[max(0,context_index-11):context_index+1] if context_index >= 0 else []
        paths = (context or {}).get("paths") or {}
        path_snapshot = {}
        for key in PATH_KEYS:
            current = paths.get(key) or {}
            status = current.get("status","unavailable")
            active = status in ("candidate","confirmed")
            start = current.get("candidate_start_date") if active else None
            path_snapshot[key] = {"status":status,"candidate_active_at_confirmation":active,
                "candidate_start_date":start,
                "candidate_lead_days":(date.fromisoformat(day)-date.fromisoformat(start)).days if start else None,
                "active_months_in_prior_3m":sum((x.get("paths") or {}).get(key,{}).get("status") in ("candidate","confirmed") for x in trailing[-3:]),
                "active_months_in_prior_6m":sum((x.get("paths") or {}).get(key,{}).get("status") in ("candidate","confirmed") for x in trailing[-6:]),
                "active_months_in_prior_12m":sum((x.get("paths") or {}).get(key,{}).get("status") in ("candidate","confirmed") for x in trailing)}
        bottom_active = [key for key in BOTTOM_KEYS if path_snapshot[key]["candidate_active_at_confirmation"]]
        events.append({"confirmation_date":day,"confirmation_close":round(closes[i],3),
            "monthly_context_date":context.get("date") if context else None,
            "monthly_state":context.get("monthly_state") if context else None,
            "fan_width_pct":context.get("fan_width_pct") if context else None,
            "ema_positive_slope_count":context.get("ema_positive_slope_count") if context else None,
            "ema_negative_slope_count":context.get("ema_negative_slope_count") if context else None,
            "ema20_slope_3m_pct":context.get("ema20_slope_3m_pct") if context else None,
            "price_vs_ema50_pct":context.get("price_vs_ema50_pct") if context else None,
            "paths":path_snapshot,"bottom_path_coverage_at_confirmation":bool(bottom_active),
            "active_bottom_paths":bottom_active,
            "bull_continuation_context":path_snapshot["bull_continuation"]["status"] in ("watch","candidate","confirmed"),
            "source_flags":confirmations[day],"as_of_features_cutoff":day,
            "uses_future_data_for_features":False,
            "forward_outcomes":{str(h):_forward_outcome(closes,i,int(h)) for h in horizons}})
    sensitivity = {}
    for window in dedup_windows:
        selected=[]; last_index=None
        for event in events:
            idx=weekly_index[event["confirmation_date"]]
            if last_index is None or idx-last_index >= int(window):
                selected.append(event["confirmation_date"]); last_index=idx
        sensitivity[str(window)]={"deduplicated_event_count":len(selected),"dates":selected}
    targets={"2013_recovery_confirmation":"2013-03-22",
        "2019_recovery_confirmation":"2019-09-30",
        "2021_false_confirmation":"2021-05-28","2024_recovery_confirmation":"2024-12-20"}
    by_date={x["confirmation_date"]:x for x in events}
    cases={}
    for label,target in targets.items():
        match=by_date.get(target)
        cases[label]=({"target_date":target,"match_status":"not_found_as_first_confirmation_event",
            "interpretation":"目标日期未出现在本轮严格周线首确认事件集中；不得声称已完成该案例验证。"}
            if match is None else {"target_date":target,"match_status":"matched",**match})
    cohort_outcomes = _cohort_outcome_summary(events, weekly_index, dedup_windows, horizons)
    return {"version":"1.4.7","as_of_date":weekly[-1]["date"],
        "confirmation_event_count":len(events),"dedup_sensitivity":sensitivity,
        "cohort_outcome_summary":cohort_outcomes,
        "bottom_path_coverage_counts":{"covered":sum(x["bottom_path_coverage_at_confirmation"] for x in events),
            "not_covered":sum(not x["bottom_path_coverage_at_confirmation"] for x in events),
            "bull_continuation_context":sum(x["bull_continuation_context"] for x in events)},
        "case_diagnostics":cases,"events":events,
        "method":"以每个严格周线bull-confirmed首周作为事件锚点，合并月线路径审计与周线确认质量事件；只读取确认周当时可得的最近完整月及过去月线。V形/慢底候选状态、领先月数、前3/6/12月活跃度作为跨层特征；确认后13/26/52周收益与MAE仅作事后风险审计。按13/26/39周索引间隔报告去重敏感性，并在各去重样本中按确认时月线路径分组比较后续收益和MAE。",
        "limitations":["月线状态只取确认日期之前或当日已完成的最后一个自然月，不读取未完成月。",
            "周线确认事件与月线路径可能来自不同研究状态机；按日期对齐，不把不同定义强行视为同一规则。",
            "事件去重窗口改变事件数；确认事件计数不是独立周期数、准确率或成功概率。",
            "确认后收益/MFE/MAE是事后结果，不能用于确认当周过滤。",
            "按月线路径分组的前瞻收益/MAE仅作描述性事后比较；样本小、周期内事件相关，不能解释为准确率或预测概率。",
            "2021-05-28若未匹配到严格首确认事件，必须标记未找到，不能声称月线路径已解决该假确认。",
            "研究模块与策略A、正式六阶段、仓位阈值和cron隔离。"],
        "research_only":True,"future_data_used_for_features":False,"future_data_used_for_outcomes_only":True}
