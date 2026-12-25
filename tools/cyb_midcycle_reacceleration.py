"""V1.5.3：既有牛市中途收敛后的再启动研究（仅完整月线、因果特征）。"""
from __future__ import annotations
from statistics import median


def _summary(rows, horizon):
    key=str(horizon)
    valid=[x for x in rows if x["forward_outcomes"][key]["complete"]]
    returns=[x["forward_outcomes"][key]["return_pct"] for x in valid]
    maes=[x["forward_outcomes"][key]["mae_pct"] for x in valid]
    return {"events":len(rows),"complete":len(valid),
        "positive_return_events":sum(v>0 for v in returns),
        "median_return_pct":round(median(returns),2) if returns else None,
        "median_monthly_close_mae_pct":round(median(maes),2) if maes else None}


def _forward(closes, index, horizon):
    future=closes[index+1:index+1+horizon]
    complete=len(future)==horizon
    base=closes[index]
    return {"complete":complete,"observed_months":len(future),
        "return_pct":round((future[-1]/base-1)*100,2) if complete and future else None,
        "mfe_pct":round(max(0.0,(max(future)/base-1)*100),2) if future else None,
        "mae_pct":round(min(0.0,(min(future)/base-1)*100),2) if future else None,
        "mae_measure":"未来月末收盘价最大不利偏离；不含月内盘中极值"}


def _dedup(rows, window):
    kept=[]; last_index=None
    for row in rows:
        i=row["month_index"]
        if last_index is None or i-last_index>window:
            kept.append(row); last_index=i
    return kept


def _dedup_audit(rows):
    result={}
    for window in (3,6,12):
        selected=_dedup(rows,window)
        result[str(window)]={"window_months":window,"retained_events":len(selected),
            "removed_nearby_events":len(rows)-len(selected),
            "retained_dates":[x["date"] for x in selected],
            "forward_3m":_summary(selected,3),"forward_6m":_summary(selected,6),
            "forward_12m":_summary(selected,12)}
    return result


def _attach_outcomes(rows, closes):
    for event in rows:
        i=event["month_index"]
        event["forward_outcomes"]={str(h):_forward(closes,i,h) for h in (3,6,12)}
        event["feature_cutoff"]=event["date"]


def _cycle_groups(rows, labels):
    grouped={}
    for event in rows:
        matches=[x for x in labels if x.get("cycle_type")=="major_bull_candidate"
                 and x.get("start_trough_date") and x.get("peak_date")
                 and x["start_trough_date"]<=event["date"]<=x["peak_date"]]
        matches.sort(key=lambda x:x["start_trough_date"])
        anchor=matches[0]["start_trough_date"] if matches else None
        event["cycle_anchor_retrospective_group_only"]=anchor
        grouped.setdefault(anchor or "unassigned_or_after_peak",[]).append(event)
    return {k:{"events":len(v),"forward_3m":_summary(v,3),
        "forward_6m":_summary(v,6),"forward_12m":_summary(v,12),
        "dates":[x["date"] for x in v]} for k,v in sorted(grouped.items())}



