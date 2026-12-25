"""V1.6.1 causal monthly top-risk alert replay (research-only)."""
from __future__ import annotations


def _slope(row, period):
    return (row.get("ema_slopes_3m_pct") or {}).get(str(period))


def _score(row):
    slopes = row.get("ema_slopes_3m_pct") or {}
    fast = sum(slopes.get(p) is not None and slopes[p] <= 0 for p in ("3", "5", "8")) >= 2
    breadth = (row.get("ema_negative_slope_count") or 0) >= 3
    contraction = (row.get("fan_contraction_streak_months") or 0) >= 2
    ema, close = row.get("ema") or {}, row.get("close")
    mid = (close is not None and ema.get("10") is not None and close < ema["10"]
           and _slope(row, "10") is not None and _slope(row, "10") <= 0)
    parts = {"fast_momentum_deterioration": fast, "negative_slope_breadth": breadth,
             "fan_contraction_streak": contraction,
             "price_below_ema10_with_nonpositive_slope": mid}
    return sum(parts.values()), parts


def _structural(row):
    ema, close = row.get("ema") or {}, row.get("close")
    below20 = (close is not None and ema.get("20") is not None and close < ema["20"]
               and _slope(row, "20") is not None and _slope(row, "20") <= 0)
    below50 = (row.get("price_vs_ema50_pct") is not None
               and row["price_vs_ema50_pct"] <= 0
               and row.get("ema50_slope_3m_pct") is not None
               and row["ema50_slope_3m_pct"] <= 0)
    return below20 or below50


