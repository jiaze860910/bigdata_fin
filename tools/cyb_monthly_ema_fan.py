"""Monthly EMA fan lifecycle experiment for ChiNext (research-only).

Only completed calendar months are emitted. The state of month t uses data
available at that month close and earlier; no future labels feed the states.
"""
from datetime import date
from statistics import median


FAST_PERIODS = (3, 5, 8, 10, 12, 15, 20)
CONTEXT_PERIODS = (50,)


def _ema(values, period):
    if not values:
        return []
    alpha = 2.0 / (period + 1.0)
    out = [float(values[0])]
    for value in values[1:]:
        out.append(alpha * float(value) + (1.0 - alpha) * out[-1])
    return out


def monthly_closes(daily_rows, include_latest_partial=False):
    """Aggregate daily closes to month-end; exclude a visibly incomplete final month."""
    grouped = {}
    for day, close in daily_rows:
        key = (day.year, day.month)
        grouped[key] = (day, float(close))
    keys = sorted(grouped)
    if keys and not include_latest_partial:
        last_day = grouped[keys[-1]][0]
        if last_day.day < 28:
            keys = keys[:-1]
    return [
        {"date": grouped[key][0].isoformat(), "close": grouped[key][1],
         "year": key[0], "month": key[1]}
        for key in keys
    ]


def monthly_ema_fan_states(daily_rows, include_latest_partial=False):
    months = monthly_closes(daily_rows, include_latest_partial)
    closes = [x["close"] for x in months]
    ema_values = {p: _ema(closes, p) for p in FAST_PERIODS + CONTEXT_PERIODS}
    rows = []
    for i, month in enumerate(months):
        values = {p: ema_values[p][i] for p in ema_values}
        fast = [values[p] for p in FAST_PERIODS]
        bear_order = all(fast[k] < fast[k + 1] for k in range(len(fast) - 1))
        bull_order = all(fast[k] > fast[k + 1] for k in range(len(fast) - 1))
        spread = (values[20] - values[3]) / month["close"] * 100
        fan_width = (max(fast) - min(fast)) / month["close"] * 100
        prior = rows[i - 3] if i >= 3 else None
        prior_spread = prior["bear_fan_spread_pct"] if prior else None
        prior_width = prior["fan_width_pct"] if prior else None
        spread_change = spread - prior_spread if prior_spread is not None else None
        width_change = fan_width - prior_width if prior_width is not None else None
        prior_month_width = rows[i - 1]["fan_width_pct"] if i >= 1 else None
        convergence_1m = (
            (fan_width / prior_month_width - 1) * 100
            if prior_month_width is not None and prior_month_width > 0 else None
        )
        mid_slope = (
            (values[10] / ema_values[10][i - 3] - 1) * 100
            if i >= 3 and ema_values[10][i - 3] else None
        )
        price_vs_ema50 = (
            (month["close"] / values[50] - 1) * 100 if i >= 49 else None
        )
        state = "insufficient_history"
        if prior is not None:
            bearish_bias = month["close"] < values[20] and mid_slope is not None and mid_slope < -0.5
            bullish_bias = month["close"] > values[20] and mid_slope is not None and mid_slope > 0.5
            width_threshold = max(0.15, (prior_width or 0) * 0.08)
            if bearish_bias and width_change is not None:
                if width_change > width_threshold:
                    state = "bear_fan_divergence"
                elif width_change < -width_threshold:
                    state = "bear_fan_contraction"
                else:
                    state = "bear_fan_flat"
            elif bullish_bias and width_change is not None:
                if width_change > width_threshold:
                    state = "bull_fan_divergence"
                elif width_change < -width_threshold:
                    state = "bull_fan_contraction"
                else:
                    state = "bull_fan_flat"
            elif fan_width <= 0.8 and mid_slope is not None and abs(mid_slope) <= 1.5:
                state = "fan_compression"
            else:
                state = "mixed_or_transition"
        rows.append({
            "date": month["date"], "close": round(month["close"], 3),
            "ema": {str(k): round(v, 3) for k, v in values.items()},
            "bear_order": bear_order, "bull_order": bull_order,
            "bear_fan_spread_pct": round(spread, 3),
            "fan_width_pct": round(fan_width, 3),
            "fan_width_change_3m_pct_point": round(width_change, 3) if width_change is not None else None,
            "fan_convergence_1m_pct": round(convergence_1m, 2) if convergence_1m is not None else None,
            "fan_convergence_event": bool(convergence_1m is not None and convergence_1m <= -25),
            "fan_spread_change_3m_pct_point": round(spread_change, 3) if spread_change is not None else None,
            "ema10_slope_3m_pct": round(mid_slope, 3) if mid_slope is not None else None,
            "price_vs_ema50_pct": round(price_vs_ema50, 3) if price_vs_ema50 is not None else None,
            "state": state,
        })
    return rows


