"""V1.4.7：周线确认跨层特征的时间顺序样本外审计。"""
from __future__ import annotations
from datetime import date, timedelta
from statistics import median

FEATURES = ("fan_width_pct", "ema20_slope_3m_pct", "price_vs_ema50_pct")

def _summary(rows):
    valid = [x for x in rows if x.get("outcome_complete")]
    if not valid:
        return {"events":len(rows),"complete_52w":0,"positive_52w_return":0,
                "controlled_mae_20pct":0,"median_return_pct":None,"median_mae_pct":None}
    returns=[x["return_52w_pct"] for x in valid]
    maes=[x["mae_52w_pct"] for x in valid]
    return {"events":len(rows),"complete_52w":len(valid),
        "positive_52w_return":sum(v>0 for v in returns),
        "controlled_mae_20pct":sum(v>=-20 for v in maes),
        "median_return_pct":round(median(returns),2),
        "median_mae_pct":round(median(maes),2),
        "joint_positive_and_controlled":sum(r>0 and m>=-20 for r,m in zip(returns,maes))}

def _cohort(rows, predicate):
    return _summary([x for x in rows if predicate(x)])

def chronological_cross_layer_validation(cross_layer_audit, confirmation_quality_audit=None,
                                          min_matured_training_events=4):
    events = sorted((cross_layer_audit or {}).get("events",[]),key=lambda x:x["confirmation_date"])
    labels = {x.get("confirmation_date"):x for x in (confirmation_quality_audit or {}).get("events",[])}
    rows=[]
    for event in events:
        day=event["confirmation_date"]
        outcome=(event.get("forward_outcomes") or {}).get("52",{})
        label=labels.get(day,{})
        f=label.get("as_of_features") or {}
        fan=event.get("fan_width_pct")
        slope=event.get("ema20_slope_3m_pct")
        vs50=event.get("price_vs_ema50_pct")
        flags={
            "fan_wide":fan is not None and fan>=12.0,
            "ema20_fast_rise":slope is not None and slope>=5.0,
            "price_far_above_ema50":vs50 is not None and vs50>=20.0,
        }
        score=sum(flags.values())
        rows.append({
            "confirmation_date":day,
            "monthly_context_date":event.get("monthly_context_date"),
            "bottom_path_candidate":bool(event.get("bottom_path_coverage_at_confirmation")),
            "active_bottom_paths":event.get("active_bottom_paths",[]),
            "fan_width_pct":fan,"ema20_slope_3m_pct":slope,"price_vs_ema50_pct":vs50,
            "overextension_flags":flags,"overextension_score":score,
            "weekly_close_to_ma60_pct":f.get("close_to_ma60_pct"),
            "weekly_ma40_ma60_spread_pct":f.get("ma40_to_ma60_spread_pct"),
            "weekly_current_4w_return_pct":f.get("current_4w_return_pct"),
            "weekly_volatility_ratio":f.get("volatility_ratio"),
            "outcome_complete":bool(outcome.get("complete")),
            "return_52w_pct":outcome.get("return_pct"),
            "mae_52w_pct":outcome.get("mae_pct"),
            "mfe_52w_pct":outcome.get("mfe_pct"),
            "retrospective_label":label.get("52w_outcome_label_retrospective_only"),
            "outcome_maturity_date":(date.fromisoformat(day)+timedelta(weeks=52)).isoformat(),
        })
    # Fixed, transparent feature definitions; thresholds are sensitivity probes,
    # not optimized on the outcome labels and not production signal thresholds.
    complete=[x for x in rows if x["outcome_complete"]]
    candidate=_cohort(complete,lambda x:x["bottom_path_candidate"])
    no_candidate=_cohort(complete,lambda x:not x["bottom_path_candidate"])
    score_cohorts={str(k):_cohort(complete,lambda x,k=k:x["overextension_score"]>=k)
                    for k in (0,1,2,3)}
    # Expanding chronology: only prior events whose 52w outcomes had matured by
    # the current confirmation date can define the contemporaneous median score.
    oos=[]
    for i,row in enumerate(rows):
        current_day=date.fromisoformat(row["confirmation_date"])
        matured=[x for x in rows[:i] if x["outcome_complete"] and
                 date.fromisoformat(x["outcome_maturity_date"])<=current_day]
        if len(matured)<min_matured_training_events or not row["outcome_complete"]:
            continue
        prior_median=median(x["overextension_score"] for x in matured)
        row_copy=dict(row)
        row_copy["prior_matured_training_events"]=len(matured)
        row_copy["prior_matured_median_overextension_score"]=round(prior_median,2)
        row_copy["oos_overextension_high"]=row["overextension_score"]>prior_median
        oos.append(row_copy)
    oos_high=_cohort(oos,lambda x:x["oos_overextension_high"])
    oos_low=_cohort(oos,lambda x:not x["oos_overextension_high"])
    # Temporal order is preserved; do not shuffle or use future outcomes to form
    # thresholds. This is an event-level observational validation, not a classifier.
    return {
        "version":"1.4.7","event_count":len(rows),
        "complete_52w_event_count":len(complete),
        "pending_52w_event_count":len(rows)-len(complete),
        "outcome_definition":{"positive_return":"52周收盘收益>0",
            "controlled_drawdown":"52周MAE不低于-20%",
            "joint_condition":"同时满足正收益与MAE不低于-20%；仅为事后描述标签"},
        "fixed_feature_probes":{"fan_wide":"月线EMA扇宽≥12%",
            "ema20_fast_rise":"月线EMA20三月斜率≥5%",
            "price_far_above_ema50":"月线收盘相对EMA50≥20%",
            "overextension_score":"以上三项命中数，0至3；门槛仅为研究探针，不是正式信号"},
        "candidate_vs_no_candidate":{"candidate":candidate,"no_candidate":no_candidate},
        "overextension_threshold_cohorts":score_cohorts,
        "chronological_oos":{"method":"每个事件只使用其确认日之前、且52周结果已经成熟的历史事件；至少4个成熟训练事件后，以历史过度延伸分数中位数作为当期比较线。当前事件特征在确认日冻结，未来52周结果只用于事后计分。",
            "minimum_matured_training_events":min_matured_training_events,
            "scored_event_count":len(oos),"high_overextension":oos_high,
            "not_high_overextension":oos_low,"events":oos},
        "events":rows,
        "conclusions":["候选路径覆盖与未来52周结果分开报告；候选状态不是成功保证。",
            "过度延伸分数是三个预先写明的特征计数，不通过本轮未来收益调参。",
            "时间顺序样本外部分仅使用当时已经成熟的历史52周结果；未成熟事件不能进入训练。",
            "事件数量有限且事件之间可能属于同一大周期，不能将事件数或组内比例解释为准确率、概率或独立样本统计推断。",
            "本模块为观察性研究，不产生实时买卖信号，不接入策略A、正式六阶段、仓位阈值或cron。"],
        "research_only":True,"future_data_used_for_features":False,
        "future_data_used_for_thresholds":False,"future_data_used_for_outcome_scoring_only":True
    }