def causal_top_risk_replay(monthly_states, label_audit, alert_score=2, high_risk_score=3,
                           revoke_below_score=2, revoke_consecutive_months=2):
    """Month-by-month causal replay; labels are used only for retrospective scoring."""
    if alert_score < 1 or high_risk_score < alert_score or revoke_consecutive_months < 1:
        raise ValueError("invalid alert state-machine parameters")
    episodes, active, low_streak = [], None, 0
    for row in monthly_states:
        score, parts = _score(row)
        if active is None and score >= alert_score:
            active = {"start_date": row["date"], "start_close": row.get("close"),
                      "peak_score": score, "peak_score_date": row["date"],
                      "first_high_risk_date": row["date"] if score >= high_risk_score else None,
                      "first_structural_confirmation_date": row["date"] if _structural(row) else None,
                      "months": 0, "monthly_trace": []}
            low_streak = 0
        if active is not None:
            active["months"] += 1
            if score > active["peak_score"]:
                active["peak_score"], active["peak_score_date"] = score, row["date"]
            if score >= high_risk_score and active["first_high_risk_date"] is None:
                active["first_high_risk_date"] = row["date"]
            if _structural(row) and active["first_structural_confirmation_date"] is None:
                active["first_structural_confirmation_date"] = row["date"]
            active["monthly_trace"].append({"date": row["date"], "score": score,
                "components": parts, "structural_confirmation": _structural(row)})
            low_streak = low_streak + 1 if score < revoke_below_score else 0
            if low_streak >= revoke_consecutive_months:
                active["revoked_date"] = active["end_date"] = row["date"]
                active["revocation_reason"] = f"连续{revoke_consecutive_months}个月预警分低于{revoke_below_score}"
                episodes.append(active)
                active, low_streak = None, 0
    if active is not None:
        active["revoked_date"] = None
        active["end_date"] = monthly_states[-1]["date"] if monthly_states else None
        active["revocation_reason"] = "截至数据末端仍未撤销"
        episodes.append(active)

    targets = {}
    for c in (label_audit or {}).get("cycles", []):
        peak = c.get("peak_date")
        if not peak:
            continue
        if c.get("cycle_type") == "major_bull_candidate":
            group = "major_bull_peak_candidate"
        elif (c.get("start_trough_date"), peak) in {
            ("2019-01-04", "2019-04-04"), ("2019-06-06", "2021-02-10")}:
            group = "internal_peak_control"
        else:
            continue
        if peak not in targets or group == "major_bull_peak_candidate":
            targets[peak] = {"peak_date": peak, "group": group,
                "start_trough_date": c.get("start_trough_date"), "retrospective_label_only": True}

    event_scores = []
    for target in sorted(targets.values(), key=lambda x: x["peak_date"]):
        peak = target["peak_date"]
        eligible = [r for r in monthly_states if r["date"] < peak]
        last = eligible[-1] if eligible else None
        ep_at_peak = None
        if last:
            for ep in episodes:
                if ep["start_date"] <= last["date"] and (ep.get("revoked_date") is None
                        or ep["revoked_date"] > last["date"]):
                    ep_at_peak = ep
        def month_diff(start, end):
            sy, sm = map(int, start[:7].split("-"))
            ey, em = map(int, end[:7].split("-"))
            return (ey - sy) * 12 + em - sm
        age = month_diff(ep_at_peak["start_date"], peak) if ep_at_peak else None
        recent_floor = month_diff(peak[:7] + "-01", "0001-01-01") if False else None
        def within_months(signal_date, months):
            return bool(signal_date and last and signal_date <= last["date"]
                        and month_diff(signal_date, peak) <= months)
        target.update({
            "last_available_month_before_peak": last["date"] if last else None,
            "pre_peak_alert_active": ep_at_peak is not None,
            "alert_start_date": ep_at_peak["start_date"] if ep_at_peak else None,
            "alert_age_months": age,
            "fresh_alert_within_3m": bool(ep_at_peak and age <= 3),
            "fresh_alert_within_6m": bool(ep_at_peak and age <= 6),
            "fresh_alert_within_12m": bool(ep_at_peak and age <= 12),
            "lead_months": age,
            "pre_peak_score": _score(last)[0] if last else None,
            "high_risk_before_peak": within_months(
                ep_at_peak["first_high_risk_date"] if ep_at_peak else None, 12),
            "structural_confirmation_before_peak": within_months(
                ep_at_peak["first_structural_confirmation_date"] if ep_at_peak else None, 12),
        })
        event_scores.append(target)
    groups = {}
    for group in ("major_bull_peak_candidate", "internal_peak_control"):
        subset = [x for x in event_scores if x["group"] == group]
        groups[group] = {"events": len(subset),
            "pre_peak_alerts": sum(x["pre_peak_alert_active"] for x in subset),
            "fresh_alerts_within_3m": sum(x["fresh_alert_within_3m"] for x in subset),
            "fresh_alerts_within_6m": sum(x["fresh_alert_within_6m"] for x in subset),
            "fresh_alerts_within_12m": sum(x["fresh_alert_within_12m"] for x in subset),
            "high_risk_before_peak": sum(x["high_risk_before_peak"] for x in subset),
            "structural_confirmations_before_peak": sum(x["structural_confirmation_before_peak"] for x in subset),
            "events_detail": subset}
    return {
        "version": "1.6.1", "research_only": True,
        "method": "逐月因果回放；四项特征分数>=2启动观察，>=3标记高风险；连续2个月分数<2撤销；结构确认独立记录。",
        "parameters": {"alert_score": alert_score, "high_risk_score": high_risk_score,
            "revoke_below_score": revoke_below_score,
            "revoke_consecutive_months": revoke_consecutive_months},
        "feature_definitions": {
            "fast_momentum_deterioration": "EMA3/5/8中至少2条三月斜率<=0",
            "negative_slope_breadth": "7条快速EMA中负斜率数量>=3",
            "fan_contraction_streak": "月线扇宽连续收缩至少2个月",
            "price_below_ema10_with_nonpositive_slope": "月收盘低于EMA10且EMA10三月斜率<=0",
            "structural_confirmation": "收盘低于EMA20且EMA20斜率<=0，或收盘低于EMA50且EMA50斜率<=0"},
        "monthly_observations": len(monthly_states), "episode_count": len(episodes),
        "episodes": episodes, "event_score": event_scores, "group_comparison": groups,
        "limitations": ["特征及分数阈值是透明研究假设，不是已验证的最优参数。",
            "样本峰值极少，命中数量不是准确率或概率。",
            "月末数据只能在月末后使用，不能识别月内峰值当日。",
            "本模块不接入正式周期状态、策略A、仓位或定时任务。"]}
