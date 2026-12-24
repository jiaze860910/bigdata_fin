"""Causal weekly bottom-formation research; isolated from formal strategy and stage engines."""
from statistics import mean, median


def _sma(values, n):
    return mean(values[-n:]) if len(values) >= n else None



def audit_candidate_episodes(weekly_states, horizons=(13, 26, 52)):
    """对候选特征episode做前瞻周线收益/MFE/MAE审计；不足期限不外推。"""
    results = {}
    for flag in ("downside_exhaustion_candidate", "bottom_base_candidate"):
        episodes, current = [], []
        for row in weekly_states:
            if row[flag]:
                current.append(row)
            elif current:
                episodes.append(current)
                current = []
        if current:
            episodes.append(current)

        events = []
        for episode in episodes:
            start_idx = weekly_states.index(episode[0])
            event = {
                "signal_date": episode[0]["date"],
                "episode_end_date": episode[-1]["date"],
                "episode_weeks": len(episode),
                "signal_close": episode[0]["close"],
                "horizons": []
            }
            for horizon in horizons:
                future = weekly_states[start_idx + 1:start_idx + horizon + 1]
                complete = len(future) == horizon
                if not future:
                    event["horizons"].append({"weeks": horizon, "complete": False,
                                              "observed_weeks": 0, "return_pct": None,
                                              "mfe_pct": None, "mae_pct": None,
                                              "made_lower_close": None})
                    continue
                price = episode[0]["close"]
                event["horizons"].append({
                    "weeks": horizon, "complete": complete, "observed_weeks": len(future),
                    "return_pct": round((future[-1]["close"] / price - 1) * 100, 2) if complete else None,
                    "mfe_pct": round((max(x["close"] for x in future) / price - 1) * 100, 2),
                    "mae_pct": round((min(x["close"] for x in future) / price - 1) * 100, 2),
                    "made_lower_close": min(x["close"] for x in future) < price
                })
            events.append(event)

        summaries = {}
        for horizon in horizons:
            measured = [e["horizons"][list(horizons).index(horizon)]
                        for e in events if e["horizons"][list(horizons).index(horizon)]["complete"]]
            returns = [x["return_pct"] for x in measured]
            summaries[str(horizon)] = {
                "complete_events": len(measured),
                "mean_forward_return_pct": round(mean(returns), 2) if returns else None,
                "median_forward_return_pct": round(median(returns), 2) if returns else None,
                "mean_mfe_pct": round(mean([x["mfe_pct"] for x in measured]), 2) if measured else None,
                "mean_mae_pct": round(mean([x["mae_pct"] for x in measured]), 2) if measured else None,
                "events_making_lower_close": sum(x["made_lower_close"] for x in measured),
                "lower_close_rate_pct": round(mean([100.0 if x["made_lower_close"] else 0.0
                                                    for x in measured]), 2) if measured else None
            }
        results[flag] = {"episode_count": len(events), "events": events,
                         "forward_summary": summaries}
    return {
        "method": "以每个连续候选特征episode的首次出现周为信号周，使用之后完整13/26/52周收盘价计算前瞻收益、MFE、MAE及是否出现更低收盘；不完整期限只记录观察周数，不计入完整样本统计。",
        "candidate_types": results,
        "retrospective_only": True,
        "limitations": [
            "episode首周是研究观察点，不代表可交易买点或底部确认。",
            "同一熊市内多个episode可能高度相关，样本数不等于独立周期数。",
            "前瞻路径为事后评价；不用于生成当时信号。",
            "收益仅用周收盘价，不含盘中路径、交易成本或执行假设。"
        ]
    }



