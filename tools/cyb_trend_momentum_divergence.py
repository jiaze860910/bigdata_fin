"""V1.5.1：中期趋势改善与短期动量降温的去重/时间顺序/整周期留出研究。"""
from __future__ import annotations
from datetime import date, timedelta
from statistics import median


def _summary(rows):
    valid = [x for x in rows if x.get("outcome", {}).get("complete")]
    returns = [x["outcome"].get("return_52w_pct") for x in valid
               if x["outcome"].get("return_52w_pct") is not None]
    maes = [x["outcome"].get("mae_52w_pct") for x in valid
            if x["outcome"].get("mae_52w_pct") is not None]
    return {
        "events": len(rows), "complete_52w": len(valid),
        "positive_return_events": sum(v > 0 for v in returns),
        "median_return_52w_pct": round(median(returns), 2) if returns else None,
        "median_mae_52w_pct": round(median(maes), 2) if maes else None,
    }


def _deduplicate(rows, weeks):
    """按日期先后贪心聚类；每个窗口只保留簇内最早事件，不查看未来结果。"""
    kept, cluster_start = [], None
    for row in sorted(rows, key=lambda x: x["confirmation_date"]):
        day = date.fromisoformat(row["confirmation_date"])
        if cluster_start is None or day - cluster_start > timedelta(weeks=weeks):
            kept.append(row)
            cluster_start = day
    return kept