def _episodes(rows):
    episodes = []
    active = None
    for row in rows:
        state = row["state"]
        if active is None or active["state"] != state:
            if active:
                active["end_date"] = active["last_date"]
                active["duration_months"] = active["count"]
                episodes.append(active)
            active = {"state": state, "start_date": row["date"],
                      "last_date": row["date"], "start_close": row["close"],
                      "end_close": row["close"], "count": 0}
        active["last_date"] = row["date"]
        active["end_close"] = row["close"]
        active["count"] += 1
    if active:
        active["end_date"] = active["last_date"]
        active["duration_months"] = active["count"]
        episodes.append(active)
    for item in episodes:
        item["price_change_pct"] = round((item["end_close"] / item["start_close"] - 1) * 100, 2)
        item.pop("last_date", None)
        item.pop("count", None)
    return episodes


def monthly_ema_fan_audit(daily_rows, historical_cycles=None, as_of_date=None):
    states = monthly_ema_fan_states(daily_rows)
    episodes = _episodes(states)
    counts = {}
    for item in episodes:
        counts[item["state"]] = counts.get(item["state"], 0) + 1

    by_date = {x["date"]: i for i, x in enumerate(states)}
    phase_results = []
    for cycle in (historical_cycles or {}).get("cycles", []):
        if cycle.get("cycle_type") not in ("major_bull_candidate", "bear_market_rally", "unresolved"):
            continue
        start = cycle.get("start_trough_date")
        end = cycle.get("peak_date")
        if not start or not end:
            continue
        selected = [x for x in states if start <= x["date"] <= end]
        contraction = next((x for x in selected if x["state"] == "bear_fan_contraction"), None)
        compression = next((x for x in selected if x["state"] == "fan_compression"), None)
        bull_turn = next((x for x in selected if x["state"] in ("bull_fan_contraction", "bull_fan_divergence", "bull_fan_flat")), None)
        convergence = next((x for x in selected if x.get("fan_convergence_event")), None)
        phase_results.append({
            "cycle_type": cycle.get("cycle_type"),
            "start_date": start, "peak_date": end,
            "rise_pct_range": cycle.get("rise_pct_range"),
            "subsequent_drawdown_pct_range": cycle.get("post_peak_drawdown_pct_range"),
            "monthly_observations": len(selected),
            "first_bear_contraction_date": contraction["date"] if contraction else None,
            "first_fan_compression_date": compression["date"] if compression else None,
            "first_fan_convergence_date": convergence["date"] if convergence else None,
            "first_bull_fan_date": bull_turn["date"] if bull_turn else None,
            "fan_convergence_month_count": sum(bool(x.get("fan_convergence_event")) for x in selected),
            "state_sequence": [x["state"] for x in selected],
            "retrospective_label_only": True,
        })

    latest = states[-1] if states else None
    return {
        "version": "1.2.4",
        "method": (
            "日线收盘价聚合为完整自然月最后交易日收盘；EMA3/5/8/10/12/15/20构成主均线扇，"
            "EMA50作长期背景；用扇形排序、3个月EMA10斜率和3个月扇形间距变化识别发散/收敛。"
            "最后一个自然月若最后数据日早于28日则排除。所有月度状态仅使用该月及以前数据。"
        ),
        "as_of_date": as_of_date,
        "latest_completed_month": latest["date"] if latest else None,
        "monthly_observation_count": len(states),
        "state_episode_count": len(episodes),
        "state_episode_counts": counts,
        "latest_state": latest,
        "episodes": episodes,
        "monthly_states": states,
        "historical_phase_comparison": phase_results,
        "limitations": [
            "月线状态为研究特征，不是已验证的底部/顶部预测规则。",
            "EMA初值采用首月收盘递推；EMA50之前的长期背景字段为空。",
            "熊市中期反弹可能引发短期均线收敛，必须通过历史对照检验误报。",
            "历史阶段标签仅用于事后对照，不参与月线状态生成。",
            "研究版不修改策略A、正式六阶段、仓位阈值或cron。",
        ],
        "research_only": True,
    }
