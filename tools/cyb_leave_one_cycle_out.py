"""V1.4.8：按完整大周期分组的留一周期样本外审计。"""
from __future__ import annotations
from datetime import date
from statistics import median

FEATURES = ("overextension_score", "fan_width_pct", "ema20_slope_3m_pct",
            "price_vs_ema50_pct", "bottom_candidate_share",
            "weekly_close_to_ma60_pct", "weekly_ma40_ma60_spread_pct",
            "weekly_current_4w_return_pct", "weekly_volatility_ratio")

def _med(values):
    clean=[float(x) for x in values if x is not None]
    return round(median(clean),2) if clean else None

def _outcome(rows):
    valid=[x for x in rows if x.get("outcome_complete")]
    if not valid:
        return {"complete_events":0,"median_return_52w_pct":None,
                "median_mae_52w_pct":None,"positive_return_events":0,
                "controlled_mae_events":0}
    returns=[x["return_52w_pct"] for x in valid if x.get("return_52w_pct") is not None]
    maes=[x["mae_52w_pct"] for x in valid if x.get("mae_52w_pct") is not None]
    return {"complete_events":len(valid),
        "median_return_52w_pct":_med(returns),"median_mae_52w_pct":_med(maes),
        "positive_return_events":sum(x>0 for x in returns),
        "controlled_mae_events":sum(x>=-20 for x in maes)}

