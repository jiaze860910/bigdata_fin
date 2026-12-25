"""V1.5.2：大级别恢复双路径研究——成熟趋势降温与底部候选加速。"""
from __future__ import annotations
from datetime import date, timedelta
from statistics import median


def _summary(rows):
    valid=[x for x in rows if x.get("outcome",{}).get("complete")]
    returns=[x["outcome"].get("return_52w_pct") for x in valid if x["outcome"].get("return_52w_pct") is not None]
    maes=[x["outcome"].get("mae_52w_pct") for x in valid if x["outcome"].get("mae_52w_pct") is not None]
    return {"events":len(rows),"complete_52w":len(valid),
            "positive_return_events":sum(v>0 for v in returns),
            "median_return_52w_pct":round(median(returns),2) if returns else None,
            "median_mae_52w_pct":round(median(maes),2) if maes else None}


def _deduplicate(rows,weeks):
    kept=[]; cluster_start=None
    for row in sorted(rows,key=lambda x:x["confirmation_date"]):
        day=date.fromisoformat(row["confirmation_date"])
        if cluster_start is None or day-cluster_start>timedelta(weeks=weeks):
            kept.append(row); cluster_start=day
    return kept


def _classify(row,slope_median,spread_median):
    f=row.get("weekly_features",{})
    slope=f.get("ma40_4w_slope_pct"); spread=f.get("ma40_to_ma60_spread_pct")
    cur=f.get("current_4w_return_pct"); prev=f.get("previous_4w_return_pct")
    cooling=cur is not None and prev is not None and cur<prev
    accelerating=cur is not None and prev is not None and cur>prev
    trend_mature=slope is not None and slope>slope_median
    spread_mature=spread is not None and spread>spread_median
    # Path A: trend already mature; short-term momentum cools without breaking the medium trend.
    path_a=trend_mature and cooling
    # Path B: monthly bottom-path evidence is active, momentum accelerates,
    # and at least one medium-term maturity measure has not exceeded its prior median.
    path_b=bool(row.get("monthly_bottom_path_candidate") and accelerating
                and ((slope is not None and slope<=slope_median)
                     or (spread is not None and spread<=spread_median)))
    return {"path_a_mature_trend_cooling":bool(path_a),
            "path_b_bottom_candidate_acceleration":bool(path_b),
            "short_momentum_cooling":bool(cooling),
            "short_momentum_accelerating":bool(accelerating),
            "ma40_slope_above_prior_median":bool(trend_mature),
            "ma40_ma60_spread_above_prior_median":bool(spread_mature)}


