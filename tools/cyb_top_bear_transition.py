"""V1.6.0: monthly top deterioration and bear-transition event study.

Retrospective peak dates are used only to align event windows. All indicators
are computed from completed monthly rows; post-peak observations are outcomes,
never inputs to a signal at an earlier month.
"""
from __future__ import annotations
from statistics import median


def _month_index(states, peak_date):
    # First completed month-end on/after the retrospective peak date.
    return next((i for i, row in enumerate(states) if row["date"] >= peak_date), None)


def _slope(row, period):
    return (row.get("ema_slopes_3m_pct") or {}).get(str(period))


def _flag(row, key):
    return row.get(key) is True


def _first_date(rows, predicate):
    return next((row["date"] for row in rows if predicate(row)), None)


def _outcome(rows, start_close, horizon):
    future=rows[:horizon]
    complete=len(future)==horizon
    last=future[-1]["close"] if future else None
    low=min((x["close"] for x in future), default=None)
    return {"complete":complete,"observed_months":len(future),
        "return_pct":round((last/start_close-1)*100,2) if complete and start_close else None,
        "monthly_close_mae_pct":round((low/start_close-1)*100,2) if low is not None and start_close else None,
        "mae_measure":"未来月末收盘价最大不利偏离，不含月内盘中极值"}


def top_bear_transition_audit(monthly_states, label_audit):
    """Compare major-cycle peaks with short/internal peak controls."""
    labels=(label_audit or {}).get("cycles",[])
    selected={}
    for label in labels:
        peak=label.get("peak_date")
        if not peak:
            continue
        if label.get("cycle_type")=="major_bull_candidate":
            group="major_bull_peak_candidate"
        elif (label.get("cycle_type")=="unresolved" and
              (label.get("start_trough_date"),peak) in {
                  ("2019-01-04","2019-04-04"),
                  ("2019-06-06","2021-02-10")}):
            group="control_internal_or_short_peak"
        else:
            continue
        current=selected.get(peak)
        if current is None or group=="major_bull_peak_candidate":
            selected[peak]={"peak_date":peak,"group":group,
                "start_trough_date":label.get("start_trough_date"),
                "retrospective_label_only":True}
    events=[]
    for peak,event in sorted(selected.items()):
        idx=_month_index(monthly_states,peak)
        if idx is None:
            continue
        anchor=monthly_states[idx]
        prior=monthly_states[max(0,idx-6):idx]
        future=monthly_states[idx+1:idx+13]
        def close_below(period):
            return lambda row: row.get("ema",{}).get(str(period)) is not None and row["close"]<row["ema"][str(period)]
        fast_date=_first_date(future,lambda x: close_below(3)(x) and (_slope(x,3) is not None and _slope(x,3)<=0))
        mid_date=_first_date(future,lambda x: close_below(10)(x) and (_slope(x,10) is not None and _slope(x,10)<=0))
        slow_date=_first_date(future,lambda x: close_below(20)(x) and (_slope(x,20) is not None and _slope(x,20)<=0))
        price50_date=_first_date(future,lambda x: x.get("price_vs_ema50_pct") is not None and x["price_vs_ema50_pct"]<=0)
        ema50_date=_first_date(future,lambda x: x.get("ema50_slope_3m_pct") is not None and x["ema50_slope_3m_pct"]<=0)
        bear_order_date=_first_date(future,lambda x:_flag(x,"bear_order"))
        event.update({
            "anchor_month":anchor["date"],"anchor_month_close":anchor["close"],
            "anchor_month_is_after_peak":anchor["date"]>=peak,
            "pre_peak_6m":{"observations":len(prior),
                "bull_order_months":sum(_flag(x,"bull_order") for x in prior),
                "fan_contraction_months":sum(x.get("state")=="bull_fan_contraction" for x in prior),
                "median_price_vs_ema50_pct":round(median([x["price_vs_ema50_pct"] for x in prior if x.get("price_vs_ema50_pct") is not None]),2) if any(x.get("price_vs_ema50_pct") is not None for x in prior) else None,
                "median_ema50_slope_3m_pct":round(median([x["ema50_slope_3m_pct"] for x in prior if x.get("ema50_slope_3m_pct") is not None]),2) if any(x.get("ema50_slope_3m_pct") is not None for x in prior) else None},
            "anchor_features":{"state":anchor.get("state"),"bull_order":anchor.get("bull_order"),
                "fan_width_pct":anchor.get("fan_width_pct"),"price_vs_ema50_pct":anchor.get("price_vs_ema50_pct"),
                "ema50_slope_3m_pct":anchor.get("ema50_slope_3m_pct"),
                "negative_ema_slope_count":anchor.get("ema_negative_slope_count")},
            "first_post_peak_deterioration":{"fast_close_below_ema3_and_slope_nonpositive":fast_date,
                "medium_close_below_ema10_and_slope_nonpositive":mid_date,
                "slow_close_below_ema20_and_slope_nonpositive":slow_date,
                "price_below_ema50":price50_date,"ema50_slope_nonpositive":ema50_date,
                "bear_ema_fan_order":bear_order_date},
            "forward_outcomes":{str(h):_outcome(monthly_states[idx+1:idx+1+h],anchor["close"],h) for h in (3,6,12)}
        })
        events.append(event)
    groups={}
    for group in ("major_bull_peak_candidate","control_internal_or_short_peak"):
        rows=[x for x in events if x["group"]==group]
        groups[group]={"events":len(rows),"dates":[x["peak_date"] for x in rows],
            "median_months_to_fast_deterioration":None}
    return {"version":"1.6.0","research_only":True,
        "method":"Retrospective peak dates align event windows only; monthly features use completed months. Trigger dates are post-peak observations, not real-time predictions.",
        "event_count":len(events),"events":events,"group_counts":groups,
        "trigger_definitions":{"fast":"收盘低于EMA3且EMA3三月斜率非正","medium":"收盘低于EMA10且EMA10三月斜率非正",
            "slow":"收盘低于EMA20且EMA20三月斜率非正","long_term":"收盘低于EMA50或EMA50三月斜率非正"},
        "limitations":["顶部日期为事后标签，不能视为实时可知","月末收盘MAE不含月内盘中极值",
            "大级别顶部和内部调整事件样本很少，不报告准确率或概率","未满观察期的事件不纳入完整期限比较"]}