def leave_one_cycle_out_validation(cross_layer_oos, historical_cycle_labels):
    """用事后大周期边界将事件分组；每轮整组留出，训练集不含该周期任何事件。"""
    events=sorted((cross_layer_oos or {}).get("events",[]),key=lambda x:x["confirmation_date"])
    labels=(historical_cycle_labels or {}).get("cycles",[])
    anchors=sorted({x["start_trough_date"] for x in labels
                    if x.get("cycle_type")=="major_bull_candidate"})
    if not anchors:
        return {"version":"1.4.8","cycle_count":0,"cycles":[],"loo_folds":[],
                "limitations":["缺少可用的大周期锚点，无法进行留一周期验证。"],
                "research_only":True}
    # 每个主要牛市候选谷底作为新完整周期锚点；下一个锚点之前的全部确认事件
    # 归入同一周期，包含该区间内牛市、熊市及熊市反弹，避免按事件拆分泄漏。
    groups=[]
    for i,start in enumerate(anchors):
        end=anchors[i+1] if i+1<len(anchors) else None
        members=[dict(x) for x in events if x["confirmation_date"]>=start and
                 (end is None or x["confirmation_date"]<end)]
        if not members: continue
        for row in members: row["cycle_anchor"]=start
        groups.append({"cycle_anchor":start,"next_cycle_anchor":end,
                       "events":members})
    # 特征只用确认当时可得值；周期级聚合采用中位数/候选占比。
    for group in groups:
        rows=group["events"]
        scores=[x.get("overextension_score") for x in rows]
        group["event_count"]=len(rows)
        group["features"]={
            "overextension_score":_med(scores),
            "fan_width_pct":_med(x.get("fan_width_pct") for x in rows),
            "ema20_slope_3m_pct":_med(x.get("ema20_slope_3m_pct") for x in rows),
            "price_vs_ema50_pct":_med(x.get("price_vs_ema50_pct") for x in rows),
            "bottom_candidate_share":round(sum(bool(x.get("bottom_path_candidate")) for x in rows)/len(rows),3),
            "weekly_close_to_ma60_pct":_med(x.get("weekly_close_to_ma60_pct") for x in rows),
            "weekly_ma40_ma60_spread_pct":_med(x.get("weekly_ma40_ma60_spread_pct") for x in rows),
            "weekly_current_4w_return_pct":_med(x.get("weekly_current_4w_return_pct") for x in rows),
            "weekly_volatility_ratio":_med(x.get("weekly_volatility_ratio") for x in rows)}
        group["outcome"]=_outcome(rows)
        group["event_dates"]=[x["confirmation_date"] for x in rows]
    folds=[]
    for held in groups:
        train=[g for g in groups if g is not held]
        train_count=len(train)
        train_features={}
        for feature in FEATURES:
            vals=[g["features"].get(feature) for g in train]
            train_features[feature]=_med(vals)
        comparisons={}
        for feature in FEATURES:
            value=held["features"].get(feature); reference=train_features.get(feature)
            comparisons[feature]={"held_out_value":value,"training_cycle_median":reference,
                "above_training_median":(value>reference if value is not None and reference is not None else None)}
        folds.append({"held_out_cycle":held["cycle_anchor"],"held_out_event_count":held["event_count"],
            "training_cycle_count":train_count,"training_cycle_anchors":[g["cycle_anchor"] for g in train],
            "training_feature_medians":train_features,"feature_comparisons":comparisons,
            "held_out_outcome":held["outcome"],"event_dates":held["event_dates"]})
    # 固定阈值敏感性：只改变预先声明的研究探针，不使用未来标签选阈值。
    grids=[]
    for fan in (10.0,12.0,15.0):
        for slope in (3.0,5.0,8.0):
            for price in (15.0,20.0,25.0):
                cycle_scores=[]
                for g in groups:
                    hits=[]
                    for e in g["events"]:
                        flags=[e.get("fan_width_pct") is not None and e["fan_width_pct"]>=fan,
                               e.get("ema20_slope_3m_pct") is not None and e["ema20_slope_3m_pct"]>=slope,
                               e.get("price_vs_ema50_pct") is not None and e["price_vs_ema50_pct"]>=price]
                        hits.append(sum(flags))
                    cycle_scores.append({"cycle_anchor":g["cycle_anchor"],
                        "median_score":_med(hits),"events":len(hits)})
                grids.append({"fan_width_threshold_pct":fan,"ema20_slope_threshold_pct":slope,
                    "price_vs_ema50_threshold_pct":price,"cycle_scores":cycle_scores})
    anchor_by_date={day:g["cycle_anchor"] for g in groups for day in g["event_dates"]}
    special={}
    for target in ("2020-11-13","2021-05-28"):
        match=next((e for e in events if e["confirmation_date"]==target),None)
        if match:
            special[target]={"match_status":"matched","cycle_anchor":anchor_by_date.get(target),
                "overextension_score":match.get("overextension_score"),
                "bottom_path_candidate":match.get("bottom_path_candidate"),
                "return_52w_pct":match.get("return_52w_pct"),
                "mae_52w_pct":match.get("mae_52w_pct"),
                "outcome_complete":match.get("outcome_complete")}
        else:
            special[target]={"match_status":"not_found",
                "interpretation":"该日期未出现在本轮严格周线首确认事件集中，不能声称已由本模块验证。"}
    return {"version":"1.4.8","cycle_count":len(groups),
        "event_count":sum(g["event_count"] for g in groups),
        "grouping_method":"以事后历史标签中major_bull_candidate的谷底日期为完整周期锚点；下一个锚点前的所有周线确认事件归入同组，整组留出。边界仅用于研究分组，不作为实时信号。",
        "cycles":[{"cycle_anchor":g["cycle_anchor"],"next_cycle_anchor":g["next_cycle_anchor"],
            "event_count":g["event_count"],"event_dates":g["event_dates"],
            "features":g["features"],"outcome":g["outcome"]} for g in groups],
        "leave_one_cycle_out":{"fold_count":len(folds),"folds":folds},
        "fixed_threshold_sensitivity":{"grid_count":len(grids),"grid":grids,
            "thresholds":"月线扇宽10/12/15%；EMA20三月斜率3/5/8%；价格相对EMA50 15/20/25%。每组仅报告周期级分数，不据结果选择正式门槛。"},
        "special_cases":special,
        "limitations":["完整周期锚点来自事后历史标签，只用于定义留出分组；不参与当时特征或实时信号生成。",
            "目前完整大周期组数很少；留一周期结果仅为探索性对照，不能解释为准确率、成功率或概率。",
            "训练集仅由其他完整周期构成；周期级中位数对样本量与组内事件数敏感。",
            "2020-11-13与2021-05-28只按事件日期匹配；未匹配时明确标记未验证。",
            "敏感性网格为固定阈值扫描，不使用未来结果优化门槛。",
            "本模块为研究版，不接入策略A、正式六阶段、仓位阈值或cron。"],
        "research_only":True,"retrospective_cycle_labels_used_for_grouping_only":True,
        "future_data_used_for_features":False,"future_data_used_for_threshold_selection":False}
