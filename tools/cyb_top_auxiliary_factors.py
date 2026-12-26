"""V1.6.2 causal auxiliary top-risk feature study (research-only)."""
from __future__ import annotations
from statistics import median


def monthly_ohlcv(daily_rows):
    """Aggregate OHLCV and quarantine abrupt daily volume-scale discontinuities."""
    from statistics import median
    rows = sorted(daily_rows, key=lambda x: x[0])
    scale_break_dates = set()
    volumes = [float(x[5]) for x in rows]
    for i in range(40, len(rows)):
        prior = median(volumes[i-40:i-20])
        recent = median(volumes[i-20:i])
        if prior > 0 and recent > 0 and (recent/prior >= 10 or recent/prior <= 0.1):
            scale_break_dates.add(rows[i-1][0])
    grouped = {}
    for day, op, high, low, close, volume in rows:
        key = (day.year, day.month)
        bar = grouped.setdefault(key, {"date": day.isoformat(), "open": float(op),
            "high": float(high), "low": float(low), "close": float(close), "volume": 0.0,
            "volume_scale_break": False})
        bar["date"] = day.isoformat()
        bar["high"] = max(bar["high"], float(high))
        bar["low"] = min(bar["low"], float(low))
        bar["close"] = float(close)
        bar["volume"] += float(volume)
        if day in scale_break_dates:
            bar["volume_scale_break"] = True
    bars = [grouped[k] for k in sorted(grouped)]
    if bars:
        from datetime import date
        last = date.fromisoformat(bars[-1]["date"])
        if last.day < 28:
            bars = bars[:-1]
    last_break = None
    for i, bar in enumerate(bars):
        if bar["volume_scale_break"]:
            last_break = i
        bar["volume_comparable"] = last_break is None or (i-last_break) >= 6
        bar["volume_quality_status"] = (
            "scale_break_quarantine" if not bar["volume_comparable"] else
            "comparable_after_break" if last_break is not None else "comparable")
    return bars


def _features(bars, i):
    b = bars[i]
    def ret(period):
        if i < period or bars[i-period]["close"] <= 0:
            return None
        return (b["close"] / bars[i-period]["close"] - 1) * 100
    r1, r3, r6 = ret(1), ret(3), ret(6)
    prev_r1 = ((bars[i-1]["close"] / bars[i-2]["close"] - 1) * 100
               if i >= 2 and bars[i-2]["close"] else None)
    prior_vol = [x["volume"] for x in bars[max(0, i-6):i] if x["volume"] > 0]
    vol_med = median(prior_vol) if prior_vol and b.get("volume_comparable", True) else None
    vol_ratio = b["volume"] / vol_med if vol_med else None
    prior_ranges = [((x["high"]-x["low"])/x["close"]*100)
                    for x in bars[max(0, i-12):i] if x["close"] > 0]
    range_pct = (b["high"]-b["low"])/b["close"]*100 if b["close"] else None
    range_med = median(prior_ranges) if prior_ranges else None
    trailing_volatility = [((x["high"]-x["low"])/x["close"]*100)
                           for x in bars[max(0, i-2):i+1] if x["close"] > 0]
    vol3 = sum(trailing_volatility)/len(trailing_volatility) if trailing_volatility else None
    vol12 = sum(prior_ranges)/len(prior_ranges) if prior_ranges else None
    prior_high = max((x["high"] for x in bars[max(0, i-6):i]), default=None)
    drawdown = (b["close"]/prior_high-1)*100 if prior_high else None
    return {
        "return_1m_pct": round(r1, 2) if r1 is not None else None,
        "return_3m_pct": round(r3, 2) if r3 is not None else None,
        "return_6m_pct": round(r6, 2) if r6 is not None else None,
        "previous_return_1m_pct": round(prev_r1, 2) if prev_r1 is not None else None,
        "momentum_deceleration_pp": round(r1-prev_r1, 2) if r1 is not None and prev_r1 is not None else None,
        "volume_vs_prior_6m_median": round(vol_ratio, 2) if vol_ratio is not None else None,
        "volume_quality_status": b.get("volume_quality_status", "comparable"),
        "monthly_range_pct": round(range_pct, 2) if range_pct is not None else None,
        "prior_12m_range_median_pct": round(range_med, 2) if range_med is not None else None,
        "range_vs_prior_12m_median": round(range_pct/range_med, 2) if range_pct is not None and range_med else None,
        "range_volatility_3m_pct": round(vol3, 2) if vol3 is not None else None,
        "range_volatility_prior_12m_pct": round(vol12, 2) if vol12 is not None else None,
        "drawdown_from_prior_6m_high_pct": round(drawdown, 2) if drawdown is not None else None,
    }