def dual_recovery_path_audit(maturity_audit,cross_layer,min_matured_training_events=3):
    """周线特征在确认日冻结；月线底部路径只取确认日前最近已完成月。"""
    monthly={x["confirmation_date"]:x for x in (cross_layer or {}).get("events",[])}
    rows=[]
    for item in sorted(maturity_audit.get("events",[]),key=lambda x:x["confirmation_date"]):
        m=monthly.get(item["confirmation_date"],{})
        rows.append({**item,
            "monthly_bottom_path_candidate":bool(m.get("bottom_path_coverage_at_confirmation")),
            "monthly_bull_continuation_context":bool(m.get("bull_continuation_context")),
            "monthly_state":m.get("monthly_state"),
            "monthly_context_date":m.get("monthly_context_date"),
            "monthly_active_bottom_paths":m.get("active_bottom_paths",[])})
    oos=[]
    for i,row in enumerate(rows):
        day=date.fromisoformat(row["confirmation_date"])
        matured=[x for x in rows[:i] if x.get("outcome",{}).get("complete")
                 and date.fromisoformat(x["confirmation_date"])+timedelta(weeks=52)<=day
                 and x.get("weekly_features",{}).get("ma40_4w_slope_pct") is not None
                 and x.get("weekly_features",{}).get("ma40_to_ma60_spread_pct") is not None]
        if len(matured)<min_matured_training_events or not row.get("outcome",{}).get("complete"):
            continue
        slope_median=median(x["weekly_features"]["ma40_4w_slope_pct"] for x in matured)
        spread_median=median(x["weekly_features"]["ma40_to_ma60_spread_pct"] for x in matured)
        flags=_classify(row,slope_median,spread_median)
        oos.append({"confirmation_date":row["confirmation_date"],
            "cycle_anchor_retrospective_group_only":row.get("cycle_anchor_retrospective_group_only"),
            "feature_cutoff":row["confirmation_date"],"monthly_context_date":row.get("monthly_context_date"),
            "monthly_bottom_path_candidate":row["monthly_bottom_path_candidate"],
            "monthly_active_bottom_paths":row["monthly_active_bottom_paths"],
            "monthly_bull_continuation_context":row["monthly_bull_continuation_context"],
            "monthly_state":row["monthly_state"],
            "matured_training_events":len(matured),
            "prior_matured_ma40_slope_median":round(slope_median,3),
            "prior_matured_ma40_ma60_spread_median":round(spread_median,3),
            "weekly_features":row["weekly_features"],"path_flags":flags,"outcome":row["outcome"]})
    def cohort(rows_,key):
        return _summary([x for x in rows_ if x["path_flags"][key]])
    path_a="path_a_mature_trend_cooling"; path_b="path_b_bottom_candidate_acceleration"
    path_a_rows=[x for x in oos if x["path_flags"][path_a]]
    path_b_rows=[x for x in oos if x["path_flags"][path_b]]
    union=[x for x in oos if x["path_flags"][path_a] or x["path_flags"][path_b]]
    neither=[x for x in oos if not x["path_flags"][path_a] and not x["path_flags"][path_b]]
    dedup={}
    for weeks in (13,26,39):
        selected=_deduplicate(oos,weeks)
        dedup[str(weeks)]={"window_weeks":weeks,"retained_events":len(selected),
            "removed_as_nearby_duplicates":len(oos)-len(selected),
            "path_a":_summary([x for x in selected if x["path_flags"][path_a]]),
            "path_b":_summary([x for x in selected if x["path_flags"][path_b]]),
            "union":_summary([x for x in selected if x["path_flags"][path_a] or x["path_flags"][path_b]]),
            "neither":_summary([x for x in selected if not x["path_flags"][path_a] and not x["path_flags"][path_b]]),
            "retained_event_dates":[x["confirmation_date"] for x in selected],
            "method":"全体事件先按日期贪心去重，再按路径分类；保留每簇最早事件，不按未来收益挑选。"}
    # Whole-cycle holdout: no events from the held-out cycle enter its thresholds.
    loo=[]
    for row in rows:
        anchor=row.get("cycle_anchor_retrospective_group_only")
        if not anchor or not row.get("outcome",{}).get("complete"): continue
        day=date.fromisoformat(row["confirmation_date"])
        train=[x for x in rows if x.get("cycle_anchor_retrospective_group_only")
            and x.get("cycle_anchor_retrospective_group_only")!=anchor
            and x.get("outcome",{}).get("complete")
            and x.get("weekly_features",{}).get("ma40_4w_slope_pct") is not None
            and x.get("weekly_features",{}).get("ma40_to_ma60_spread_pct") is not None
            and date.fromisoformat(x["confirmation_date"])+timedelta(weeks=52)<=day]
        if len(train)<min_matured_training_events: continue
        sm=median(x["weekly_features"]["ma40_4w_slope_pct"] for x in train)
        wm=median(x["weekly_features"]["ma40_to_ma60_spread_pct"] for x in train)
        flags=_classify(row,sm,wm)
        loo.append({"confirmation_date":row["confirmation_date"],"held_out_cycle":anchor,
            "training_events_other_cycles":len(train),
            "training_cycle_anchors":sorted({x["cycle_anchor_retrospective_group_only"] for x in train}),
            "monthly_bottom_path_candidate":row["monthly_bottom_path_candidate"],
            "path_flags":flags,"outcome":row["outcome"]})
    held={}
    for anchor in sorted({x["held_out_cycle"] for x in loo}):
        group=[x for x in loo if x["held_out_cycle"]==anchor]
        held[anchor]={"events_scored":len(group),
            "path_a":_summary([x for x in group if x["path_flags"][path_a]]),
            "path_b":_summary([x for x in group if x["path_flags"][path_b]]),
            "union":_summary([x for x in group if x["path_flags"][path_a] or x["path_flags"][path_b]]),
            "neither":_summary([x for x in group if not x["path_flags"][path_a] and not x["path_flags"][path_b]])}
    return {"version":"1.5.2",
        "path_definitions":{
            path_a:"MA40四周斜率高于确认日前已成熟历史中位数，且当前四周收益低于前一段四周收益。",
            path_b:"确认日前最近已完成月存在V形/慢底月线候选路径；当前四周收益高于前一段四周收益；且MA40斜率或MA40/MA60间距至少一项不高于当时已成熟历史中位数。",
            "mutual_exclusion":"A要求短期动量降温，B要求短期动量加速，两路径不会在同一事件同时触发。"},
        "chronological_oos":{"minimum_matured_training_events":min_matured_training_events,
            "scored_events":len(oos),"path_a":_summary(path_a_rows),"path_b":_summary(path_b_rows),
            "union":_summary(union),"neither":_summary(neither),"events":oos},
        "dedup_sensitivity":dedup,
        "chronological_leave_one_cycle_out":{"method":"整组排除测试周期；训练只用其他周期且测试日前已成熟52周的事件。事后周期标签仅用于分组。",
            "minimum_matured_training_events":min_matured_training_events,"scored_events":len(loo),
            "events":loo,"held_out_cycle_summary":held},
        "case_audit":{d:next((x for x in oos if x["confirmation_date"]==d),None)
            for d in ("2019-09-30","2020-11-13","2021-01-08","2021-05-28","2021-11-12",
                      "2024-12-20","2025-02-21","2025-09-12")},
        "research_only":True,"uses_future_data_for_features":False,
        "uses_future_data_for_thresholds":False,"uses_future_outcomes_for_scoring_only":True,
        "limitations":["仅15个严格确认事件，时间顺序评分事件更少；同周期事件相关，不能称准确率、成功率或概率。",
            "月线底部路径状态只使用确认日前最近一个已完成自然月；未完成月不参与确认。",
            "双路径为预先定义的研究假设；不搜索最优阈值、不拟合分类器，不构成实时交易信号。",
            "整周期留出周期数很少，训练周期有限；未评分不代表路径无效。",
            "研究版不接入策略A、正式六阶段、仓位阈值或cron。"]}