def bottom_formation_experiment(weekly, start_date, drawdown_threshold=0.20,
                                base_hold_weeks=8, base_rebound_pct=0.05,
                                volatility_ratio_threshold=0.85, confirmation_weeks=3):
    if not 0 < drawdown_threshold < 1:
        raise ValueError("drawdown_threshold must be between 0 and 1")
    if base_hold_weeks < 1 or confirmation_weeks < 1:
        raise ValueError("week parameters must be positive")
    if not 0 < base_rebound_pct < 1 or not 0 < volatility_ratio_threshold <= 1:
        raise ValueError("invalid rebound or volatility threshold")

    closes = [float(row[1]) for row in weekly]
    output, events = [], []
    bull_run, previous_stage = 0, None

    def volatility(values):
        if len(values) < 2:
            return None
        avg = mean(values)
        return mean([(value - avg) ** 2 for value in values]) ** 0.5

    for i, (day, close_raw) in enumerate(weekly):
        if day < start_date:
            continue
        close = float(close_raw)
        hist = closes[:i + 1]
        ma20, ma40, ma60 = _sma(hist, 20), _sma(hist, 40), _sma(hist, 60)
        prev20 = _sma(hist[:-4], 20) if len(hist) >= 24 else None
        prev40 = _sma(hist[:-4], 40) if len(hist) >= 44 else None
        high52 = max(hist[-52:]) if len(hist) >= 52 else None
        low26 = min(hist[-26:]) if len(hist) >= 26 else None
        low26_idx = max((j for j in range(max(0, i - 25), i + 1)
                         if low26 is not None and closes[j] == low26), default=None)
        weeks_since_low = i - low26_idx if low26_idx is not None else None
        drawdown = close / high52 - 1 if high52 else None

        ret4 = close / hist[-5] - 1 if len(hist) >= 5 else None
        prev_ret4 = hist[-5] / hist[-9] - 1 if len(hist) >= 9 else None
        decelerating = bool(ret4 is not None and prev_ret4 is not None
                            and prev_ret4 < 0 and ret4 > prev_ret4)

        returns = [hist[j] / hist[j - 1] - 1 for j in range(1, len(hist))]
        recent_vol = volatility(returns[-8:]) if len(returns) >= 8 else None
        prior_vol = volatility(returns[-16:-8]) if len(returns) >= 16 else None
        vol_ratio = recent_vol / prior_vol if recent_vol is not None and prior_vol else None
        compressed = bool(vol_ratio is not None and vol_ratio <= volatility_ratio_threshold)

        deep = bool(drawdown is not None and drawdown <= -drawdown_threshold)
        exhaustion = bool(deep and (decelerating or compressed))
        base = bool(deep and weeks_since_low is not None and weeks_since_low >= base_hold_weeks
                    and low26 is not None and close >= low26 * (1 + base_rebound_pct))
        ma20_rising = bool(ma20 is not None and prev20 is not None and ma20 > prev20)
        reversal_watch = bool(ma20 is not None and close > ma20 and ma20_rising)
        strict_bull = bool(ma20 is not None and ma40 is not None and ma60 is not None
                           and prev20 is not None and prev40 is not None
                           and close > ma20 > ma40 > ma60 and ma20 > prev20 and ma40 > prev40)
        bull_run = bull_run + 1 if strict_bull else 0
        confirmed = bull_run >= confirmation_weeks

        if confirmed:
            stage = "bull_trend_confirmed"
        elif reversal_watch:
            stage = "trend_reversal_watch"
        elif base:
            stage = "bottom_base_candidate"
        elif exhaustion:
            stage = "downside_exhaustion_candidate"
        elif ma20 is not None and ma40 is not None and close < ma20 and ma20 < ma40:
            stage = "bear_trend_continuation"
        else:
            stage = "transition_unresolved"

        item = {
            "date": day.isoformat(), "close": round(close, 3),
            "drawdown_from_52w_high_pct": round(drawdown * 100, 2) if drawdown is not None else None,
            "weeks_since_26w_low": weeks_since_low,
            "current_4w_return_pct": round(ret4 * 100, 2) if ret4 is not None else None,
            "previous_4w_return_pct": round(prev_ret4 * 100, 2) if prev_ret4 is not None else None,
            "downside_decelerating": decelerating,
            "recent_8w_volatility_pct": round(recent_vol * 100, 2) if recent_vol is not None else None,
            "prior_8w_volatility_pct": round(prior_vol * 100, 2) if prior_vol is not None else None,
            "volatility_ratio": round(vol_ratio, 3) if vol_ratio is not None else None,
            "volatility_compressed": compressed, "deep_drawdown_context": deep,
            "downside_exhaustion_candidate": exhaustion, "bottom_base_candidate": base,
            "ma20_rising_4w": ma20_rising, "trend_reversal_watch": reversal_watch,
            "strict_bull_structure": strict_bull, "bull_confirmation_run_weeks": bull_run,
            "bull_trend_confirmed": confirmed, "research_stage": stage
        }
        output.append(item)
        if stage != previous_stage:
            events.append({"date": day.isoformat(), "from_stage": previous_stage,
                           "to_stage": stage, "close": round(close, 3)})
            previous_stage = stage

    counts = {}
    for item in output:
        counts[item["research_stage"]] = counts.get(item["research_stage"], 0) + 1
    return {
        "method": "逐周仅用当周及之前数据：深回撤+跌势减速/波动率收缩观察衰竭；距滚动26周低点达到持稳周数且反弹达到阈值观察底部构筑；收盘站上MA20且MA20抬升观察趋势反转；严格周线多头结构连续确认作为趋势确认。",
        "candidate_forward_audit": audit_candidate_episodes(output),
        "parameters": {"drawdown_threshold_pct": drawdown_threshold * 100,
                       "base_hold_weeks": base_hold_weeks, "base_rebound_pct": base_rebound_pct * 100,
                       "volatility_ratio_threshold": volatility_ratio_threshold,
                       "confirmation_weeks": confirmation_weeks},
        "weekly_states": output, "stage_transition_events": events,
        "stage_week_counts": counts, "latest_state": output[-1] if output else None,
        "retrospective_only": False, "research_only": True,
        "limitations": [
            "滚动52周高点、26周低点均只使用截至当周数据，不使用最终历史谷底日期。",
            "波动率收缩和跌势减速只是候选特征，不等同于卖压耗尽或底部确认。",
            "底部构筑阈值是待检验研究参数，不是已校准概率或正式交易阈值。",
            "严格周线多头结构确认通常有滞后，需与底部候选阶段分别评价。",
            "本模块不接入策略A、正式周期引擎、正式六阶段、仓位输出或定时任务。"
        ]
    }