def _signals(f):
    r1, r3, accel = f["return_1m_pct"], f["return_3m_pct"], f["momentum_deceleration_pp"]
    vr, rr = f["volume_vs_prior_6m_median"], f["range_vs_prior_12m_median"]
    rv3, rv12 = f["range_volatility_3m_pct"], f["range_volatility_prior_12m_pct"]
    return {
        "price_momentum_negative": bool(r1 is not None and r3 is not None and r1 < 0 and r3 < 0),
        "price_momentum_decelerating": bool(accel is not None and accel <= -5),
        "high_volume_down_month": (bool(r1 is not None and r1 < 0 and vr >= 1.5) if vr is not None else None),
        "volume_dryup_after_decline": (bool(r3 is not None and r3 < 0 and vr <= 0.7) if vr is not None else None),
        "monthly_range_expansion": bool(rr is not None and rr >= 1.5),
        "short_term_range_volatility_expansion": bool(rv3 is not None and rv12 is not None and rv12 > 0 and rv3 >= rv12*1.5),
    }


def causal_auxiliary_top_risk_audit(daily_rows, label_audit):
    bars = monthly_ohlcv(daily_rows)
    features = [_features(bars, i) for i in range(len(bars))]
    signals = [_signals(x) for x in features]
    # Labels only select the event windows. No peak label enters a monthly feature.
    selected = {}
    for c in (label_audit or {}).get("cycles", []):
        peak = c.get("peak_date")
        if not peak:
            continue
        if c.get("cycle_type") == "major_bull_candidate":
            group = "major_bull_peak_candidate"
        elif c.get("cycle_type") == "unresolved" and (
            c.get("start_trough_date"), peak) in {
                ("2019-01-04", "2019-04-04"), ("2019-06-06", "2021-02-10")}:
            group = "internal_peak_control"
        else:
            continue
        if peak not in selected or group == "major_bull_peak_candidate":
            selected[peak] = {"peak_date": peak, "group": group}
    events = []
    feature_names = list(signals[0]) if signals else []
    for peak, meta in sorted(selected.items()):
        eligible = [i for i, b in enumerate(bars) if b["date"] < peak]
        if not eligible:
            continue
        i = eligible[-1]
        snapshot = {"date": bars[i]["date"], **features[i], "signals": signals[i]}
        # Record last pre-peak occurrence within 3/6/12 months for each independent feature.
        recency = {}
        for name in feature_names:
            hits = [bars[j]["date"] for j in range(max(0, i-11), i+1) if signals[j][name]]
            def age(d):
                y1,m1=map(int,d[:7].split("-")); y2,m2=map(int,peak[:7].split("-"))
                return (y2-y1)*12+(m2-m1)
            last = hits[-1] if hits else None
            recency[name] = {"last_signal_date": last,
                "within_3m": bool(last and age(last) <= 3),
                "within_6m": bool(last and age(last) <= 6),
                "within_12m": bool(last and age(last) <= 12),
                "age_months": age(last) if last else None}
        meta.update({"last_available_month_before_peak": bars[i]["date"],
                     "pre_peak_features": snapshot, "feature_recency": recency})
        events.append(meta)
    groups = {}
    for group in ("major_bull_peak_candidate", "internal_peak_control"):
        subset = [e for e in events if e["group"] == group]
        groups[group] = {"events": len(subset), "feature_summary": {}}
        for name in feature_names:
            groups[group]["feature_summary"][name] = {
                "snapshot_hits": sum(e["pre_peak_features"]["signals"][name] is True for e in subset),
                "available_events": sum(e["pre_peak_features"]["signals"][name] is not None for e in subset),
                "within_3m": sum(e["feature_recency"][name]["within_3m"] for e in subset),
                "within_6m": sum(e["feature_recency"][name]["within_6m"] for e in subset),
                "within_12m": sum(e["feature_recency"][name]["within_12m"] for e in subset)}
    return {
        "version": "1.6.2", "research_only": True,
        "method": "OHLCV聚合至完整月线；价格动量、量能和月内高低振幅独立计算；只使用顶部日期之前可用月份。",
        "data_months": len(bars), "data_start": bars[0]["date"] if bars else None,
        "data_end": bars[-1]["date"] if bars else None,
        "feature_definitions": {
            "price_momentum_negative": "1个月和3个月收益均为负",
            "price_momentum_decelerating": "1个月收益较前一个月下降至少5个百分点",
            "high_volume_down_month": "月收益为负且成交量达到此前6个月中位数1.5倍；成交量口径断点隔离期标记为不可用",
            "volume_dryup_after_decline": "3个月收益为负且成交量低于此前6个月中位数70%；成交量口径断点隔离期标记为不可用",
            "monthly_range_expansion": "月度高低振幅达到此前12个月中位数1.5倍",
            "short_term_range_volatility_expansion": "最近3个月平均月振幅达到此前12个月平均值1.5倍"},
        "event_count": len(events), "events": events, "group_comparison": groups,
        "limitations": ["成交量是指数成分股合计成交量口径，不能等同于资金净流入或主动卖压。检测到滚动20日成交量中位数发生至少10倍跳变时，隔离该断点及其后6个完整月，避免把数据口径变化误当成量能萎缩。",
            "振幅采用月度最高价至最低价，不等同于日收益率波动率。",
            "指数数据没有市场宽度字段，本轮不能验证市场宽度。",
            "阈值为预先透明的探索性门槛，未经过独立样本外验证。",
            "顶部标签仅用于事后分组，不能进入实时特征。",
            "事件数量很少，命中数不等于准确率、胜率或概率。"]}