def _long_term_health_followup(events, fan, path_by_date):
    """对C2持续扇扩张事件做去重后的前瞻趋势健康度描述，不生成过滤阈值。"""
    selected=_dedup(events,3)
    audits=[]
    for event in selected:
        i=event["month_index"]
        for_horizon={}
        for horizon in (3,6,12):
            future=fan[i+1:i+1+horizon]
            complete=len(future)==horizon
            bull=sum(bool(x.get("bull_order")) for x in future)
            ema50_up=sum((path_by_date.get(x["date"],{}).get("ema50_slope_3m_pct") or 0)>0 for x in future)
            price_above=sum((path_by_date.get(x["date"],{}).get("price_vs_ema50_pct") or 0)>0 for x in future)
            joint=sum(bool(x.get("bull_order")) and
                (path_by_date.get(x["date"],{}).get("ema50_slope_3m_pct") or 0)>0 and
                (path_by_date.get(x["date"],{}).get("price_vs_ema50_pct") or 0)>0
                for x in future)
            base=event.get("close")
            last=float(future[-1]["close"]) if future and future[-1].get("close") is not None else None
            min_close=min([float(x["close"]) for x in future if x.get("close") is not None] or [base])
            first_break={}
            for field, predicate in (
                ("bull_order",lambda x: not bool(x.get("bull_order"))),
                ("ema50_slope",lambda x: (path_by_date.get(x["date"],{}).get("ema50_slope_3m_pct") or 0)<=0),
                ("price_below_ema50",lambda x: (path_by_date.get(x["date"],{}).get("price_vs_ema50_pct") or 0)<=0)):
                first=next((x["date"] for x in future if predicate(x)),None)
                first_break[field]=first
            for_horizon[str(horizon)]={"complete":complete,"observed_months":len(future),
                "bull_order_months":bull,"ema50_positive_slope_months":ema50_up,
                "price_above_ema50_months":price_above,"joint_healthy_months":joint,
                "return_pct":round((last/base-1)*100,2) if complete and base and last is not None else None,
                "monthly_close_mae_pct":round((min_close/base-1)*100,2) if base else None,
                "first_break_dates":first_break}
        audits.append({"date":event["date"],"cycle_anchor_retrospective_group_only":event.get("cycle_anchor_retrospective_group_only"),
            "price_vs_ema50_at_signal_pct":event.get("price_vs_ema50_pct"),
            "ema50_slope_at_signal_pct":event.get("ema50_slope_3m_pct"),
            "fan_expansion_streak_at_signal":event.get("fan_expansion_streak_months"),
            "followup":for_horizon})
    summaries={}
    for horizon in (3,6,12):
        key=str(horizon); valid=[x for x in audits if x["followup"][key]["complete"]]
        summaries[key]={"events":len(audits),"complete":len(valid),
            "median_joint_healthy_months":round(median([x["followup"][key]["joint_healthy_months"] for x in valid]),2) if valid else None,
            "events_with_all_months_joint_healthy":sum(x["followup"][key]["joint_healthy_months"]==horizon for x in valid),
            "events_with_ema50_break":sum(x["followup"][key]["first_break_dates"]["ema50_slope"] is not None or x["followup"][key]["first_break_dates"]["price_below_ema50"] is not None for x in valid)}
    return {"dedup_window_months":3,"deduplicated_events":len(audits),"events":audits,
        "horizon_summaries":summaries,
        "definition":"健康月=月线多头排列、EMA50三月斜率为正、收盘价高于EMA50三项同时满足；只描述信号后的状态，不构成买入规则。"}