def trend_momentum_divergence_audit(maturity_audit, min_matured_training_events=3):
    """MA40斜率高于当时已成熟历史中位数，且当前四周收益低于前四周收益。"""
    rows = sorted(maturity_audit.get("events", []),
                  key=lambda x: x["confirmation_date"])
    oos = []
    for i, row in enumerate(rows):
        day = date.fromisoformat(row["confirmation_date"])
        matured = [x for x in rows[:i]
                   if x.get("outcome", {}).get("complete")
                   and x.get("weekly_features", {}).get("ma40_4w_slope_pct") is not None
                   and date.fromisoformat(x["confirmation_date"]) + timedelta(weeks=52) <= day]
        if len(matured) < min_matured_training_events or not row.get("outcome", {}).get("complete"):
            continue
        prior_median = median(x["weekly_features"]["ma40_4w_slope_pct"] for x in matured)
        f = row.get("weekly_features", {})
        slope = f.get("ma40_4w_slope_pct")
        cur, prev = f.get("current_4w_return_pct"), f.get("previous_4w_return_pct")
        cooling = cur is not None and prev is not None and cur < prev
        improving = slope is not None and slope > prior_median
        oos.append({
            "confirmation_date": row["confirmation_date"],
            "cycle_anchor_retrospective_group_only": row.get("cycle_anchor_retrospective_group_only"),
            "matured_training_events": len(matured),
            "prior_matured_ma40_slope_median": round(prior_median, 3),
            "ma40_slope_above_prior_median": improving,
            "short_momentum_cooling": cooling,
            "rule_trigger": bool(improving and cooling),
            "weekly_features": f,
            "outcome": row["outcome"],
        })

    rule_rows = [x for x in oos if x["rule_trigger"]]
    no_rule_rows = [x for x in oos if not x["rule_trigger"]]
    dedup = {}
    for weeks in (13, 26, 39):
        # Deduplicate the entire event stream first, before assigning rule/control cohorts.
        selected_all = _deduplicate(oos, weeks)
        selected_rule = [x for x in selected_all if x["rule_trigger"]]
        selected_control = [x for x in selected_all if not x["rule_trigger"]]
        dedup[str(weeks)] = {
            "window_weeks": weeks, "retained_events": len(selected_all),
            "removed_as_nearby_duplicates": len(oos) - len(selected_all),
            "retained_rule_events": len(selected_rule),
            "rule_cohort": _summary(selected_rule),
            "non_rule_cohort": _summary(selected_control),
            "retained_event_dates": [x["confirmation_date"] for x in selected_all],
            "method": "先对全体事件按确认日期贪心去重，再划分规则/对照组；保留每簇最早事件，不按未来收益挑选。",
        }

    # Strict chronological leave-one-cycle-out: exclude the held-out cycle entirely,
    # and only admit other-cycle events whose 52w outcomes matured before the test date.
    cycle_oos = []
    for row in rows:
        anchor = row.get("cycle_anchor_retrospective_group_only")
        if not anchor or not row.get("outcome", {}).get("complete"):
            continue
        day = date.fromisoformat(row["confirmation_date"])
        train = [x for x in rows
                 if x.get("cycle_anchor_retrospective_group_only")
                 and x.get("cycle_anchor_retrospective_group_only") != anchor
                 and x.get("outcome", {}).get("complete")
                 and x.get("weekly_features", {}).get("ma40_4w_slope_pct") is not None
                 and date.fromisoformat(x["confirmation_date"]) + timedelta(weeks=52) <= day]
        if len(train) < min_matured_training_events:
            continue
        cutoff = median(x["weekly_features"]["ma40_4w_slope_pct"] for x in train)
        f = row.get("weekly_features", {})
        slope = f.get("ma40_4w_slope_pct")
        cur, prev = f.get("current_4w_return_pct"), f.get("previous_4w_return_pct")
        cooling = cur is not None and prev is not None and cur < prev
        improving = slope is not None and slope > cutoff
        cycle_oos.append({
            "confirmation_date": row["confirmation_date"],
            "held_out_cycle": anchor, "training_events_other_cycles": len(train),
            "training_cycle_anchors": sorted({x["cycle_anchor_retrospective_group_only"] for x in train}),
            "prior_other_cycle_ma40_slope_median": round(cutoff, 3),
            "ma40_slope_above_other_cycle_median": improving,
            "short_momentum_cooling": cooling,
            "rule_trigger": bool(improving and cooling),
            "outcome": row["outcome"],
        })
    heldout_groups = {}
    for anchor in sorted({x["held_out_cycle"] for x in cycle_oos}):
        members = [x for x in cycle_oos if x["held_out_cycle"] == anchor]
        heldout_groups[anchor] = {
            "events_scored": len(members),
            "rule_cohort": _summary([x for x in members if x["rule_trigger"]]),
            "non_rule_cohort": _summary([x for x in members if not x["rule_trigger"]]),
        }

    return {
        "version": "1.5.1",
        "rule_definition": "MA40四周斜率高于确认日前已成熟历史事件的中位数，且当前四周收益低于前一段四周收益；不要求收益方向为正，不搜索最优阈值。",
        "chronological_oos": {
            "minimum_matured_training_events": min_matured_training_events,
            "scored_events": len(oos), "rule_trigger_events": len(rule_rows),
            "rule_cohort": _summary(rule_rows), "non_rule_cohort": _summary(no_rule_rows),
            "events": oos,
        },
        "dedup_sensitivity": dedup,
        "chronological_leave_one_cycle_out": {
            "method": "每个测试事件整组排除其所属事后周期；训练仅使用其他周期且在测试日期前已成熟52周的事件。周期标签仅用于分组。",
            "minimum_matured_training_events": min_matured_training_events,
            "scored_events": len(cycle_oos), "rule_trigger_events": sum(x["rule_trigger"] for x in cycle_oos),
            "events": cycle_oos, "held_out_cycle_summary": heldout_groups,
        },
        "research_only": True,
        "uses_future_data_for_features": False,
        "uses_future_data_for_thresholds": False,
        "uses_future_outcomes_for_scoring_only": True,
        "limitations": [
            "样本事件少且同周期事件相关；去重窗口结果只用于敏感性检查，不是准确率或概率。",
            "整周期留出同时要求其他周期事件在测试日之前已成熟52周，因此可能无足够训练样本；未评分不代表失败或成功。",
            "规则是一次预先定义的研究假设，不按结果调参；不构成实时买卖信号。",
            "不接入策略A、正式六阶段、仓位阈值或cron。",
        ],
    }
