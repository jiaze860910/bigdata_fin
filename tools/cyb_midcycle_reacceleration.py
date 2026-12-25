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


def midcycle_reacceleration_audit(monthly_fan_states, monthly_path_states,
                                  historical_cycle_labels=None, analysis_start="2013-01-01"):
    """固定结构定义：既有多头结构+至少两个月收敛后，完整月线重新扩张。"""
    fan=sorted(monthly_fan_states or [],key=lambda x:x["date"])
    paths=sorted(monthly_path_states or [],key=lambda x:x["date"])
    path_by_date={x["date"]:x for x in paths}
    rows=[]
    for i,m in enumerate(fan):
        p=path_by_date.get(m["date"])
        if not p or i<6 or m["date"]<analysis_start: continue
        prior=m["date"]
        previous=fan[i-1]
        previous_path=path_by_date.get(previous["date"],{})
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
        # A mid-cycle restart must follow an established bull fan contraction,
        # then show fresh expansion while the long context remains bullish.
        trigger=bool(
            previous.get("bull_order") and prior_contraction>=2 and
            established>=3 and m.get("bull_order") and
            close is not None and ema20 is not None and close>ema20 and
            ema20_slope is not None and ema20_slope>0 and
            ema50_slope is not None and ema50_slope>0 and
            m.get("fan_width_pct") is not None and previous.get("fan_width_pct") is not None and
            m["fan_width_pct"]>previous["fan_width_pct"] and not bottom_active
        )
        rows.append({"date":m["date"],"month_index":i,"close":close,
            "trigger":trigger,"prior_contraction_streak_months":prior_contraction,
            "prior_6m_established_bull_months":established,
            "fan_width_pct":m.get("fan_width_pct"),
            "prior_fan_width_pct":previous.get("fan_width_pct"),
            "ema20_slope_3m_pct":ema20_slope,"ema50_slope_3m_pct":ema50_slope,
            "price_vs_ema50_pct":price50,
            "overextended_above_ema50_gt30pct":price50 is not None and price50>30,
            "monthly_bull_continuation_status":(p.get("paths") or {}).get("bull_continuation",{}).get("status"),
            "bottom_path_active":bottom_active,
            "monthly_state":p.get("monthly_state")})
    triggers=[x for x in rows if x["trigger"]]
    closes=[float(x["close"]) for x in fan]
    for event in triggers:
        i=event["month_index"]
        event["forward_outcomes"]={str(h):_forward(closes,i,h) for h in (3,6,12)}
        event["feature_cutoff"]=event["date"]
    labels=(historical_cycle_labels or {}).get("cycles",[])
    for event in triggers:
        matches=[x for x in labels if x.get("cycle_type")=="major_bull_candidate"
                 and x.get("start_trough_date") and x.get("peak_date")
                 and x["start_trough_date"]<=event["date"]<=x["peak_date"]]
        matches.sort(key=lambda x:x["start_trough_date"])
        event["cycle_anchor_retrospective_group_only"]=matches[0]["start_trough_date"] if matches else None
    dedup={}
    for window in (3,6,12):
        selected=_dedup(triggers,window)
        dedup[str(window)]={"window_months":window,"retained_events":len(selected),
            "removed_nearby_events":len(triggers)-len(selected),
            "retained_dates":[x["date"] for x in selected],
            "forward_3m":_summary(selected,3),"forward_6m":_summary(selected,6),
            "forward_12m":_summary(selected,12)}
    grouped={}
    for x in triggers:
        key=x.get("cycle_anchor_retrospective_group_only") or "unassigned_or_after_peak"
        grouped.setdefault(key,[]).append(x)
    cycle_summary={k:{"events":len(v),"forward_3m":_summary(v,3),
        "forward_6m":_summary(v,6),"forward_12m":_summary(v,12),
        "dates":[x["date"] for x in v]} for k,v in sorted(grouped.items())}
    return {"version":"1.5.3","path_definition":
        "确认日前已完成月线：此前6个月至少3个月处于多头排列且EMA20/EMA50三月斜率为正；前一个月多头排列且扇收敛连续至少2个月；当前月多头排列、收盘高于EMA20、EMA20/EMA50三月斜率均为正、扇宽较前月扩大；当前月V形/慢底候选未激活。价格高于EMA50超过30%不直接否决，但单独标记过度延伸。",
        "signal_months":len(triggers),"candidate_events":triggers,
        "dedup_sensitivity":dedup,"retrospective_cycle_group_audit":cycle_summary,
        "monthly_state_observations":len(rows),
        "causal_features_only":True,"future_data_used_for_outcomes_only":True,
        "limitations":["事件以完整自然月收盘确认，信号可能晚于月内周线变化；不代表周线即时触发。",
            "前瞻MAE/MFE只用月末收盘，不含月内盘中极值，不能与周线/日线MAE直接比较。",
            "过度延伸仅标记，不否决；需与后续表现一起审计，不能将价格距EMA50单独解释为顶部。",
            "历史周期标签仅用于事后分组，不参与信号生成；分组不代表独立样本。",
            "小样本不报告准确率、成功率或概率；不搜索最优阈值、不拟合分类器。",
            "本模块仅研究既有牛市中途再启动，不接入策略A、正式六阶段、仓位阈值或cron。"]}