def midcycle_reacceleration_audit(monthly_fan_states, monthly_path_states,
                                  historical_cycle_labels=None, analysis_start="2013-01-01"):
    """分别审计首次扇宽回升与真正进入月线bull_fan_divergence的持续再扩张。"""
    fan=sorted(monthly_fan_states or [],key=lambda x:x["date"])
    paths=sorted(monthly_path_states or [],key=lambda x:x["date"])
    path_by_date={x["date"]:x for x in paths}
    rows=[]
    for i,m in enumerate(fan):
        p=path_by_date.get(m["date"])
        if not p or i<6 or m["date"]<analysis_start: continue
        previous=fan[i-1]
        lookback=fan[max(0,i-6):i]
        established=sum(bool(x.get("bull_order")) and
            (path_by_date.get(x["date"],{}).get("ema20_slope_3m_pct") or 0)>0 and
            (path_by_date.get(x["date"],{}).get("ema50_slope_3m_pct") or 0)>0
            for x in lookback)
        bottom_paths=p.get("paths") or {}
        bottom_active=any((bottom_paths.get(k) or {}).get("status") in ("candidate","confirmed")
                          for k in ("v_shape_recovery","slow_base_formation"))
        ema=m.get("ema") or {}
        close=m.get("close")
        ema20=ema.get("20")
        ema20_slope=p.get("ema20_slope_3m_pct")
        ema50_slope=p.get("ema50_slope_3m_pct")
        price50=p.get("price_vs_ema50_pct")
        prior_contraction=int(previous.get("fan_contraction_streak_months") or 0)
        prior_6m_max_contraction=max([int(x.get("fan_contraction_streak_months") or 0) for x in lookback] or [0])
        structural_restart=bool(
            previous.get("bull_order") and prior_contraction>=2 and established>=3 and
            m.get("bull_order") and close is not None and ema20 is not None and close>ema20 and
            ema20_slope is not None and ema20_slope>0 and
            ema50_slope is not None and ema50_slope>0 and
            m.get("fan_width_pct") is not None and previous.get("fan_width_pct") is not None and
            m["fan_width_pct"]>previous["fan_width_pct"] and not bottom_active)
        strict_reexpansion=bool(
            previous.get("bull_order") and prior_6m_max_contraction>=2 and established>=3 and
            m.get("bull_order") and close is not None and ema20 is not None and close>ema20 and
            ema20_slope is not None and ema20_slope>0 and ema50_slope is not None and ema50_slope>0 and
            m.get("state")=="bull_fan_divergence" and int(m.get("fan_expansion_streak_months") or 0)>=2 and
            not bottom_active)
        rows.append({"date":m["date"],"month_index":i,"close":close,
            "early_restart_trigger":structural_restart,
            "confirmed_reexpansion_trigger":strict_reexpansion,
            "prior_contraction_streak_months":prior_contraction,
            "prior_6m_established_bull_months":established,
            "fan_width_pct":m.get("fan_width_pct"),
            "prior_fan_width_pct":previous.get("fan_width_pct"),
            "fan_expansion_streak_months":int(m.get("fan_expansion_streak_months") or 0),
            "ema20_slope_3m_pct":ema20_slope,"ema50_slope_3m_pct":ema50_slope,
            "price_vs_ema50_pct":price50,
            "overextended_above_ema50_gt30pct":price50 is not None and price50>30,
            "monthly_bull_continuation_status":(p.get("paths") or {}).get("bull_continuation",{}).get("status"),
            "bottom_path_active":bottom_active,"monthly_state":p.get("monthly_state")})
    early=[x for x in rows if x["early_restart_trigger"]]
    strict=[x for x in rows if x["confirmed_reexpansion_trigger"]]
    closes=[float(x["close"]) for x in fan]
    _attach_outcomes(early,closes)
    _attach_outcomes(strict,closes)
    labels=(historical_cycle_labels or {}).get("cycles",[])
    early_groups=_cycle_groups(early,labels)
    strict_groups=_cycle_groups(strict,labels)
    long_term_health=_long_term_health_followup(strict,fan,path_by_date)
    return {"version":"1.5.4",
        "path_definition":{
            "early_restart":"此前6个月至少3个月处于多头排列且EMA20/EMA50三月斜率为正；前一个月多头排列且扇收敛连续至少2个月；当前月多头排列、收盘高于EMA20、EMA20/EMA50三月斜率均为正、扇宽较前月扩大；当前月V形/慢底候选未激活。",
            "confirmed_reexpansion":"此前6个月至少出现过连续2个月扇收敛，且至少3个月处于成熟多头；当前月多头排列、收盘高于EMA20、EMA20/EMA50斜率均为正，月线状态已进入bull_fan_divergence且扇扩张连续至少2个月；当前月V形/慢底候选未激活。该口径要求真正的多月扇扩张，不把第一个月的微弱反弹当成再启动。"},
        "monthly_state_observations":len(rows),
        "early_restart":{"signal_months":len(early),"candidate_events":early,
            "dedup_sensitivity":_dedup_audit(early),"retrospective_cycle_group_audit":early_groups},
        "confirmed_reexpansion":{"signal_months":len(strict),"candidate_events":strict,
            "dedup_sensitivity":_dedup_audit(strict),"retrospective_cycle_group_audit":strict_groups},
        "long_term_health_followup":long_term_health,
        "causal_features_only":True,"future_data_used_for_outcomes_only":True,
        "limitations":["事件以完整自然月收盘确认，信号可能晚于月内周线变化；不代表周线即时触发。",
            "前瞻MAE/MFE只用月末收盘，不含月内盘中极值，不能与周线/日线MAE直接比较。",
            "过度延伸仅标记，不否决；需与后续表现一起审计，不能将价格距EMA50单独解释为顶部。",
            "历史周期标签仅用于事后分组，不参与信号生成；分组不代表独立样本。",
            "小样本不报告准确率、成功率或概率；不搜索最优阈值、不拟合分类器。",
            "本模块仅研究既有牛市中途再启动，不接入策略A、正式六阶段、仓位阈值或cron。"]}
