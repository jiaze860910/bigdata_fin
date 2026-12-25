"""V1.5.0：周线中期趋势成熟度与短期动量背离研究。"""
from __future__ import annotations
from datetime import date, timedelta
from statistics import median, mean
from math import sqrt

WEEKLY_FEATURES = (
    "ma40_to_ma60_spread_pct", "ma40_4w_slope_pct", "ma60_4w_slope_pct",
    "weeks_since_26w_low", "current_4w_return_pct", "previous_4w_return_pct",
    "momentum_change_4w_pct", "drawdown_from_52w_high_pct",
    "close_to_ma60_pct", "volatility_ratio",
)

def _rank(values):
    pairs = sorted((float(v), i) for i, v in enumerate(values) if v is not None)
    out = [None] * len(values)
    i = 0
    while i < len(pairs):
        j = i + 1
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        r = (i + 1 + j) / 2
        for _, idx in pairs[i:j]:
            out[idx] = r
        i = j
    return out

def _corr(a, b):
    pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    if len(pairs) < 3:
        return None
    ax = [x for x, _ in pairs]; by = [y for _, y in pairs]
    mx = mean(ax); my = mean(by)
    den = sqrt(sum((x-mx)**2 for x in ax) * sum((y-my)**2 for y in by))
    return round(sum((x-mx)*(y-my) for x, y in pairs) / den, 3) if den else None

def _outcome(e):
    o = (e.get("forward_outcomes") or {}).get("52", {})
    mae = o.get("mae_pct")
    # MAE is a maximum adverse excursion and therefore cannot be positive.
    mae = min(0.0, float(mae)) if mae is not None else None
    return {"complete": bool(o.get("complete")), "return_52w_pct": o.get("return_pct"),
            "mae_52w_pct": round(mae, 3) if mae is not None else None,
            "mfe_52w_pct": o.get("mfe_pct")}

def _summary(rows):
    valid = [x for x in rows if x.get("outcome", {}).get("complete")]
    rets = [x["outcome"]["return_52w_pct"] for x in valid if x["outcome"].get("return_52w_pct") is not None]
    maes = [x["outcome"]["mae_52w_pct"] for x in valid if x["outcome"].get("mae_52w_pct") is not None]
    return {"events": len(rows), "complete_52w": len(valid),
            "positive_return_events": sum(x > 0 for x in rets),
            "mae_not_below_minus_20_events": sum(x >= -20 for x in maes),
            "median_return_52w_pct": round(median(rets), 2) if rets else None,
            "median_mae_52w_pct": round(median(maes), 2) if maes else None}

