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
        slope_by_period = {
            str(p): round((values[p] / ema_values[p][i - 3] - 1) * 100, 3)
            if i >= 3 and ema_values[p][i - 3] else None
            for p in FAST_PERIODS
        }
        positive_slope_count = sum(v is not None and v > 0 for v in slope_by_period.values())
        negative_slope_count = sum(v is not None and v < 0 for v in slope_by_period.values())
        prior_width_6m = [x["fan_width_pct"] for x in rows[max(0, i - 5):i + 1]]
        width_vs_6m_high = (
            (fan_width / max(prior_width_6m) - 1) * 100
            if prior_width_6m and max(prior_width_6m) > 0 else None
        )
        contraction_streak = 0
        if i >= 1 and fan_width < rows[i - 1]["fan_width_pct"]:
            contraction_streak = 1
            k = i - 1
            while k >= 1 and rows[k]["fan_width_pct"] < rows[k - 1]["fan_width_pct"]:
                contraction_streak += 1
                k -= 1
        expansion_streak = 0
        if i >= 1 and fan_width > rows[i - 1]["fan_width_pct"]:
            expansion_streak = 1
            k = i - 1
            while k >= 1 and rows[k]["fan_width_pct"] > rows[k - 1]["fan_width_pct"]:
                expansion_streak += 1
                k -= 1
        price_vs_ema50 = (
            (month["close"] / values[50] - 1) * 100 if i >= 49 else None
        )
        ema50_slope_3m = (
            (values[50] / ema_values[50][i - 3] - 1) * 100
            if i >= 3 and ema_values[50][i - 3] else None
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
            "fan_width_vs_6m_high_pct": round(width_vs_6m_high, 2) if width_vs_6m_high is not None else None,
            "fan_contraction_streak_months": contraction_streak,
            "fan_expansion_streak_months": expansion_streak,
            "ema_slopes_3m_pct": slope_by_period,
            "ema_positive_slope_count": positive_slope_count,
            "ema_negative_slope_count": negative_slope_count,
            "fan_width_change_3m_pct_point": round(width_change, 3) if width_change is not None else None,
            "fan_convergence_1m_pct": round(convergence_1m, 2) if convergence_1m is not None else None,
            "fan_convergence_event": bool(convergence_1m is not None and convergence_1m <= -25),
            "fan_spread_change_3m_pct_point": round(spread_change, 3) if spread_change is not None else None,
            "ema10_slope_3m_pct": round(mid_slope, 3) if mid_slope is not None else None,
            "price_vs_ema50_pct": round(price_vs_ema50, 3) if price_vs_ema50 is not None else None,
            "ema50_slope_3m_pct": round(ema50_slope_3m, 3) if ema50_slope_3m is not None else None,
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


def _monthly_fan_lifecycle(rows):
    """Causal monthly fan lifecycle states plus separately labelled forward outcomes."""
    staged = []
    for i, row in enumerate(rows):
        width = row.get("fan_width_pct")
        history = [x["fan_width_pct"] for x in rows[max(0, i - 35):i + 1]
                   if x.get("fan_width_pct") is not None]
        percentile = None
        if width is not None and history:
            percentile = round(sum(x <= width for x in history) / len(history) * 100, 1)
        ema = row.get("ema") or {}
        ema10 = ema.get("10")
        close = row.get("close")
        slope = row.get("ema10_slope_3m_pct")
        change = row.get("fan_width_change_3m_pct_point")
        threshold = max(0.15, abs(width or 0) * 0.08)
        state = "mixed_transition"
        if row.get("bear_order") and slope is not None and slope < -0.5:
            if change is not None and change > threshold:
                state = "bear_fan_expansion"
            elif change is not None and change < -threshold:
                state = "bear_fan_contraction"
            else:
                state = "bear_fan_flat"
            if close is not None and ema10 is not None and close > ema10:
                state = "bear_bottom_transition"
        elif row.get("bull_order") and slope is not None and slope > 0.5:
            if close is not None and ema10 is not None and close < ema10:
                state = "bull_top_transition"
            elif change is not None and change > threshold:
                state = "bull_fan_expansion"
            elif change is not None and change < -threshold:
                state = "bull_fan_contraction"
            else:
                state = "bull_fan_flat"
        elif percentile is not None and percentile <= 20:
            state = "fan_compression"
        staged.append({
            "date": row["date"], "close": close, "state": state,
            "fan_width_pct": width, "fan_width_36m_percentile": percentile,
            "ema10_slope_3m_pct": slope,
            "fan_width_change_3m_pct_point": change,
            "bear_order": row.get("bear_order"), "bull_order": row.get("bull_order"),
        })

    episodes = []
    active = None
    for row in staged:
        if active is None or active["state"] != row["state"]:
            if active:
                active["end_date"] = active["last_date"]
                active["duration_months"] = active["count"]
                episodes.append(active)
            active = {"state": row["state"], "start_date": row["date"],
                      "last_date": row["date"], "start_close": row["close"],
                      "end_close": row["close"], "count": 0}
        active["last_date"] = row["date"]
        active["end_close"] = row["close"]
        active["count"] += 1
    if active:
        active["end_date"] = active["last_date"]
        active["duration_months"] = active["count"]
        episodes.append(active)

    # Pre-episode context is strictly trailing: distinguish a compression after a
    # prolonged bear fan from a shallow mid-bear pause. No future row is consulted.
    for episode in episodes:
        start_index = next(i for i, x in enumerate(staged) if x["date"] == episode["start_date"])
        source = rows[start_index]
        trailing6 = staged[max(0, start_index - 6):start_index]
        trailing12 = staged[max(0, start_index - 12):start_index]
        raw6 = rows[max(0, start_index - 6):start_index]
        raw12 = rows[max(0, start_index - 12):start_index]
        ema50_now = (source.get("ema") or {}).get("50")
        ema50_prior = (rows[start_index - 3].get("ema") or {}).get("50") if start_index >= 3 else None
        ema50_slope = ((ema50_now / ema50_prior - 1) * 100) if ema50_now and ema50_prior else None
        prior_states = [x["state"] for x in trailing6]
        collapsed_sequence = []
        for state in prior_states:
            if not collapsed_sequence or collapsed_sequence[-1] != state:
                collapsed_sequence.append(state)
        episode["pre_context"] = {
            "prior_6m_bear_expansion_months": sum(x["state"] == "bear_fan_expansion" for x in trailing6),
            "prior_12m_bear_expansion_months": sum(x["state"] == "bear_fan_expansion" for x in trailing12),
            "prior_6m_bear_contraction_months": sum(x["state"] == "bear_fan_contraction" for x in trailing6),
            "prior_12m_bear_contraction_months": sum(x["state"] == "bear_fan_contraction" for x in trailing12),
            "prior_6m_max_fan_width_pct": round(max((x["fan_width_pct"] for x in raw6), default=0), 3) if raw6 else None,
            "prior_12m_max_fan_width_pct": round(max((x["fan_width_pct"] for x in raw12), default=0), 3) if raw12 else None,
            "start_fan_width_36m_percentile": source.get("fan_width_36m_percentile"),
            "start_ema50_slope_3m_pct": round(ema50_slope, 3) if ema50_slope is not None else None,
            "start_price_vs_ema50_pct": source.get("price_vs_ema50_pct"),
            "prior_6m_state_sequence": collapsed_sequence,
            "start_bear_order": source.get("bear_order"),
            "start_bull_order": source.get("bull_order"),
        }
        episode["price_change_pct"] = round((episode["end_close"] / episode["start_close"] - 1) * 100, 2)
        episode["forward_outcomes"] = {}
        for horizon in (3, 6, 12):
            future = staged[start_index + horizon] if start_index + horizon < len(staged) else None
            window = staged[start_index + 1:start_index + horizon + 1]
            if future is None:
                episode["forward_outcomes"][str(horizon)] = {"status": "pending", "return_pct": None, "max_drawdown_pct": None}
                continue
            trough = min((x["close"] for x in window), default=episode["start_close"])
            episode["forward_outcomes"][str(horizon)] = {
                "status": "complete",
                "return_pct": round((future["close"] / episode["start_close"] - 1) * 100, 2),
                "max_drawdown_pct": round((trough / episode["start_close"] - 1) * 100, 2),
            }
    transition_events = []
    for i, row in enumerate(rows):
        slopes = row.get("ema_slopes_3m_pct") or {}
        prev_slopes = rows[i - 1].get("ema_slopes_3m_pct") or {} if i else {}
        turns = []
        for period in ("3", "5", "8", "10", "12", "15", "20"):
            now, prev = slopes.get(period), prev_slopes.get(period)
            if now is not None and prev is not None:
                if prev <= 0 < now: turns.append("ema" + period + "_slope_up")
                elif prev >= 0 > now: turns.append("ema" + period + "_slope_down")
        ema, prev_ema = row.get("ema") or {}, (rows[i - 1].get("ema") or {}) if i else {}
        for period in ("20", "50"):
            now_line, old_line = ema.get(period), prev_ema.get(period)
            if now_line and old_line:
                if rows[i - 1]["close"] <= old_line and row["close"] > now_line:
                    turns.append("price_cross_above_ema" + period)
                elif rows[i - 1]["close"] >= old_line and row["close"] < now_line:
                    turns.append("price_cross_below_ema" + period)
        if turns: transition_events.append({"date": row["date"], "events": turns})
    transition_sequences = []
    for episode in [x for x in episodes if x["state"] == "fan_compression"]:
        start_index = next(i for i, x in enumerate(staged) if x["date"] == episode["start_date"])
        end_index = min(len(rows), start_index + 13)
        milestones = {}
        for event in transition_events:
            if rows[start_index]["date"] <= event["date"] <= rows[end_index - 1]["date"]:
                for name in event["events"]: milestones.setdefault(name, event["date"])
        # Persistence checks are evaluated at each month using only current and prior rows.
        def streak_at(index, predicate, limit=3):
            n = 0
            for k in range(index, max(-1, index - limit), -1):
                if k < 0 or not predicate(rows[k]):
                    break
                n += 1
            return n
        start_to_confirmation = {}
        for key, period in (("fast", "5"), ("middle", "10"), ("core", "20"), ("long", "50")):
            first = next((k for k in range(start_index, end_index)
                          if (rows[k].get("ema_slopes_3m_pct") or {}).get(period) is not None
                          and (rows[k].get("ema_slopes_3m_pct") or {}).get(period) > 0), None)
            start_to_confirmation[key] = {
                "first_positive_slope_date": rows[first]["date"] if first is not None else None,
                "positive_slope_streak_at_first": streak_at(first, lambda z: (z.get("ema_slopes_3m_pct") or {}).get(period, 0) > 0) if first is not None else 0,
            }
        transition_sequences.append({
            "compression_start": episode["start_date"],
            "compression_duration_months": episode["duration_months"],
            "milestones_within_12m": milestones,
            "first_positive_slope_by_group": start_to_confirmation,
            "order_fast_middle_core_long": [
                start_to_confirmation[k]["first_positive_slope_date"] for k in ("fast","middle","core","long")
            ],
            "strictly_ordered_turns": all(
                start_to_confirmation[a]["first_positive_slope_date"] is not None
                and start_to_confirmation[b]["first_positive_slope_date"] is not None
                and start_to_confirmation[a]["first_positive_slope_date"] <= start_to_confirmation[b]["first_positive_slope_date"]
                for a,b in (("fast","middle"),("middle","core"),("core","long"))
            ),
            "forward_12m_status": episode["forward_outcomes"]["12"]["status"],
            "forward_12m_return_pct": episode["forward_outcomes"]["12"]["return_pct"],
        })

    compression_groups = [x for x in episodes if x["state"] == "fan_compression"]
    compression_context = {
        "episode_count": len(compression_groups),
        "prior_bear_intensity": {
            "high": [x for x in compression_groups if x["pre_context"]["prior_6m_bear_expansion_months"] >= 3],
            "low": [x for x in compression_groups if x["pre_context"]["prior_6m_bear_expansion_months"] < 3],
        },
    }
    compression_comparison = {}
    for label, group in compression_context["prior_bear_intensity"].items():
        compression_comparison[label] = {
            "episodes": len(group),
            "avg_prior_6m_bear_expansion_months": round(sum(x["pre_context"]["prior_6m_bear_expansion_months"] for x in group) / len(group), 2) if group else None,
            "avg_start_price_vs_ema50_pct": round(sum(x["pre_context"]["start_price_vs_ema50_pct"] for x in group if x["pre_context"]["start_price_vs_ema50_pct"] is not None) / max(1, sum(x["pre_context"]["start_price_vs_ema50_pct"] is not None for x in group)), 2) if group else None,
            "forward_6m_positive": sum(x["forward_outcomes"]["6"]["status"] == "complete" and x["forward_outcomes"]["6"]["return_pct"] > 0 for x in group),
            "forward_6m_complete": sum(x["forward_outcomes"]["6"]["status"] == "complete" for x in group),
            "examples": [{"start": x["start_date"], "months": x["duration_months"], "pre_context": x["pre_context"], "forward_6m": x["forward_outcomes"]["6"]} for x in group],
        }
    return {"monthly_states": staged, "episodes": episodes,
            "compression_context_comparison": compression_comparison,
            "transition_events": transition_events,
            "compression_transition_sequences": transition_sequences,
            "state_episode_count": len(episodes),
            "state_counts": {k: sum(x["state"] == k for x in staged)
                             for k in sorted({x["state"] for x in staged})},
            "method": "每月仅使用当月及之前数据；扇宽分位数采用截至当月的滚动36个月窗口。未来3/6/12个月收益与最大回撤仅为事后结果审计。"}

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

    # Causal persistence-combination experiment: qualifying runs begin only when
    # the selected EMA slopes have remained positive for the requested consecutive months.
    def _streak(index, period):
        n = 0
        for k in range(index, -1, -1):
            value = (states[k].get("ema_slopes_3m_pct") or {}).get(period)
            if value is None or value <= 0:
                break
            n += 1
        return n

    persistence_combinations = []
    for fast_min, middle_min, core_min in ((1,1,0),(2,1,0),(2,2,0),(2,2,1),(3,2,1),(2,2,2)):
        qualifying = []
        for i, row in enumerate(states):
            streaks = {"fast_5": _streak(i,"5"), "middle_10": _streak(i,"10"), "core_20": _streak(i,"20")}
            passed = streaks["fast_5"] >= fast_min and streaks["middle_10"] >= middle_min and (core_min == 0 or streaks["core_20"] >= core_min)
            qualifying.append((passed, streaks))
        starts = [i for i,(passed,_) in enumerate(qualifying) if passed and (i == 0 or not qualifying[i-1][0])]
        events = []
        for i in starts:
            item = states[i]
            outcomes = {}
            for horizon in (3,6,12):
                j = i + horizon
                if j < len(states):
                    future = states[i+1:j+1]
                    peak = item["close"]
                    max_dd = 0.0
                    for f in future:
                        peak = max(peak, f["close"])
                        max_dd = min(max_dd, (f["close"]/peak-1)*100)
                    outcomes[str(horizon)] = {
                        "status":"complete",
                        "return_pct":round((states[j]["close"]/item["close"]-1)*100,2),
                        "max_drawdown_pct":round(max_dd,2),
                    }
                else:
                    outcomes[str(horizon)] = {"status":"pending","return_pct":None,"max_drawdown_pct":None}
            events.append({
                "date":item["date"],"state":item["state"],"fan_width_pct":item.get("fan_width_pct"),
                "price_vs_ema50_pct":item.get("price_vs_ema50_pct"),
                "streaks":qualifying[i][1],"forward":outcomes,
            })
        persistence_combinations.append({
            "min_streaks":{"ema5":fast_min,"ema10":middle_min,"ema20":core_min},
            "event_count":len(events),
            "events_with_6m_complete":sum(x["forward"]["6"]["status"]=="complete" for x in events),
            "positive_6m":sum(x["forward"]["6"]["status"]=="complete" and x["forward"]["6"]["return_pct"]>0 for x in events),
            "events_with_12m_complete":sum(x["forward"]["12"]["status"]=="complete" for x in events),
            "positive_12m":sum(x["forward"]["12"]["status"]=="complete" and x["forward"]["12"]["return_pct"]>0 for x in events),
            "events":events,
        })

    latest = states[-1] if states else None
    lifecycle = _monthly_fan_lifecycle(states)
    return {
        "version": "1.3.3",
        "method": (
            "日线收盘价聚合为完整自然月最后交易日收盘；EMA3/5/8/10/12/15/20构成主均线扇，"
            "EMA50作长期背景；用扇形排序、3个月EMA10斜率和3个月扇形间距变化识别发散/收敛。"
            "最后一个自然月若最后数据日早于28日则排除。所有月度状态仅使用该月及以前数据；增加收敛幅度/持续时间联合敏感性和信号后扇宽重新扩张审计。"
        ),
        "as_of_date": as_of_date,
        "latest_completed_month": latest["date"] if latest else None,
        "monthly_observation_count": len(states),
        "state_episode_count": len(episodes),
        "state_episode_counts": counts,
        "latest_state": latest,
        "episodes": episodes,
        "monthly_states": states,
        "lifecycle_audit": lifecycle,
        "persistence_combination_audit": persistence_combinations,
        "historical_phase_comparison": phase_results,
        "limitations": [
            "月线状态为研究特征，不是已验证的底部/顶部预测规则。",
            "EMA初值采用首月收盘递推；EMA50之前的长期背景字段为空。",
            "熊市中期反弹可能引发短期均线收敛，必须通过历史对照检验误报。",
            "历史阶段标签仅用于事后对照，不参与月线状态生成。",
            "月线生命周期状态仅使用截至当月的数据；滚动36个月扇宽分位数不读取未来月份。",
            "生命周期episode的未来3/6/12个月收益和最大回撤是事后结果，未完成观察期标记pending，不提前分类。",
            "研究版不修改策略A、正式六阶段、仓位阈值或cron。",
        ],
        "research_only": True,
    }


def monthly_fan_weekly_gate_audit(daily_rows, lifecycle_audit, historical_cycles=None):
    """Join completed-month EMA fan context to causal weekly bull-watch/confirmation episodes.

    The weekly episode dates come from a causal state machine. Monthly context is
    the latest completed month at or before each episode start. Retrospective cycle
    labels are used only to group outcomes after signal generation.
    """
    months = monthly_ema_fan_states(daily_rows)
    episodes = ((lifecycle_audit or {}).get("causal_state_machine") or {}).get("episodes", [])
    cycles = (historical_cycles or {}).get("cycles", [])
    def month_at(day):
        found = None
        for month in months:
            if month["date"] <= day:
                found = month
            else:
                break
        return found

    def phase_at(day):
        matches = [x for x in cycles
                   if x.get("start_trough_date") and x.get("peak_date")
                   and x["start_trough_date"] <= day <= x["peak_date"]]
        # A bear-market rally's aftermath remains in the bear regime until a subsequent
        # trough is established; include this post-peak interval when grouping signals.
        if not matches:
            aftermath = [x for x in cycles
                         if x.get("cycle_type") == "bear_market_rally"
                         and x.get("peak_date") and x["peak_date"] < day
                         and any(t >= day for t in (x.get("end_trough_dates") or []))]
            aftermath.sort(key=lambda x: (
                min((t for t in (x.get("end_trough_dates") or []) if t >= day), default="9999-12-31"),
                -(x.get("threshold_support_count") or 0),
            ))
            if aftermath:
                return "bear_market_rally"
        # Prefer the broad, multi-threshold bull/rally label over nested unresolved swings.
        matches.sort(key=lambda x: (
            0 if x.get("cycle_type") in ("major_bull_candidate", "bear_market_rally") else 1,
            -(x.get("threshold_support_count") or 0),
            -(x.get("duration_weeks_range") or [0])[0],
        ))
        return matches[0].get("cycle_type", "unclassified") if matches else "unclassified"

    records = []
    for episode in episodes:
        if episode.get("state") not in ("bull_watch", "bull_confirmed"):
            continue
        day = episode.get("start_date")
        month = month_at(day) if day else None
        if not month:
            continue
        fan_state = month["state"]
        bull_fan = fan_state in ("bull_fan_contraction", "bull_fan_divergence", "bull_fan_flat")
        above_long = month.get("price_vs_ema50_pct") is not None and month["price_vs_ema50_pct"] > 0
        aligned = bool(bull_fan and above_long)
        # Structural descriptors use only the completed monthly observations through signal month.
        month_index = next((i for i, x in enumerate(months) if x["date"] == month["date"]), None)
        future_widths = {}
        for horizon in (1, 2, 3):
            future = months[month_index + horizon] if month_index is not None and month_index + horizon < len(months) else None
            future_widths[str(horizon)] = future.get("fan_width_pct") if future else None
        forward_expansion = {
            str(h): (
                round((future_widths[str(h)] / month["fan_width_pct"] - 1) * 100, 2)
                if future_widths[str(h)] is not None and month["fan_width_pct"] else None
            ) for h in (1, 2, 3)
        }
        records.append({
            "signal_state": episode["state"],
            "signal_date": day,
            "lifecycle_stage": episode.get("lifecycle_stage"),
            "retrospective_phase": phase_at(day),
            "monthly_context_date": month["date"],
            "monthly_fan_state": fan_state,
            "monthly_bull_order": month["bull_order"],
            "monthly_price_vs_ema50_pct": month.get("price_vs_ema50_pct"),
            "monthly_ema10_slope_3m_pct": month.get("ema10_slope_3m_pct"),
            "fan_width_pct": month.get("fan_width_pct"),
            "fan_width_vs_6m_high_pct": month.get("fan_width_vs_6m_high_pct"),
            "fan_contraction_streak_months": month.get("fan_contraction_streak_months"),
            "fan_expansion_streak_months": month.get("fan_expansion_streak_months"),
            "ema_positive_slope_count": month.get("ema_positive_slope_count"),
            "ema_negative_slope_count": month.get("ema_negative_slope_count"),
            "ema_slopes_3m_pct": month.get("ema_slopes_3m_pct"),
            "forward_fan_width_pct": future_widths,
            "forward_fan_expansion_pct": forward_expansion,
            "forward_expansion_20pct_within_1m": forward_expansion["1"] is not None and forward_expansion["1"] >= 20,
            "forward_expansion_20pct_within_2m": any(forward_expansion[str(h)] is not None and forward_expansion[str(h)] >= 20 for h in (1, 2)),
            "forward_expansion_20pct_within_3m": any(forward_expansion[str(h)] is not None and forward_expansion[str(h)] >= 20 for h in (1, 2, 3)),
            "bull_fan_state": bull_fan,
            "above_ema50": above_long,
            "strict_monthly_gate_pass": aligned,
            "gate_would_delay_or_block": not aligned,
        })

    summary = {}
    for phase in ("major_bull_candidate", "bear_market_rally", "unresolved", "unclassified"):
        for signal_state in ("bull_watch", "bull_confirmed"):
            group = [x for x in records if x["retrospective_phase"] == phase and x["signal_state"] == signal_state]
            if group:
                summary[f"{phase}:{signal_state}"] = {
                    "signals": len(group),
                    "strict_gate_pass": sum(x["strict_monthly_gate_pass"] for x in group),
                    "strict_gate_block_or_delay": sum(x["gate_would_delay_or_block"] for x in group),
                }

    width_threshold_sensitivity = []
    for threshold in (6, 8, 10, 12, 15, 18):
        row = {"max_fan_width_pct": threshold}
        for signal_state in ("bull_watch", "bull_confirmed"):
            group = [x for x in records if x["signal_state"] == signal_state]
            row[signal_state] = {
                "signals": len(group),
                "pass": sum(x.get("fan_width_pct") is not None and x["fan_width_pct"] <= threshold for x in group),
                "blocked": sum(x.get("fan_width_pct") is None or x["fan_width_pct"] > threshold for x in group),
            }
        for phase in ("major_bull_candidate", "bear_market_rally", "unclassified"):
            group = [x for x in records if x["retrospective_phase"] == phase and x["signal_state"] == "bull_confirmed"]
            if group:
                row[phase + "_confirmed"] = {
                    "signals": len(group),
                    "pass": sum(x.get("fan_width_pct") is not None and x["fan_width_pct"] <= threshold for x in group),
                    "blocked": sum(x.get("fan_width_pct") is None or x["fan_width_pct"] > threshold for x in group),
                }
        width_threshold_sensitivity.append(row)

    # Sensitivity combines current absolute fan width, six-month compression depth,
    # and contemporaneous contraction streak. It is descriptive, not a selected rule.
    structural_sensitivity = []
    for max_width in (6, 8, 10, 12, 15, 18):
        for min_compression in (20, 30, 40):
            for min_streak in (0, 1, 2):
                passed = [x for x in records
                          if x.get("fan_width_pct") is not None
                          and x["fan_width_pct"] <= max_width
                          and x.get("fan_width_vs_6m_high_pct") is not None
                          and x["fan_width_vs_6m_high_pct"] <= -min_compression
                          and (min_streak == 0 or (x.get("fan_contraction_streak_months") or 0) >= min_streak)]
                row = {
                    "max_fan_width_pct": max_width,
                    "min_6m_compression_pct": min_compression,
                    "min_contraction_streak_months": min_streak,
                    "all": {"signals": len(records), "pass": len(passed), "blocked": len(records)-len(passed)},
                }
                for phase in ("major_bull_candidate", "bear_market_rally", "unclassified"):
                    group = [x for x in records if x["retrospective_phase"] == phase]
                    row[phase] = {
                        "signals": len(group),
                        "pass": sum(x in passed for x in group),
                        "blocked": len(group)-sum(x in passed for x in group),
                    }
                for signal_state in ("bull_watch", "bull_confirmed"):
                    group = [x for x in records if x["signal_state"] == signal_state]
                    row[signal_state] = {
                        "signals": len(group),
                        "pass": sum(x in passed for x in group),
                        "blocked": len(group)-sum(x in passed for x in group),
                    }
                structural_sensitivity.append(row)

    forward_expansion_summary = {}
    for phase in ("major_bull_candidate", "bear_market_rally", "unclassified"):
        group = [x for x in records if x["retrospective_phase"] == phase]
        if group:
            forward_expansion_summary[phase] = {
                "signals": len(group),
                "expansion_20pct_within_1m": sum(x["forward_expansion_20pct_within_1m"] for x in group),
                "expansion_20pct_within_2m": sum(x["forward_expansion_20pct_within_2m"] for x in group),
                "expansion_20pct_within_3m": sum(x["forward_expansion_20pct_within_3m"] for x in group),
                "records": [{"date": x["signal_date"], "width": x["fan_width_pct"],
                             "forward_expansion_pct": x["forward_fan_expansion_pct"]} for x in group],
            }

    # Explicit anchor cases show the fan context available at their actual causal dates.
    anchors = []
    for day in ("2015-12-31", "2019-03-15", "2019-09-30", "2021-05-28", "2024-10-25", "2024-12-20"):
        match = next((x for x in records if x["signal_date"] == day), None)
        if match:
            anchors.append(match)

    return {
        "version": "1.3.1",
        "method": "把每个因果周线bull_watch/bull_confirmed区间首周，与该日期之前最近一个已完成月线EMA扇状态对齐。严格实验门槛=月线处于bull_fan_contraction/divergence/flat，且月收盘高于EMA50。历史周期标签只用于事后分组，不参与信号生成。",
        "weekly_bull_signal_count": len(records),
        "strict_gate_pass_count": sum(x["strict_monthly_gate_pass"] for x in records),
        "strict_gate_block_or_delay_count": sum(x["gate_would_delay_or_block"] for x in records),
        "cohort_summary": summary,
        "fan_width_threshold_sensitivity": width_threshold_sensitivity,
        "structural_sensitivity": structural_sensitivity,
        "forward_expansion_summary": forward_expansion_summary,
        "anchor_cases": anchors,
        "signal_records": records,
        "limitations": [
            "这是对既有因果周线信号的月线背景过滤回放，不代表已经验证的交易规则。",
            "月线状态只取信号日期之前最近的完整月，不使用当月未完成月线。",
            "过滤未通过表示延迟或暂缓，不等于永久否决；本版尚未定义重新放行规则。",
            "历史阶段标签仅用于事后分组，禁止参与月线状态或周线信号生成。",
            "研究结果不修改策略A、正式六阶段、仓位阈值或cron。",
            "扇宽绝对值、六个月压缩幅度和连续收敛月数的联合敏感性仅作样本内描述，不得直接选为正式过滤阈值。",
            "信号后的1至3个月扇宽扩张属于事后诊断，只能评价信号质量，绝不参与信号当时的过滤判断。",
            "连续收敛月数为零并不等于底部失败；有效恢复也可能在扇宽已压缩后开始重新扩张。",
        ],
        "research_only": True,
    }


def monthly_fan_combined_structure_audit(signal_records):
    """Causal joint audit of monthly EMA slope breadth and fan compression."""
    records = list(signal_records or [])
    grids = []
    for max_width in (8, 10, 12, 15):
        for min_compression in (20, 30):
            for min_positive in (3, 5):
                for require_ema20 in (False, True):
                    passed = []
                    for x in records:
                        width = x.get("fan_width_pct")
                        compression = x.get("fan_width_vs_6m_high_pct")
                        slopes = x.get("ema_slopes_3m_pct") or {}
                        positive = sum(v is not None and float(v) > 0 for v in slopes.values())
                        core20 = slopes.get("20")
                        ok = (width is not None and float(width) <= max_width and
                              compression is not None and float(compression) <= -min_compression and
                              positive >= min_positive and
                              (not require_ema20 or (core20 is not None and float(core20) > 0)))
                        if ok: passed.append(x)
                    item = {"max_fan_width_pct":max_width,"min_6m_compression_pct":min_compression,
                            "min_positive_ema_slopes":min_positive,"require_ema20_positive":require_ema20,
                            "signals":len(records),"pass":len(passed),"blocked":len(records)-len(passed),
                            "by_phase":{},"passed_dates":[x.get("signal_date") for x in passed]}
                    for phase in ("major_bull_candidate","bear_market_rally","unresolved","unclassified"):
                        group = [x for x in records if x.get("retrospective_phase")==phase]
                        if group: item["by_phase"][phase] = {"signals":len(group),
                            "pass":sum(x in passed for x in group),"blocked":len(group)-sum(x in passed for x in group)}
                    grids.append(item)
    cases = [{"date":x.get("signal_date"),"phase":x.get("retrospective_phase"),
              "width_pct":x.get("fan_width_pct"),"compression_vs_6m_high_pct":x.get("fan_width_vs_6m_high_pct"),
              "positive_slope_count":x.get("ema_positive_slope_count"),
              "ema20_slope_pct":(x.get("ema_slopes_3m_pct") or {}).get("20"),
              "monthly_state":x.get("monthly_fan_state")} for x in records]
    return {"version":"1.3.3","signal_count":len(records),"grid":grids,"cases":cases,
            "method":"仅使用信号日期之前最近完整月的扇宽、近6个月压缩幅度、正斜率EMA数量及EMA20斜率；未来信息不参与过滤。",
            "limitations":["联合门槛仅为样本内敏感性实验，不是正式阈值。",
                "同一行情可能包含多个周线信号，事件并非独立样本。",
                "历史阶段标签只用于事后分组，不参与当时信号生成。",
                "缺失特征按不通过处理，不代表永久否决。"],"research_only":True}


def monthly_fan_walk_forward_audit(signal_records, monthly_states, dedup_days=182):
    """Expanding-window, chronological threshold selection with held-out evaluation."""
    from datetime import date as _date
    records = sorted(list(signal_records or []), key=lambda x: x.get("signal_date") or "")
    states = sorted(list(monthly_states or []), key=lambda x: x.get("date") or "")
    state_dates = [_date.fromisoformat(x["date"]) for x in states]
    def outcome(day, horizon):
        d = _date.fromisoformat(day)
        idx = next((i for i, sd in enumerate(state_dates) if sd >= d), None)
        if idx is None or idx + horizon >= len(states):
            return {"status":"pending","return_pct":None,"max_drawdown_pct":None}
        base = float(states[idx]["close"])
        peak = base
        max_dd = 0.0
        for row in states[idx:idx+horizon+1]:
            close = float(row["close"])
            peak = max(peak, close)
            max_dd = min(max_dd, (close/peak-1)*100)
        return {"status":"complete","return_pct":round((float(states[idx+horizon]["close"])/base-1)*100,2),
                "max_drawdown_pct":round(max_dd,2)}
    # Greedy non-overlapping event selection; report multiple windows to expose dependence.
    def dedup(window):
        kept=[]; last=None
        for x in records:
            d=_date.fromisoformat(x["signal_date"])
            if last is None or (d-last).days >= window:
                kept.append(x); last=d
        return kept
    configs=[]
    for width in (8,10,12,15):
        for compression in (20,30,40):
            for positive in (3,5):
                for core20 in (False,True):
                    configs.append({"width":width,"compression":compression,"positive":positive,"core20":core20})
    def passes(x,c):
        slopes=x.get("ema_slopes_3m_pct") or {}
        count=sum(v is not None and float(v)>0 for v in slopes.values())
        core=slopes.get("20")
        return (x.get("fan_width_pct") is not None and float(x["fan_width_pct"])<=c["width"]
            and x.get("fan_width_vs_6m_high_pct") is not None and float(x["fan_width_vs_6m_high_pct"])<=-c["compression"]
            and count>=c["positive"] and (not c["core20"] or (core is not None and float(core)>0)))
    def score(sample,c):
        bull=[x for x in sample if x.get("retrospective_phase")=="major_bull_candidate"]
        rally=[x for x in sample if x.get("retrospective_phase")=="bear_market_rally"]
        if not bull or not rally: return None
        bp=sum(passes(x,c) for x in bull)/len(bull)
        rp=sum(passes(x,c) for x in rally)/len(rally)
        # Preserve major-bull candidates while penalizing bear-rally false passes twice as heavily.
        return round(bp-2.0*rp,6)
    primary=dedup(dedup_days)
    years=sorted({int(x["signal_date"][:4]) for x in primary})
    folds=[]
    for year in years:
        train=[x for x in primary if int(x["signal_date"][:4])<year]
        test=[x for x in primary if int(x["signal_date"][:4])==year]
        candidates=[(score(train,c),c) for c in configs]
        candidates=[x for x in candidates if x[0] is not None]
        if not candidates:
            folds.append({"test_year":year,"train_events":len(train),"test_events":len(test),
                "status":"insufficient_training_classes","selected_config":None,"test":None})
            continue
        # Deterministic tie-break: stricter width/compression/EMA breadth, then EMA20 required.
        best_score=max(x[0] for x in candidates)
        tied=[c for sc,c in candidates if sc==best_score]
        chosen=sorted(tied,key=lambda c:(c["width"],-c["compression"],-c["positive"],not c["core20"]))[0]
        evaluated=[]
        for x in test:
            evaluated.append({"date":x["signal_date"],"phase":x.get("retrospective_phase"),
                "pass":passes(x,chosen),"features":{"width":x.get("fan_width_pct"),
                "compression":x.get("fan_width_vs_6m_high_pct"),
                "positive_ema_count":x.get("ema_positive_slope_count"),
                "ema20_slope":(x.get("ema_slopes_3m_pct") or {}).get("20")},
                "forward_6m":outcome(x["signal_date"],6),"forward_12m":outcome(x["signal_date"],12)})
        folds.append({"test_year":year,"train_events":len(train),"test_events":len(test),
            "status":"evaluated","selected_config":chosen,"train_score":best_score,"test":evaluated})
    # Fixed candidate benchmarks are reported alongside genuinely held-out folds.
    benchmark={"width":10,"compression":30,"positive":5,"core20":True}
    benchmarks=[]
    for window in (91,182,273):
        sample=dedup(window)
        phases={}
        for phase in ("major_bull_candidate","bear_market_rally","unclassified"):
            group=[x for x in sample if x.get("retrospective_phase")==phase]
            phases[phase]={"events":len(group),"pass":sum(passes(x,benchmark) for x in group),
                "blocked":len(group)-sum(passes(x,benchmark) for x in group)}
        benchmarks.append({"dedup_days":window,"events":len(sample),"phases":phases,
            "events_detail":[{"date":x["signal_date"],"phase":x.get("retrospective_phase"),
                "pass":passes(x,benchmark),"forward_6m":outcome(x["signal_date"],6),
                "forward_12m":outcome(x["signal_date"],12)} for x in sample]})
    evaluated=[x for x in folds if x["status"]=="evaluated"]
    heldout=[z for f in evaluated for z in (f.get("test") or [])]
    return {"version":"1.3.4","method":"扩展窗口滚动验收：每个测试年份只使用更早年份的事件选择阈值；训练样本必须同时包含大级别上涨候选和熊市反弹。标签仅用于历史训练/事后评估，不参与实时信号生成。事件按91/182/273天去重敏感性报告；未来6/12个月收益只用于事后评价，未满期标记pending。",
        "raw_signal_count":len(records),"dedup_182d_event_count":len(primary),
        "dedup_sensitivity":benchmarks,"walk_forward_folds":folds,
        "evaluated_fold_count":len(evaluated),"insufficient_fold_count":len(folds)-len(evaluated),
        "heldout_event_count":len(heldout),
        "heldout_phase_summary":{phase:{"events":sum(x.get("phase")==phase for x in heldout),
            "passed":sum(x.get("phase")==phase and x["pass"] for x in heldout),
            "blocked":sum(x.get("phase")==phase and not x["pass"] for x in heldout)}
            for phase in ("major_bull_candidate","bear_market_rally","unclassified")},
        "limitations":["样本量很小，逐年测试折数有限；不构成准确率或概率。",
            "若训练期没有同时出现两类历史标签，该测试年份不进行阈值拟合。",
            "贪心去重依赖信号日期顺序；不同去重窗口结果必须并列查看。",
            "前瞻收益以月末收盘为基准，未计交易成本、滑点和分红。",
            "研究版，不连接策略A、正式六阶段或仓位输出。"],"research_only":True}


def monthly_fan_three_path_stress_audit(monthly_states, weekly_confirmations, weekly_signals=None, as_of_date=None):
    """Joint stress audit for pathway overlap, combined events and weekly confirmation linkage."""
    from datetime import date as _date
    from statistics import median as _median

    path_keys = ("v_shape_recovery", "slow_base_formation", "bull_continuation")
    episodes = {key: [] for key in path_keys}
    for key in path_keys:
        current = None
        for row in monthly_states:
            state = (row.get("paths") or {}).get(key) or {}
            active = state.get("status") in ("candidate", "confirmed")
            if active:
                if current is None:
                    current = {"path": key, "start_date": row["date"], "end_date": row["date"],
                               "months": 0, "confirmed_months": 0, "max_streak_months": 0}
                current["end_date"] = row["date"]
                current["months"] += 1
                current["confirmed_months"] += int(state.get("status") == "confirmed")
                current["max_streak_months"] = max(current["max_streak_months"],
                                                     int(state.get("streak_months") or 0))
            elif current is not None:
                episodes[key].append(current)
                current = None
        if current is not None:
            episodes[key].append(current)

    confirmations = sorted({x["date"] for x in (weekly_confirmations or []) if x.get("date")})
    confirmation_links = []
    linked_by_path = {key: {} for key in path_keys}
    for day in confirmations:
        d = _date.fromisoformat(day)
        context_date = next((x.get("monthly_context_date") for x in (weekly_confirmations or [])
                             if x.get("date") == day and x.get("monthly_context_date")), day)
        context_d = _date.fromisoformat(context_date)
        per_path = {}
        for key in path_keys:
            if key == "bull_continuation":
                per_path[key] = {"matched": False, "not_applicable": "non_bottom_path",
                                 "lead_days": None, "episode_start": None}
                continue
            eligible = [ep for ep in episodes[key]
                        if ep["start_date"] <= context_date and
                        (context_d - _date.fromisoformat(ep["end_date"])).days <= 365]
            eligible.sort(key=lambda ep: ep["start_date"])
            ep = eligible[-1] if eligible else None
            if ep is None:
                per_path[key] = {"matched": False, "lead_days": None, "episode_start": None}
            else:
                lead = (d - _date.fromisoformat(ep["start_date"])).days
                prior_link = linked_by_path[key].get(ep["start_date"])
                if prior_link:
                    per_path[key] = {"matched": False, "duplicate_confirmation": True,
                                     "first_confirmation_date": prior_link["confirmation_date"],
                                     "lead_days": None, "episode_start": ep["start_date"]}
                else:
                    linked_by_path[key][ep["start_date"]] = {"confirmation_date": day, "lead_days": lead}
                    per_path[key] = {"matched": True, "lead_days": lead, "episode_start": ep["start_date"]}
        confirmation_links.append({"confirmation_date": day, "paths": per_path})

    as_of = _date.fromisoformat(as_of_date) if as_of_date else (
        _date.fromisoformat(monthly_states[-1]["date"]) if monthly_states else _date.today())
    path_summary = {}
    flat_episodes = []
    for key in path_keys:
        rows = []
        for ep in episodes[key]:
            link = linked_by_path[key].get(ep["start_date"])
            age = (as_of - _date.fromisoformat(ep["end_date"])).days
            outcome = ("not_applicable_non_bottom_path" if key == "bull_continuation" else
                       "linked_to_strict_weekly_confirmation" if link else
                       "pending_52w" if age < 365 else "no_weekly_confirmation_within_52w")
            item = {**ep, "confirmation_date": link["confirmation_date"] if link else None,
                    "lead_days": link["lead_days"] if link else None,
                    "followup_status": outcome}
            rows.append(item)
            flat_episodes.append(item)
        path_summary[key] = {
            "episodes": len(rows),
            "linked_to_weekly_confirmation": sum(x["confirmation_date"] is not None for x in rows),
            "pending_52w": sum(x["followup_status"] == "pending_52w" for x in rows),
            "no_confirmation_within_52w": sum(x["followup_status"] == "no_weekly_confirmation_within_52w" for x in rows),
            "not_applicable_non_bottom_path": sum(x["followup_status"] == "not_applicable_non_bottom_path" for x in rows),
            "median_lead_days": (_median([x["lead_days"] for x in rows if x["lead_days"] is not None])
                                 if any(x["lead_days"] is not None for x in rows) else None),
            "events": rows
        }

    pair_overlap = {}
    for i, left in enumerate(path_keys):
        for right in path_keys[i+1:]:
            overlaps = []
            for a in episodes[left]:
                for b in episodes[right]:
                    start = max(a["start_date"], b["start_date"])
                    end = min(a["end_date"], b["end_date"])
                    if start <= end:
                        overlaps.append({"start_date": start, "end_date": end,
                                         "left_episode_start": a["start_date"],
                                         "right_episode_start": b["start_date"]})
            pair_overlap[left + "__" + right] = {"overlap_count": len(overlaps), "events": overlaps}

    monthly_concurrency = {"0": 0, "1": 0, "2": 0, "3": 0}
    path_month_exclusivity = {key: {"total_active_months": 0, "exclusive_months": 0,
                                   "shared_months": 0} for key in path_keys}
    combined = []
    active_current = None
    for row in monthly_states:
        active = [key for key in path_keys
                  if (row.get("paths", {}).get(key, {}).get("status") in ("candidate", "confirmed"))]
        monthly_concurrency[str(len(active))] += 1
        for key in active:
            path_month_exclusivity[key]["total_active_months"] += 1
            if len(active) == 1:
                path_month_exclusivity[key]["exclusive_months"] += 1
            else:
                path_month_exclusivity[key]["shared_months"] += 1
        if active:
            if active_current is None:
                active_current = {"start_date": row["date"], "end_date": row["date"],
                                  "months": 0, "paths_seen": set(), "max_concurrent_paths": 0}
            active_current["end_date"] = row["date"]
            active_current["months"] += 1
            active_current["paths_seen"].update(active)
            active_current["max_concurrent_paths"] = max(active_current["max_concurrent_paths"], len(active))
        elif active_current is not None:
            active_current["paths_seen"] = sorted(active_current["paths_seen"])
            combined.append(active_current)
            active_current = None
    if active_current is not None:
        active_current["paths_seen"] = sorted(active_current["paths_seen"])
        combined.append(active_current)

    joint_signals = []
    missed_major_bull = {key: 0 for key in path_keys}
    for signal in weekly_signals or []:
        active = [key for key in path_keys
                  if signal.get("path_status", {}).get(key) in ("candidate", "confirmed")]
        joint_signals.append({"date": signal["date"], "phase": signal.get("phase", "unclassified"),
                              "active_path_count": len(active), "active_paths": active})
        if signal.get("phase") == "major_bull_candidate":
            for key in path_keys:
                if key not in active:
                    missed_major_bull[key] += 1

    return {
        "path_episode_summary": path_summary,
        "pairwise_overlap": pair_overlap,
        "monthly_concurrency": monthly_concurrency,
        "path_month_exclusivity": path_month_exclusivity,
        "combined_union_events": combined,
        "combined_union_event_count": len(combined),
        "weekly_confirmation_linkage": confirmation_links,
        "weekly_signal_joint_distribution": {
            "signal_count": len(joint_signals),
            "by_active_path_count": {str(n): sum(x["active_path_count"] == n for x in joint_signals)
                                     for n in range(4)},
            "events": joint_signals
        },
        "major_bull_candidate_not_flagged_by_path": missed_major_bull,
        "as_of_date": as_of.isoformat(),
        "method": "路径候选/连续确认的连续月区间构成路径事件；区间相交计为路径重叠；三路径任一激活构成联合事件；V形/慢底匹配严格周线确认，多头延续不作为底部路径，不参与确认链接；未满52周观察期的底部路径事件保留pending。"
    }






def monthly_fan_path_structure_differential_audit(monthly_features, enriched_states, analysis_start="2013-01-01"):
    """Describe pre-trigger structural fingerprints of V and slow-base candidates."""
    from statistics import median as _median

    feature_by_date = {x["date"]: x for x in (monthly_features or [])}
    state_by_date = {x["date"]: x for x in (enriched_states or [])}
    onset_rows = {"v_shape_recovery": [], "slow_base_formation": []}
    seen = {key: set() for key in onset_rows}
    for row in enriched_states or []:
        if row["date"] < analysis_start:
            continue
        for key in onset_rows:
            path = (row.get("paths") or {}).get(key) or {}
            start = path.get("candidate_start_date")
            if not start or start in seen[key] or start != row["date"]:
                continue
            seen[key].add(start)
            idx = next((i for i, x in enumerate(monthly_features or []) if x["date"] == start), None)
            if idx is None:
                continue
            current = monthly_features[idx]
            prior6 = list((monthly_features or [])[max(0, idx - 6):idx])
            prior12 = list((monthly_features or [])[max(0, idx - 12):idx])
            widths = [x.get("fan_width_pct") for x in prior6 if x.get("fan_width_pct") is not None]
            max_prior_width = max(widths) if widths else None
            prior_states6 = [x.get("state") for x in prior6]
            prior_states12 = [x.get("state") for x in prior12]
            slopes = current.get("ema_slopes_3m_pct") or {}
            onset_rows[key].append({
                "date": start,
                "close": current.get("close"),
                "state": current.get("state"),
                "bear_order": current.get("bear_order"),
                "bull_order": current.get("bull_order"),
                "fan_width_pct": current.get("fan_width_pct"),
                "fan_width_vs_6m_high_pct": current.get("fan_width_vs_6m_high_pct"),
                "prior_6m_width_compression_pct": (
                    round((current["fan_width_pct"] / max_prior_width - 1) * 100, 2)
                    if max_prior_width and current.get("fan_width_pct") is not None else None),
                "contraction_streak_months": current.get("fan_contraction_streak_months"),
                "expansion_streak_months": current.get("fan_expansion_streak_months"),
                "fan_width_change_3m_pct_point": current.get("fan_width_change_3m_pct_point"),
                "fan_convergence_1m_pct": current.get("fan_convergence_1m_pct"),
                "positive_slope_count": current.get("ema_positive_slope_count"),
                "negative_slope_count": current.get("ema_negative_slope_count"),
                "ema3_slope_3m_pct": slopes.get("3"),
                "ema5_slope_3m_pct": slopes.get("5"),
                "ema8_slope_3m_pct": slopes.get("8"),
                "ema10_slope_3m_pct": slopes.get("10"),
                "ema20_slope_3m_pct": slopes.get("20"),
                "ema50_slope_3m_pct": current.get("ema50_slope_3m_pct"),
                "price_vs_ema50_pct": current.get("price_vs_ema50_pct"),
                "prior_6m_bear_expansion_months": sum(x == "bear_fan_divergence" for x in prior_states6),
                "prior_6m_bear_contraction_months": sum(x == "bear_fan_contraction" for x in prior_states6),
                "prior_6m_compression_months": sum(x == "fan_compression" for x in prior_states6),
                "prior_12m_bear_expansion_months": sum(x == "bear_fan_divergence" for x in prior_states12),
                "prior_12m_bear_contraction_months": sum(x == "bear_fan_contraction" for x in prior_states12),
                "prior_12m_compression_months": sum(x == "fan_compression" for x in prior_states12),
            })

    def summarize(rows):
        keys = (
            "fan_width_pct", "fan_width_vs_6m_high_pct", "prior_6m_width_compression_pct",
            "contraction_streak_months", "expansion_streak_months",
            "fan_width_change_3m_pct_point", "fan_convergence_1m_pct",
            "positive_slope_count", "negative_slope_count",
            "ema3_slope_3m_pct", "ema5_slope_3m_pct", "ema8_slope_3m_pct",
            "ema10_slope_3m_pct", "ema20_slope_3m_pct",
            "prior_6m_bear_expansion_months", "prior_6m_bear_contraction_months",
            "prior_6m_compression_months", "prior_12m_bear_expansion_months",
            "prior_12m_bear_contraction_months", "prior_12m_compression_months",
        )
        result = {"n": len(rows), "dates": [x["date"] for x in rows]}
        for key in keys:
            values = [x[key] for x in rows if x.get(key) is not None]
            result[key] = {
                "median": round(_median(values), 3) if values else None,
                "min": round(min(values), 3) if values else None,
                "max": round(max(values), 3) if values else None,
                "available": len(values),
            }
        result["bear_order_count"] = sum(x.get("bear_order") is True for x in rows)
        result["bull_order_count"] = sum(x.get("bull_order") is True for x in rows)
        return result

    v_dates = {x["date"] for x in onset_rows["v_shape_recovery"]}
    slow_dates = {x["date"] for x in onset_rows["slow_base_formation"]}
    overlap_dates = sorted(v_dates & slow_dates)
    v_exclusive = [x for x in onset_rows["v_shape_recovery"] if x["date"] not in slow_dates]
    slow_exclusive = [x for x in onset_rows["slow_base_formation"] if x["date"] not in v_dates]
    return {
        "version": "1.3.8",
        "research_only": True,
        "analysis_start": analysis_start,
        "candidate_onset_counts": {
            "v_shape_recovery": len(onset_rows["v_shape_recovery"]),
            "slow_base_formation": len(onset_rows["slow_base_formation"]),
            "same_month_overlap": len(overlap_dates),
            "v_only_onsets": len(v_exclusive),
            "slow_only_onsets": len(slow_exclusive),
        },
        "groups": {
            "v_shape_all": summarize(onset_rows["v_shape_recovery"]),
            "slow_base_all": summarize(onset_rows["slow_base_formation"]),
            "v_shape_exclusive": summarize(v_exclusive),
            "slow_base_exclusive": summarize(slow_exclusive),
            "same_month_overlap": summarize([
                x for x in onset_rows["v_shape_recovery"] if x["date"] in overlap_dates
            ]),
        },
        "candidate_onsets": {
            "v_shape_recovery": onset_rows["v_shape_recovery"],
            "slow_base_formation": onset_rows["slow_base_formation"],
        },
        "interpretation": [
            "比较对象是实时路径首次进入candidate的月份及其之前已完成月份，不使用未来月份。",
            "前置6/12个月统计仅作描述性结构指纹，不是经过校准的判别器。",
            "同月双路径触发样本不构成两份独立证据；独占样本极少时不推导普适阈值。",
            "EMA50斜率与价格偏离仅展示，不作为慢底硬门槛。",
        ],
    }


def monthly_fan_path_attribution_audit(monthly_path_states, weekly_confirmations=None, analysis_start="2013-01-01"):
    """Causal, mutually exclusive attribution of bottom-path episodes (research-only).

    Raw path statuses remain untouched. A month is labelled from that month's
    completed data only. An event is mixed only when V and slow-base are active
    in the same month; sequential, non-overlapping activations are left
    unclassified rather than forced into a false exclusive bucket.
    """
    from datetime import date as _date

    rows = list(monthly_path_states or [])
    monthly = []
    for i, row in enumerate(rows):
        paths = row.get("paths") or {}
        v = (paths.get("v_shape_recovery") or {}).get("status") in ("candidate", "confirmed")
        slow = (paths.get("slow_base_formation") or {}).get("status") in ("candidate", "confirmed")
        cont_status = (paths.get("bull_continuation") or {}).get("status", "inactive")
        cont = cont_status in ("watch", "candidate", "confirmed")
        trailing = rows[max(0, i - 11):i + 1]
        prior_bear_expansion = sum(
            1 for x in trailing[:-1]
            if x.get("monthly_state") == "bear_fan_expansion"
        )
        if v and slow:
            attribution = "mixed_v_and_slow_recovery"
        elif v:
            attribution = "fast_v_recovery_exclusive"
        elif slow:
            attribution = "slow_base_recovery_exclusive"
        elif cont:
            attribution = "bull_continuation_context"
        else:
            attribution = "unclassified_transition"
        monthly.append({
            "date": row["date"], "v_active": v, "slow_active": slow,
            "continuation_context": cont, "attribution": attribution,
            "prior_11m_bear_expansion_months": prior_bear_expansion,
            "raw_v_status": (paths.get("v_shape_recovery") or {}).get("status", "inactive"),
            "raw_slow_status": (paths.get("slow_base_formation") or {}).get("status", "inactive"),
            "raw_continuation_status": cont_status,
        })

    # Earlier rows warm up EMA calculations but are excluded from the research event window.
    included_months = [x for x in monthly if not analysis_start or x["date"] >= analysis_start]

    # Build one event for each contiguous union of bottom-path activations.
    events = []
    active = None
    for month in included_months:
        bottom_active = month["v_active"] or month["slow_active"]
        if bottom_active:
            if active is None:
                active = {
                    "start_date": month["date"], "end_date": month["date"],
                    "months": 0, "v_months": 0, "slow_months": 0,
                    "simultaneous_months": 0, "attribution": None,
                    "raw_path_months": [],
                }
            active["end_date"] = month["date"]
            active["months"] += 1
            active["v_months"] += int(month["v_active"])
            active["slow_months"] += int(month["slow_active"])
            active["simultaneous_months"] += int(month["v_active"] and month["slow_active"])
            active["raw_path_months"].append(month["date"])
        elif active is not None:
            events.append(active)
            active = None
    if active is not None:
        events.append(active)

    for event in events:
        if event["simultaneous_months"]:
            event["attribution"] = "mixed_v_and_slow_recovery"
        elif event["v_months"] and not event["slow_months"]:
            event["attribution"] = "fast_v_recovery_exclusive"
        elif event["slow_months"] and not event["v_months"]:
            event["attribution"] = "slow_base_recovery_exclusive"
        else:
            event["attribution"] = "unclassified_transition"
        event["event_id"] = event["start_date"]
        event["weekly_confirmation"] = None
        event["confirmation_lead_days"] = None
        event["confirmation_status"] = "pending"

    confirmations = sorted(
        [x for x in (weekly_confirmations or []) if x.get("date")],
        key=lambda x: x["date"]
    )
    linked_events = set()
    for confirmation in confirmations:
        context_date = confirmation.get("monthly_context_date") or confirmation["date"]
        eligible = [
            (i, event) for i, event in enumerate(events)
            if event["start_date"] <= context_date
            and (_date.fromisoformat(context_date) - _date.fromisoformat(event["end_date"])).days <= 365
        ]
        if not eligible:
            continue
        idx, event = eligible[-1]
        if idx in linked_events:
            continue
        linked_events.add(idx)
        event["weekly_confirmation"] = confirmation["date"]
        event["confirmation_lead_days"] = (
            _date.fromisoformat(confirmation["date"]) -
            _date.fromisoformat(event["start_date"])
        ).days
        event["confirmation_status"] = "linked"

    counts = {}
    for key in (
        "fast_v_recovery_exclusive", "slow_base_recovery_exclusive",
        "mixed_v_and_slow_recovery", "unclassified_transition"
    ):
        group = [x for x in events if x["attribution"] == key]
        counts[key] = {
            "events": len(group),
            "linked_to_weekly_confirmation": sum(x["confirmation_status"] == "linked" for x in group),
            "pending_confirmation": sum(x["confirmation_status"] == "pending" for x in group),
            "median_lead_days": (
                sorted(x["confirmation_lead_days"] for x in group
                       if x["confirmation_lead_days"] is not None)[
                    len([x for x in group if x["confirmation_lead_days"] is not None]) // 2
                ] if any(x["confirmation_lead_days"] is not None for x in group) else None
            ),
        }

    dedup_sensitivity = []
    for window in (91, 182, 273):
        kept = []
        last = None
        for event in events:
            day = _date.fromisoformat(event["start_date"])
            if last is None or (day - last).days >= window:
                kept.append(event)
                last = day
        dedup_sensitivity.append({
            "dedup_days": window, "events": len(kept),
            "by_attribution": {
                key: sum(x["attribution"] == key for x in kept)
                for key in counts
            },
        })

    return {
        "version": "1.3.7",
        "research_only": True,
        "analysis_start": analysis_start,
        "monthly_attribution": monthly,
        "events": events,
        "event_count": len(events),
        "attribution_counts": counts,
        "dedup_sensitivity": dedup_sensitivity,
        "raw_path_activation_matrix": {
            "v_only_months": sum(x["v_active"] and not x["slow_active"] for x in included_months),
            "slow_only_months": sum(x["slow_active"] and not x["v_active"] for x in included_months),
            "simultaneous_v_slow_months": sum(x["v_active"] and x["slow_active"] for x in included_months),
            "continuation_context_months": sum(x["continuation_context"] for x in included_months),
        },
        "method": "保留原始路径激活；每个完整月仅按当月及此前数据归属。V形与慢底同月激活才归为混合；单一路径激活归为独占；同一事件内先后切换但从未同月重叠则归为未分类，避免强行归属。多头延续只作背景。事件按底部路径激活并集连续区间合并，周线严格确认只链接一次。",
        "limitations": [
            "事件归属是研究性分类层，不改变原始路径状态、严格周线确认或正式周期规则。",
            "混合分类要求同月同时激活；相邻月份先后切换不被误当成独立双重证据。",
            "关联周线确认只表示时间上的因果先后匹配，不代表确认后上涨成功率或概率。",
            "去重窗口改变事件数量；小样本下不得将计数解释为准确率。",
            "不使用历史事后周期标签参与实时归属，不使用未来数据。",
        ],
    }



def monthly_fan_v_shape_background_audit(monthly_features, path_states, analysis_start="2013-01-01"):
    """Classify V-path candidate onsets by their pre-onset market regime."""
    rows = list(path_states or [])
    dates = [x["date"] for x in monthly_features or []]
    feature_by_date = {x["date"]: x for x in (monthly_features or [])}
    onset_dates, seen = [], set()
    for row in rows:
        path = (row.get("paths") or {}).get("v_shape_recovery") or {}
        start = path.get("candidate_start_date")
        if row["date"] >= analysis_start and start == row["date"] and start not in seen:
            seen.add(start)
            onset_dates.append(start)

    cases = []
    for day in onset_dates:
        idx = next((i for i, d in enumerate(dates) if d == day), None)
        if idx is None:
            continue
        current = feature_by_date[day]
        p6, p12 = list(monthly_features[max(0,idx-6):idx]), list(monthly_features[max(0,idx-12):idx])
        def count(group, fn): return sum(bool(fn(x)) for x in group)
        def below50(x):
            v=x.get("price_vs_ema50_pct")
            return v is not None and float(v)<0
        def bear_order(x): return x.get("bear_order") is True
        def bull_order(x): return x.get("bull_order") is True
        def neg_breadth(x): return int(x.get("ema_negative_slope_count") or 0)>=4
        def bear_state(x): return x.get("state") in ("bear_fan_divergence","bear_fan_contraction","bear_fan_flat")
        m={
          "prior_6m_bear_expansion":count(p6,lambda x:x.get("state")=="bear_fan_divergence"),
          "prior_12m_bear_expansion":count(p12,lambda x:x.get("state")=="bear_fan_divergence"),
          "prior_6m_bear_contraction":count(p6,lambda x:x.get("state")=="bear_fan_contraction"),
          "prior_12m_bear_contraction":count(p12,lambda x:x.get("state")=="bear_fan_contraction"),
          "prior_6m_bear_order":count(p6,bear_order),"prior_12m_bear_order":count(p12,bear_order),
          "prior_6m_negative_breadth":count(p6,neg_breadth),"prior_12m_negative_breadth":count(p12,neg_breadth),
          "prior_6m_below_ema50":count(p6,below50),"prior_12m_below_ema50":count(p12,below50),
          "prior_6m_bear_state":count(p6,bear_state),"prior_12m_bear_state":count(p12,bear_state),
          "prior_6m_bull_order":count(p6,bull_order),"prior_12m_bull_order":count(p12,bull_order),
          "candidate_month_price_vs_ema50_pct":current.get("price_vs_ema50_pct"),
          "candidate_month_ema50_slope_3m_pct":current.get("ema50_slope_3m_pct"),
          "candidate_month_bull_order":current.get("bull_order"),
          "candidate_month_positive_slope_count":current.get("ema_positive_slope_count"),
          "candidate_month_negative_slope_count":current.get("ema_negative_slope_count")}
        bear=(m["prior_12m_bear_state"]>=2 or m["prior_12m_bear_order"]>=3 or
              (m["prior_12m_below_ema50"]>=4 and m["prior_12m_negative_breadth"]>=3))
        bull=(m["prior_6m_bull_order"]>=3 and m["prior_6m_bear_state"]==0 and
              m["prior_6m_bear_order"]==0 and
              (m["candidate_month_bull_order"] is True or
               (m["candidate_month_positive_slope_count"] is not None and
                m["candidate_month_positive_slope_count"]>=5)))
        label="bear_market_v_recovery" if bear else "bull_trend_pullback_reacceleration" if bull else "unclassified_v_shape"
        cases.append({"date":day,"background_type":label,"bear_evidence":bool(bear),
                      "bull_context_evidence":bool(bull),"metrics":m})

    sensitivity=[]
    for state_min in (1,2,3):
      for order_min in (2,3,4):
       for below_min in (3,4,6):
        b=sum(x["metrics"]["prior_12m_bear_state"]>=state_min or
              x["metrics"]["prior_12m_bear_order"]>=order_min or
              (x["metrics"]["prior_12m_below_ema50"]>=below_min and
               x["metrics"]["prior_12m_negative_breadth"]>=3) for x in cases)
        bull_n=sum(x["background_type"]=="bull_trend_pullback_reacceleration" for x in cases)
        sensitivity.append({"bear_state_months_min":state_min,"bear_order_months_min":order_min,
          "below_ema50_months_min":below_min,"bear_background_cases":b,
          "bull_context_cases":bull_n,"unclassified_cases":len(cases)-b-bull_n})
    keys=("bear_market_v_recovery","bull_trend_pullback_reacceleration","unclassified_v_shape")
    return {"version":"1.3.9","research_only":True,"candidate_count":len(cases),
      "background_counts":{k:sum(x["background_type"]==k for x in cases) for k in keys},
      "cases":cases,"sensitivity":sensitivity,
      "method":"每个V形candidate启动月仅读取此前6/12个已完成自然月；综合空头扇状态、bear_order、负斜率EMA广度、价格低于EMA50持续月数，并识别既有多头排列背景；EMA50历史不足时不把缺失值当作否定证据。组合仅作分类稳定性诊断，不选定正式门槛。",
      "limitations":["前置窗口不包含候选启动月；不使用未来月线或事后周期标签。",
        "背景标签仅解释熊市恢复、牛市内部回调或未分类结构，不改变V形原始路径状态。",
        "小样本敏感性组合不构成准确率、成功率或概率，不冻结任何过滤阈值。",
        "研究结果不接入策略A、正式六阶段、仓位阈值或cron。"]}



def monthly_fan_joint_error_audit(monthly_path_states, weekly_signals, historical_cycles,
                                   weekly_confirmations=None, analysis_start="2013-01-01"):
    """Joint false-alarm / missed-window audit for V, slow-base and continuation paths.

    Path triggers are generated causally. Retrospective cycle labels are attached
    only afterward for descriptive outcome grouping and never feed path states.
    """
    from datetime import date as _date
    cycles = [x for x in (historical_cycles or {}).get("cycles", [])
              if x.get("start_trough_date") and x.get("peak_date")]
    cycles.sort(key=lambda x: x["start_trough_date"])

    def phase_at(day):
        matches = [x for x in cycles if x["start_trough_date"] <= day <= x["peak_date"]]
        if not matches:
            aftermath = [x for x in cycles if x.get("cycle_type") == "bear_market_rally"
                         and x.get("peak_date") and x["peak_date"] < day
                         and any(t >= day for t in (x.get("end_trough_dates") or []))]
            aftermath.sort(key=lambda x: (min((t for t in (x.get("end_trough_dates") or [])
                if t >= day), default="9999-12-31"), -(x.get("threshold_support_count") or 0)))
            if aftermath:
                return "bear_market_rally"
        matches.sort(key=lambda x: (0 if x.get("cycle_type") in
            ("major_bull_candidate", "bear_market_rally") else 1,
            -(x.get("threshold_support_count") or 0)))
        return matches[0].get("cycle_type", "unresolved") if matches else "unresolved"

    path_keys = ("v_shape_recovery", "slow_base_formation", "bull_continuation")
    labels = {
        "major_bull_candidate": "事后大级别上涨候选区间",
        "bear_market_rally": "事后熊市反弹区间",
        "unresolved": "事后周期未分类"
    }
    onset_by_path = {k: [] for k in path_keys}
    seen = {k: set() for k in path_keys}
    for row in monthly_path_states or []:
        if row["date"] < analysis_start:
            continue
        for key in path_keys:
            path = (row.get("paths") or {}).get(key) or {}
            start = path.get("candidate_start_date")
            if start and start == row["date"] and start not in seen[key]:
                seen[key].add(start)
                onset_by_path[key].append({
                    "date": start, "phase": phase_at(start),
                    "status": path.get("status"),
                    "other_paths": {other: (row.get("paths") or {}).get(other, {}).get("status", "inactive")
                                    for other in path_keys if other != key}
                })

    per_path = {}
    for key, items in onset_by_path.items():
        counts = {phase: sum(x["phase"] == phase for x in items)
                  for phase in ("major_bull_candidate", "bear_market_rally", "unresolved")}
        per_path[key] = {
            "candidate_onsets": len(items), "by_retrospective_phase": counts,
            "cases": [{**x, "phase_label": labels.get(x["phase"], x["phase"])} for x in items]
        }

    bottom_onsets = sorted(set(x["date"] for k in ("v_shape_recovery", "slow_base_formation")
                               for x in onset_by_path[k]))
    bull_cycles = [x for x in cycles if x.get("cycle_type") == "major_bull_candidate"]
    trough_coverage = []
    for cyc in bull_cycles:
        trough = cyc["start_trough_date"]
        row = {"cycle_start_trough": trough, "cycle_peak": cyc["peak_date"]}
        for months in (3, 6, 12):
            limit = (_date.fromisoformat(trough).toordinal() + int(months * 30.4375))
            matched = [d for d in bottom_onsets
                       if trough <= d and _date.fromisoformat(d).toordinal() <= limit]
            row[f"bottom_path_onset_within_{months}m"] = bool(matched)
            row[f"matched_onsets_within_{months}m"] = matched
        trough_coverage.append(row)

    signal_rows = []
    for signal in weekly_signals or []:
        if signal.get("date", "") < analysis_start:
            continue
        statuses = signal.get("path_status") or {}
        active_bottom = [k for k in ("v_shape_recovery", "slow_base_formation")
                         if statuses.get(k) in ("candidate", "confirmed")]
        signal_rows.append({
            "date": signal["date"], "phase": signal.get("phase", "unresolved"),
            "monthly_context_date": signal.get("monthly_context_date"),
            "bottom_paths_active": active_bottom,
            "bottom_path_coverage": bool(active_bottom),
            "continuation_active": statuses.get("bull_continuation") in ("watch", "candidate", "confirmed")
        })
    signal_summary = {}
    for phase in ("major_bull_candidate", "bear_market_rally", "unclassified"):
        group = [x for x in signal_rows if x["phase"] == phase]
        signal_summary[phase] = {
            "weekly_signals": len(group),
            "covered_by_any_bottom_path": sum(x["bottom_path_coverage"] for x in group),
            "not_covered_by_bottom_paths": sum(not x["bottom_path_coverage"] for x in group),
            "continuation_active": sum(x["continuation_active"] for x in group)
        }

    return {
        "version": "1.4.0", "research_only": True,
        "path_candidate_onset_audit": per_path,
        "bottom_path_union_candidate_onsets": len(bottom_onsets),
        "major_bull_trough_coverage": {
            "cycle_count": len(trough_coverage), "cycles": trough_coverage,
            "within_3m": sum(x["bottom_path_onset_within_3m"] for x in trough_coverage),
            "within_6m": sum(x["bottom_path_onset_within_6m"] for x in trough_coverage),
            "within_12m": sum(x["bottom_path_onset_within_12m"] for x in trough_coverage)
        },
        "weekly_signal_bottom_path_coverage": {
            "total_signals": len(signal_rows), "by_retrospective_phase": signal_summary, "events": signal_rows,
            "uncovered_major_bull_signals": signal_summary.get("major_bull_candidate", {}).get("not_covered_by_bottom_paths", 0)
        },
        "method": "先独立生成每条月线候选启动日期，再事后附加多数阈值周期标签；候选落入熊市反弹区间作为潜在误报压力，落入未分类区间保持未知。以事后大级别上涨候选谷底为参照，统计3/6/12个月内是否出现V形或慢底候选；另统计因果周线bull_watch/bull_confirmed信号当月是否被任一底部路径覆盖。多头延续单列，不算底部覆盖。",
        "limitations": [
            "历史周期标签由事后拐点和阈值共识重建，仅用于结果分组；不参与任何路径触发。",
            "熊市反弹区间候选是潜在误报压力，不等于确定误报；未分类事件不能强行判定。",
            "谷底覆盖窗口是历史事后检验，不代表实时识别时可提前知道谷底日期。",
            "周线信号快照高度相关，数量不是独立样本、准确率或概率。",
            "不据此调整原始路径参数；不接入策略A、正式六阶段、仓位阈值或cron。"
        ]
    }


def monthly_fan_three_path_audit(daily_rows, lifecycle_audit=None, historical_cycles=None):
    """Three independent causal monthly EMA-fan pathways; research-only.

    Path states use only each completed month and its past. Retrospective labels
    are attached only after signal generation for outcome grouping.
    """
    from datetime import date as _date

    months = monthly_ema_fan_states(daily_rows)
    enriched = []
    streaks = {"v_shape": 0, "slow_base": 0, "continuation": 0}
    path_starts = {"v_shape": None, "slow_base": None, "continuation": None}
    slow_watch_age = 0

    def slope(row, period):
        value = (row.get("ema_slopes_3m_pct") or {}).get(str(period))
        return float(value) if value is not None else None

    for i, row in enumerate(months):
        positive = int(row.get("ema_positive_slope_count") or 0)
        negative = int(row.get("ema_negative_slope_count") or 0)
        s3, s5, s8 = slope(row, 3), slope(row, 5), slope(row, 8)
        s10, s20 = slope(row, 10), slope(row, 20)
        ema = row.get("ema") or {}
        close = float(row["close"])
        ema10, ema20 = ema.get("10"), ema.get("20")
        width = row.get("fan_width_pct")
        compression = row.get("fan_width_vs_6m_high_pct")
        contraction = int(row.get("fan_contraction_streak_months") or 0)
        expansion = int(row.get("fan_expansion_streak_months") or 0)

        # Fast V-shaped recovery: no prior compression requirement.
        v_watch = ((s3 is not None and s3 > 0) or (s5 is not None and s5 > 0)) and (
            (s8 is not None and s8 > 0) or (s10 is not None and s10 > 0) or
            (s20 is not None and s20 > 0))
        v_candidate = (positive >= 4 and s20 is not None and 0 < s20 <= 5.0 and
                       ema10 is not None and close > float(ema10))
        if v_candidate and streaks["v_shape"] == 0:
            path_starts["v_shape"] = row["date"]
        elif not v_candidate:
            path_starts["v_shape"] = None
        streaks["v_shape"] = streaks["v_shape"] + 1 if v_candidate else 0
        v_status = "confirmed" if streaks["v_shape"] >= 2 else (
            "candidate" if v_candidate else "watch" if v_watch else "inactive")

        # Slow base: bearish backdrop plus compression/convergence, then broadening
        # positive slopes. EMA50 is deliberately not a gate.
        bear_backdrop = bool(row.get("bear_order") or negative >= 4 or
                             row.get("state") in ("bear_fan_divergence", "bear_fan_contraction", "bear_fan_flat"))
        compression_evidence = (contraction >= 2 or
                                (compression is not None and float(compression) <= -15) or
                                row.get("state") == "fan_compression")
        slow_watch = bear_backdrop and compression_evidence
        if slow_watch:
            slow_watch_age = 1
        elif slow_watch_age:
            slow_watch_age += 1
            if slow_watch_age > 12:
                slow_watch_age = 0
        # The turn may arrive after the fan has already started to widen.
        # Keep the prior compression watch alive for up to 12 completed months.
        slow_candidate = (0 < slow_watch_age <= 12 and positive >= 3 and
                          s20 is not None and 0 < s20 <= 5.0)
        if slow_candidate and streaks["slow_base"] == 0:
            path_starts["slow_base"] = row["date"]
        elif not slow_candidate:
            path_starts["slow_base"] = None
        streaks["slow_base"] = streaks["slow_base"] + 1 if slow_candidate else 0
        slow_status = "confirmed" if streaks["slow_base"] >= 2 else (
            "candidate" if slow_candidate else "watch" if slow_watch else "inactive")

        # Continuation is explicitly not a bottom signal.
        ema50_slope = row.get("ema50_slope_3m_pct")
        ema50_distance = row.get("price_vs_ema50_pct")
        continuation_overextended = (ema50_distance is not None and float(ema50_distance) > 30)
        continuation_candidate = (bool(row.get("bull_order")) and ema20 is not None and
                                  close > float(ema20) and positive >= 5 and expansion >= 2 and
                                  ema50_slope is not None and float(ema50_slope) > 0 and
                                  ema50_distance is not None and float(ema50_distance) <= 30)
        if continuation_candidate and streaks["continuation"] == 0:
            path_starts["continuation"] = row["date"]
        elif not continuation_candidate:
            path_starts["continuation"] = None
        streaks["continuation"] = streaks["continuation"] + 1 if continuation_candidate else 0
        continuation_status = "confirmed" if streaks["continuation"] >= 3 else (
            "candidate" if continuation_candidate else "watch" if
            (bool(row.get("bull_order")) and positive >= 4 and ema20 is not None and close > float(ema20))
            else "inactive")

        enriched.append({
            "date": row["date"], "close": row["close"], "monthly_state": row.get("state"), "fan_width_pct": width,
            "ema_positive_slope_count": positive, "ema_negative_slope_count": negative,
            "ema20_slope_3m_pct": s20, "price_vs_ema50_pct": row.get("price_vs_ema50_pct"),
            "ema50_slope_3m_pct": row.get("ema50_slope_3m_pct"),

            "paths": {
                "v_shape_recovery": {"status": v_status, "watch": bool(v_watch),
                    "candidate": bool(v_candidate), "candidate_start_date": path_starts["v_shape"], "streak_months": streaks["v_shape"],
                    "reason": "短快线转正并观察EMA10/20改善；不要求先压缩；EMA20三月斜率超过5%视为后段反弹暂缓"},
                "slow_base_formation": {"status": slow_status, "watch": bool(slow_watch),
                    "candidate": bool(slow_candidate), "candidate_start_date": path_starts["slow_base"], "streak_months": streaks["slow_base"],
                    "reason": "空头背景+扇收敛/压缩后保留12个月观察窗口；EMA20三月斜率0—5%；EMA50非门槛"},
                "bull_continuation": {"status": continuation_status,
                    "watch": continuation_status in ("watch", "candidate", "confirmed"),
                    "candidate": bool(continuation_candidate), "candidate_start_date": path_starts["continuation"],
                    "overextended": bool(continuation_overextended), "streak_months": streaks["continuation"],
                    "reason": "既有多头排列与扇扩张，EMA50三月斜率为正且价格距EMA50不超过30%；超出则标记过度延伸；不归类为新底部"}
            }
        })

    cycles = (historical_cycles or {}).get("cycles", [])
    def phase_at(day):
        matches = [x for x in cycles if x.get("start_trough_date") and x.get("peak_date")
                   and x["start_trough_date"] <= day <= x["peak_date"]]
        if not matches:
            aftermath = [x for x in cycles if x.get("cycle_type") == "bear_market_rally"
                         and x.get("peak_date") and x["peak_date"] < day
                         and any(t >= day for t in (x.get("end_trough_dates") or []))]
            aftermath.sort(key=lambda x: (min((t for t in (x.get("end_trough_dates") or [])
                if t >= day), default="9999-12-31"), -(x.get("threshold_support_count") or 0)))
            if aftermath:
                return "bear_market_rally"
        matches.sort(key=lambda x: (0 if x.get("cycle_type") in
            ("major_bull_candidate", "bear_market_rally") else 1,
            -(x.get("threshold_support_count") or 0)))
        return matches[0].get("cycle_type", "unclassified") if matches else "unclassified"

    def month_at(day):
        found = None
        for m in enriched:
            if m["date"] <= day:
                found = m
            else:
                break
        return found

    weekly_episodes = ((lifecycle_audit or {}).get("causal_state_machine") or {}).get("episodes", [])
    weekly_signals = []
    for episode in weekly_episodes:
        if episode.get("state") not in ("bull_watch", "bull_confirmed"):
            continue
        day = episode.get("start_date")
        month = month_at(day) if day else None
        if not month:
            continue
        weekly_signals.append({"date": day, "state": episode.get("state"),
            "phase": phase_at(day), "monthly_context_date": month["date"],
            "path_status": {k: v["status"] for k, v in month["paths"].items()}})

    weekly_confirmations = []
    for episode in weekly_episodes:
        if episode.get("state") != "bull_confirmed":
            continue
        day = episode.get("start_date")
        month = month_at(day) if day else None
        if month:
            path_details = {}
            for key, value in month["paths"].items():
                # Only an active candidate/confirmed state is linked to this
                # weekly confirmation; do not carry stale, completed episodes forward.
                start = value.get("candidate_start_date")
                if value["status"] not in ("candidate", "confirmed"):
                    start = None
                path_details[key] = {"status": value["status"], "candidate_start_date": start,
                    "lead_days_to_weekly_confirmation": (
                        (_date.fromisoformat(day) - _date.fromisoformat(start)).days if start else None)}
            weekly_confirmations.append({"date": day, "monthly_context_date": month["date"],
                "phase": phase_at(day), "paths": path_details})

    def dedup(items, window):
        kept, last = [], None
        for item in sorted(items, key=lambda x: x["date"]):
            d = _date.fromisoformat(item["date"])
            if last is None or (d - last).days >= window:
                kept.append(item)
                last = d
        return kept

    sensitivity = []
    for window in (91, 182, 273):
        sample = dedup(weekly_signals, window)
        per_path = {}
        for path_key in ("v_shape_recovery", "slow_base_formation", "bull_continuation"):
            by_phase = {}
            for phase in ("major_bull_candidate", "bear_market_rally", "unclassified"):
                group = [x for x in sample if x["phase"] == phase]
                by_phase[phase] = {"events": len(group),
                    "candidate_or_confirmed": sum(x["path_status"][path_key] in ("candidate", "confirmed") for x in group)}
            per_path[path_key] = by_phase
        sensitivity.append({"dedup_days": window, "events": len(sample), "paths": per_path})

    latest = enriched[-1] if enriched else None
    joint_stress = monthly_fan_three_path_stress_audit(
        enriched, weekly_confirmations, weekly_signals,
        as_of_date=(daily_rows[-1][0].isoformat() if daily_rows else None))
    path_attribution = monthly_fan_path_attribution_audit(enriched, weekly_confirmations, analysis_start="2013-01-01")
    structure_differential = monthly_fan_path_structure_differential_audit(
        months, enriched, analysis_start="2013-01-01")
    v_background = monthly_fan_v_shape_background_audit(
        months, enriched, analysis_start="2013-01-01")
    joint_error = monthly_fan_joint_error_audit(
        enriched, weekly_signals, historical_cycles,
        weekly_confirmations, analysis_start="2013-01-01")
    return {
        "version": "1.4.0", "research_only": True,
        "latest_completed_month": latest["date"] if latest else None,
        "latest_paths": latest["paths"] if latest else {},
        "monthly_path_states": enriched,
        "weekly_signal_count": len(weekly_signals),
        "weekly_signal_path_audit": weekly_signals,
        "strict_weekly_confirmation_path_audit": weekly_confirmations,
        "joint_stress_audit": joint_stress,
        "path_attribution_audit": path_attribution,
        "path_structure_differential_audit": structure_differential,
        "v_shape_background_audit": v_background,
        "joint_error_audit": joint_error,
        "dedup_sensitivity": sensitivity,
        "method": "三条路径分别逐完整自然月因果回放：V形恢复不要求先压缩，但EMA20三月斜率超过5%暂缓为后段反弹；慢速底部要求空头背景与扇收敛/压缩后保留12个月观察窗口，EMA20三月斜率0—5%，不要求EMA50转正；多头延续要求EMA50三月斜率为正、价格距EMA50不超过30%，超出仅标记过度延伸且不认作新底部。共同终点为既有严格周线bull_confirmed，并报告月线候选到周线确认的时间差。历史标签只作事后分组。",
        "limitations": ["状态门槛为研究参数，尚未校准或冻结。", "月线样本和周线信号高度相关；去重窗口会改变事件数。",
            "V形与慢底路径存在共振重叠，不能将同时触发的两条路径重复视为独立证据；V1.3.7新增唯一归属研究层；V1.3.8新增候选触发前结构指纹比较；V1.3.9新增V形候选前置熊市/牛市背景归类审计；V1.4.0新增三路径误报压力与漏报覆盖联合验收。",
            "多头延续不是底部路径，不参与底部确认链接。", "候选/确认状态不等于真实底部或未来上涨概率。",
            "研究模块不连接策略A、正式六阶段、仓位阈值或cron。"]
    }