def trend_momentum_maturity_audit(confirmation_quality, cross_layer, historical_cycle_labels=None,
                                  min_matured_training_events=4):
    """确认时特征冻结；未来52周只作结果审计，时间顺序比较线只取已成熟历史事件。"""
    monthly = {x["confirmation_date"]: x for x in (cross_layer or {}).get("events", [])}
    labels = (historical_cycle_labels or {}).get("cycles", [])
    anchors = sorted(x["start_trough_date"] for x in labels
                     if x.get("cycle_type") == "major_bull_candidate")
    rows = []
    for event in sorted((confirmation_quality or {}).get("events", []),
                        key=lambda x: x["confirmation_date"]):
        day = event["confirmation_date"]
        f = dict(event.get("as_of_features") or {})
        cur, prev = f.get("current_4w_return_pct"), f.get("previous_4w_return_pct")
        f["momentum_change_4w_pct"] = round(cur-prev, 3) if cur is not None and prev is not None else None
        ml = monthly.get(day, {})
        anchor = next((a for i, a in enumerate(anchors)
                       if day >= a and (i+1 == len(anchors) or day < anchors[i+1])), None)
        rows.append({"confirmation_date": day, "feature_cutoff": day,
            "monthly_context_date": ml.get("monthly_context_date"),
            "cycle_anchor_retrospective_group_only": anchor,
            "weekly_features": {k: f.get(k) for k in WEEKLY_FEATURES},
            "outcome": _outcome(event),
            "uses_future_data_for_features": False})
    complete = [x for x in rows if x["outcome"]["complete"]]
    # Full-sample ranks are descriptive diagnostics only; never used to generate a live rule.
    rank_fields = ("ma40_to_ma60_spread_pct", "ma40_4w_slope_pct",
                   "current_4w_return_pct", "previous_4w_return_pct",
                   "momentum_change_4w_pct", "weeks_since_26w_low")
    rank_values = {}
    for field in rank_fields:
        vals = [x["weekly_features"].get(field) for x in rows]
        ranks = _rank(vals)
        rank_values[field] = ranks
        for x, r in zip(rows, ranks):
            x.setdefault("descriptive_rank_percentiles", {})[field] = (
                round((r-1)/(len([v for v in vals if v is not None])-1)*100, 1)
                if r is not None and len([v for v in vals if v is not None]) > 1 else None)
    # Rank correlation is exploratory and explicitly not a calibrated forecast.
    associations = {}
    for field in rank_fields:
        values = [x["weekly_features"].get(field) for x in rows]
        outcome_ret = [x["outcome"].get("return_52w_pct") if x["outcome"]["complete"] else None for x in rows]
        outcome_mae = [x["outcome"].get("mae_52w_pct") if x["outcome"]["complete"] else None for x in rows]
        associations[field] = {"spearman_vs_52w_return": _corr(_rank(values), _rank(outcome_ret)),
                               "spearman_vs_52w_mae": _corr(_rank(values), _rank(outcome_mae)),
                               "paired_complete_events": sum(v is not None and o is not None for v,o in zip(values,outcome_ret))}
    # Expanding chronological comparison: prior events enter only after their 52w result matured.
    oos = []
    for i, row in enumerate(rows):
        day = date.fromisoformat(row["confirmation_date"])
        matured = [x for x in rows[:i] if x["outcome"]["complete"] and
                   date.fromisoformat(x["confirmation_date"]) + timedelta(weeks=52) <= day]
        if len(matured) < min_matured_training_events or not row["outcome"]["complete"]:
            continue
        refs = {}
        flags = {}
        for field in ("ma40_to_ma60_spread_pct", "ma40_4w_slope_pct",
                      "current_4w_return_pct", "momentum_change_4w_pct",
                      "weeks_since_26w_low"):
            prior = [x["weekly_features"].get(field) for x in matured
                     if x["weekly_features"].get(field) is not None]
            value = row["weekly_features"].get(field)
            ref = median(prior) if prior else None
            refs[field] = round(ref, 3) if ref is not None else None
            flags[field] = (value > ref if value is not None and ref is not None else None)
        oos.append({"confirmation_date": row["confirmation_date"],
                    "matured_training_events": len(matured),
                    "prior_matured_feature_medians": refs,
                    "above_prior_median": flags, "weekly_features": row["weekly_features"],
                    "outcome": row["outcome"],
                    "cycle_anchor_retrospective_group_only": row["cycle_anchor_retrospective_group_only"]})
    cohorts = {}
    for field in ("ma40_to_ma60_spread_pct", "ma40_4w_slope_pct",
                  "current_4w_return_pct", "momentum_change_4w_pct",
                  "weeks_since_26w_low"):
        for side in (True, False):
            cohort = [x for x in oos if x["above_prior_median"].get(field) is side]
            cohorts[field + ("_above_prior_median" if side else "_not_above_prior_median")] = _summary(cohort)
    cycle_groups = {}
    for row in rows:
        anchor = row["cycle_anchor_retrospective_group_only"] or "unassigned"
        cycle_groups.setdefault(anchor, []).append(row)
    cycle_summary = []
    for anchor, members in sorted(cycle_groups.items()):
        cycle_summary.append({"cycle_anchor": anchor, "event_count": len(members),
            "ma40_ma60_spread_median": round(median([x["weekly_features"]["ma40_to_ma60_spread_pct"] for x in members if x["weekly_features"].get("ma40_to_ma60_spread_pct") is not None]), 3) if any(x["weekly_features"].get("ma40_to_ma60_spread_pct") is not None for x in members) else None,
            "ma40_slope_median": round(median([x["weekly_features"]["ma40_4w_slope_pct"] for x in members if x["weekly_features"].get("ma40_4w_slope_pct") is not None]), 3) if any(x["weekly_features"].get("ma40_4w_slope_pct") is not None for x in members) else None,
            "momentum_change_median": round(median([x["weekly_features"]["momentum_change_4w_pct"] for x in members if x["weekly_features"].get("momentum_change_4w_pct") is not None]), 3) if any(x["weekly_features"].get("momentum_change_4w_pct") is not None for x in members) else None,
            "outcome": _summary(members)})
    cases = {d: next((x for x in rows if x["confirmation_date"] == d), None)
             for d in ("2020-11-13", "2021-01-08", "2021-05-28", "2021-11-12")}
    return {"version": "1.5.0", "event_count": len(rows),
        "completed_52w_event_count": len(complete), "pending_52w_event_count": len(rows)-len(complete),
        "features_used": list(WEEKLY_FEATURES),
        "feature_associations_descriptive_only": associations,
        "chronological_oos": {"method": "逐事件仅使用确认日之前且52周结果已成熟的历史事件，至少达到设定数量后，以各特征历史中位数作描述性比较线；不拟合阈值。",
                              "minimum_matured_training_events": min_matured_training_events,
                              "scored_event_count": len(oos), "events": oos,
                              "feature_cohorts": cohorts},
        "cycle_group_descriptive_audit": {"method": "使用事后主要牛市候选谷底仅作整周期分组，不参与特征；周期组样本很少，仅描述。",
                                          "cycles": cycle_summary},
        "key_cases": {d: cases[d] if cases[d] else {"match_status": "not_found", "confirmation_date": d} for d in cases},
        "events": rows,
        "future_data_used_for_features": False, "future_data_used_for_thresholds": False,
        "future_data_used_for_outcome_scoring_only": True, "research_only": True,
        "limitations": ["全样本秩相关与百分位仅为描述性统计，不是预测概率、准确率或因果关系。",
                        "时间顺序比较线仅使用当时已成熟的历史52周结果；事件之间可能同属一个大周期，存在相关性。",
                        "整周期标签只用于事后分组，不作为实时特征；周期组数量少，不构成可靠跨周期样本外证明。",
                        "2020-11、2021-01、2021-05及2021-11均属于同一大周期，案例对照不能冒充独立样本。",
                        "本模块不拟合分类器、不搜索最优阈值、不输出实时买卖规则，不接入策略A、正式六阶段、仓位阈值或cron。"]}
