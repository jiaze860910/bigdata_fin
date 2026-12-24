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



def stage_transition_sequence_audit(weekly_states, regime_states=None, max_gap_weeks=26, horizons=(13, 26, 52)):
    """按因果周线信号episode审计预警→构筑→趋势修复→严格确认的顺序、延迟与前瞻路径。"""
    if max_gap_weeks < 1 or any(h < 1 for h in horizons):
        raise ValueError("week windows must be positive")
    flags = (
        "downside_exhaustion_candidate",
        "bottom_base_candidate",
        "trend_reversal_watch",
        "bull_trend_confirmed"
    )
    dates = [row["date"] for row in weekly_states]
    index = {day: i for i, day in enumerate(dates)}
    regime_by_date = {row["date"]: row.get("regime", "unresolved_transition")
                      for row in (regime_states or [])}
    episodes = {}
    for flag in flags:
        groups, active = [], []
        for row in weekly_states:
            if row.get(flag, False):
                active.append(row)
            elif active:
                groups.append(active)
                active = []
        if active:
            groups.append(active)
        episodes[flag] = [{
            "signal_date": group[0]["date"],
            "episode_end_date": group[-1]["date"],
            "signal_index": index[group[0]["date"]],
            "end_index": index[group[-1]["date"]],
            "episode_weeks": len(group),
            "signal_close": float(group[0]["close"]),
            "regime_at_signal": regime_by_date.get(group[0]["date"], "unresolved_transition")
        } for group in groups]

    def next_episode(flag, after_index):
        return next((event for event in episodes[flag]
                     if after_index < event["signal_index"] <= after_index + max_gap_weeks), None)

    def forward_path(signal_index, signal_close):
        result = {}
        future = weekly_states[signal_index + 1:]
        for horizon in horizons:
            sample = future[:horizon]
            complete = len(sample) == horizon
            closes = [float(row["close"]) for row in sample]
            result[str(horizon)] = {
                "complete": complete,
                "observed_weeks": len(sample),
                "return_pct": round((closes[-1] / signal_close - 1) * 100, 2) if complete and signal_close else None,
                "mfe_pct": round((max(closes) / signal_close - 1) * 100, 2) if closes and signal_close else None,
                "mae_pct": round((min(closes) / signal_close - 1) * 100, 2) if closes and signal_close else None
            }
        return result

    transitions = {}
    pairs = list(zip(flags[:-1], flags[1:]))
    for source_flag, target_flag in pairs:
        events = []
        for source in episodes[source_flag]:
            target = next_episode(target_flag, source["signal_index"])
            if target:
                between = weekly_states[source["signal_index"]:target["signal_index"] + 1]
                pre_min = min(float(row["close"]) for row in between)
                pre_mae = (pre_min / source["signal_close"] - 1) * 100
                events.append({
                    "signal_date": source["signal_date"],
                    "target_date": target["signal_date"],
                    "delay_weeks": target["signal_index"] - source["signal_index"],
                    "regime_at_source": source["regime_at_signal"],
                    "source_episode_weeks": source["episode_weeks"],
                    "source_episode_ended_before_target": source["end_index"] < target["signal_index"],
                    "pre_confirmation_mae_pct": round(pre_mae, 2),
                    "post_confirmation_forward": forward_path(target["signal_index"], target["signal_close"])
                })
        no_transition = [source for source in episodes[source_flag]
                         if next_episode(target_flag, source["signal_index"]) is None]
        grouped = {}
        for event in events:
            grouped.setdefault(event["regime_at_source"], []).append(event)
        def summarize(items):
            delays = sorted(x["delay_weeks"] for x in items)
            maes = sorted(x["pre_confirmation_mae_pct"] for x in items)
            return {
                "event_count": len(items),
                "median_delay_weeks": median(delays) if delays else None,
                "median_pre_confirmation_mae_pct": round(median(maes), 2) if maes else None,
                "source_episode_ended_before_target_count": sum(x["source_episode_ended_before_target"] for x in items)
            }
        transitions[f"{source_flag}_to_{target_flag}"] = {
            **summarize(events),
            "source_episode_count": len(episodes[source_flag]),
            "no_transition_within_window_count": len(no_transition),
            "no_transition_source_episode_ended_count": sum(x["end_index"] < min(len(weekly_states)-1, x["signal_index"] + max_gap_weeks) for x in no_transition),
            "by_regime": {regime: summarize(items) for regime, items in grouped.items()},
            "events": events
        }

    chains = []
    for exhaustion in episodes[flags[0]]:
        base = next_episode(flags[1], exhaustion["signal_index"])
        trend = next_episode(flags[2], base["signal_index"]) if base else None
        bull = next_episode(flags[3], trend["signal_index"]) if trend else None
        milestones = [exhaustion, base, trend, bull]
        complete = all(milestones)
        delays = []
        for left, right in zip(milestones[:-1], milestones[1:]):
            delays.append(right["signal_index"] - left["signal_index"] if left and right else None)
        chains.append({
            "signal_date": exhaustion["signal_date"],
            "regime_at_signal": exhaustion["regime_at_signal"],
            "bottom_base_date": base["signal_date"] if base else None,
            "trend_reversal_date": trend["signal_date"] if trend else None,
            "bull_confirmation_date": bull["signal_date"] if bull else None,
            "transition_delays_weeks": delays,
            "complete_four_stage_sequence": complete
        })

    return {
        "method": "四类信号分别按连续布尔episode切分；每一阶段只允许在上一阶段信号周之后的指定周数窗口内发生，严格确认不得与前一阶段同周；前瞻收益/MFE/MAE从目标阶段信号周之后开始计算。",
        "stage_episode_counts": {flag: len(episodes[flag]) for flag in flags},
        "max_gap_weeks_per_transition": max_gap_weeks,
        "transitions": transitions,
        "exhaustion_to_full_sequence": {
            "source_episode_count": len(chains),
            "complete_sequence_count": sum(x["complete_four_stage_sequence"] for x in chains),
            "incomplete_sequence_count": sum(not x["complete_four_stage_sequence"] for x in chains),
            "events": chains
        },
        "causal_at_each_signal": True,
        "research_only": True,
        "limitations": [
            "历史背景分类只用于按信号周可见信息分组；不使用事后最低点参与实时分类。",
            "同一市场阶段的多个episode可能重叠或相关，事件数不等于独立样本或概率。",
            "未在窗口内出现下一阶段只表示本次序列未完成，不自动等同于假信号。",
            "周收盘价前瞻MFE/MAE不包含盘中极值、交易成本或执行滑点。",
            "未完成13/26/52周观察期的结果保留为不完整，不外推。"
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
            "rolling_26w_low_close": round(low26, 3) if low26 is not None else None,
            "current_4w_return_pct": round(ret4 * 100, 2) if ret4 is not None else None,
            "previous_4w_return_pct": round(prev_ret4 * 100, 2) if prev_ret4 is not None else None,
            "downside_decelerating": decelerating,
            "recent_8w_volatility_pct": round(recent_vol * 100, 2) if recent_vol is not None else None,
            "prior_8w_volatility_pct": round(prior_vol * 100, 2) if prior_vol is not None else None,
            "volatility_ratio": round(vol_ratio, 3) if vol_ratio is not None else None,
            "volatility_compressed": compressed, "deep_drawdown_context": deep,
            "downside_exhaustion_candidate": exhaustion, "bottom_base_candidate": base,
            "ma20": round(ma20, 3) if ma20 is not None else None,
            "ma40": round(ma40, 3) if ma40 is not None else None,
            "ma60": round(ma60, 3) if ma60 is not None else None,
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



def second_retest_structure_audit(weekly_states, tolerances=(0.0, 0.02, 0.03),
                                  rebound_pct=0.08, pullback_pct=0.05, max_anchor_distance_pct=15.0,
                                  min_rebound_weeks=3, max_reclaim_weeks=26, max_breakout_weeks=26, horizons=(13, 26, 52)):
    """因果二次回踩状态机：首次底部候选→反弹→回撤→回踩低点确认。"""
    if any(not 0 <= x < 0.2 for x in tolerances):
        raise ValueError("tolerances must be in [0, 0.2)")
    if (not 0 < rebound_pct < 1 or not 0 < pullback_pct < 1
            or not 0 < max_anchor_distance_pct < 100 or min_rebound_weeks < 1
            or max_reclaim_weeks < 1 or max_breakout_weeks < 1):
        raise ValueError("invalid retest parameters")

    index_by_date = {row["date"]: i for i, row in enumerate(weekly_states)}
    episodes, active = [], []
    for row in weekly_states:
        if row["bottom_base_candidate"]:
            active.append(row)
        elif active:
            episodes.append(active)
            active = []
    if active:
        episodes.append(active)

    events_by_tolerance = {}
    for tolerance in tolerances:
        events = []
        for episode in episodes:
            signal = episode[0]
            start_i = index_by_date[signal["date"]]
            anchor = signal.get("rolling_26w_low_close")
            event = {
                "signal_date": signal["date"], "signal_close": signal["close"],
                "anchor_low": anchor, "status": "retest_not_confirmed",
                "rebound_date": None, "rebound_peak_close": None,
                "pullback_start_date": None, "retest_confirm_date": None,
                "retest_low_close": None, "weeks_signal_to_retest": None,
                "max_adverse_excursion_to_retest_pct": None,
                "anchor_tolerance_pct": round(tolerance * 100, 1),
                "max_anchor_distance_pct": max_anchor_distance_pct,
                "defended_prior_low": None, "formed_higher_low": None,
                "ma20_reclaim_after_retest_date": None,
                "ma20_ma40_reclaim_date": None,
                "breakout_rebound_high_date": None,
                "combined_confirmation_date": None,
                "strict_bull_confirmation_date": None,
                "late_ma20_ma40_reclaim_date": None,
                "late_breakout_rebound_high_date": None,
                "late_strict_bull_confirmation_date": None,
                "weeks_retest_to_ma20_ma40_reclaim": None,
                "weeks_ma20_ma40_reclaim_to_breakout": None,
                "weeks_signal_to_combined_confirmation": None,
                "forward_horizons": [],
                "milestone_forward_horizons": {}
            }
            if anchor is None or anchor <= 0:
                event["status"] = "missing_anchor"
                events.append(event)
                continue
            if float(signal["close"]) > anchor * (1 + max_anchor_distance_pct / 100):
                event["status"] = "candidate_too_far_above_anchor"
                event["signal_distance_above_anchor_pct"] = round(
                    (float(signal["close"]) / anchor - 1) * 100, 2)
                events.append(event)
                continue

            peak = float(signal["close"])
            peak_i = start_i
            pullback_i = None
            retest_low = None
            retest_i = None
            min_seen = float(signal["close"])
            for j in range(start_i + 1, len(weekly_states)):
                row = weekly_states[j]
                close = float(row["close"])
                min_seen = min(min_seen, close)
                if pullback_i is None:
                    if close > peak:
                        peak, peak_i = close, j
                    if peak >= anchor * (1 + rebound_pct) and j - start_i >= min_rebound_weeks:
                        if close <= peak * (1 - pullback_pct):
                            pullback_i, retest_low, retest_i = j, close, j
                            event["rebound_date"] = weekly_states[peak_i]["date"]
                            event["rebound_peak_close"] = round(peak, 3)
                            event["pullback_start_date"] = row["date"]
                else:
                    if close < retest_low:
                        retest_low, retest_i = close, j
                    # 一周收盘反弹确认回踩低点；仅依赖当前与上一周已知收盘
                    if j > pullback_i and close > float(weekly_states[j - 1]["close"]):
                        event["retest_confirm_date"] = row["date"]
                        event["retest_low_close"] = round(retest_low, 3)
                        event["weeks_signal_to_retest"] = j - start_i
                        event["max_adverse_excursion_to_retest_pct"] = round(
                            (min_seen / float(signal["close"]) - 1) * 100, 2)
                        distance_above_anchor = (retest_low / anchor - 1) * 100
                        event["retest_distance_above_anchor_pct"] = round(distance_above_anchor, 2)
                        near_anchor = retest_low <= anchor * (1 + max_anchor_distance_pct / 100)
                        defended = retest_low >= anchor * (1 - tolerance) and near_anchor
                        higher = retest_low > anchor and near_anchor
                        event["defended_prior_low"] = defended if near_anchor else None
                        event["formed_higher_low"] = higher if near_anchor else None
                        event["status"] = ("higher_low_retest_confirmed" if defended and higher else
                            "prior_low_defended_retest_confirmed" if defended else
                            "prior_low_broken" if retest_low < anchor * (1 - tolerance) else
                            "retest_too_far_above_anchor")
                        retest_i = j
                        break

            if event["retest_confirm_date"]:
                ma20_ma40_i = None
                breakout_i = None
                strict_bull_i = None
                rebound_peak = float(event["rebound_peak_close"])
                for k in range(retest_i + 1, len(weekly_states)):
                    row = weekly_states[k]
                    close_k = float(row["close"])
                    ma20_k, ma40_k = row.get("ma20"), row.get("ma40")
                    if (event["defended_prior_low"] is True and event["formed_higher_low"] is True
                            and ma20_ma40_i is None and ma20_k is not None and ma40_k is not None
                            and close_k > ma20_k and close_k > ma40_k
                            and ma20_k > ma40_k and row.get("ma20_rising_4w")):
                        if k - retest_i <= max_reclaim_weeks:
                            ma20_ma40_i = k
                            event["ma20_ma40_reclaim_date"] = row["date"]
                            event["weeks_retest_to_ma20_ma40_reclaim"] = k - retest_i
                        elif event["late_ma20_ma40_reclaim_date"] is None:
                            event["late_ma20_ma40_reclaim_date"] = row["date"]
                    if (event["defended_prior_low"] is True and event["formed_higher_low"] is True
                            and strict_bull_i is None and row.get("bull_trend_confirmed")):
                        if k - retest_i <= max_reclaim_weeks:
                            strict_bull_i = k
                            event["strict_bull_confirmation_date"] = row["date"]
                        elif event["late_strict_bull_confirmation_date"] is None:
                            event["late_strict_bull_confirmation_date"] = row["date"]
                    if (ma20_ma40_i is not None and k > ma20_ma40_i
                            and breakout_i is None and close_k > rebound_peak):
                        if k - ma20_ma40_i <= max_breakout_weeks:
                            breakout_i = k
                            event["breakout_rebound_high_date"] = row["date"]
                            event["combined_confirmation_date"] = row["date"]
                            event["weeks_ma20_ma40_reclaim_to_breakout"] = k - ma20_ma40_i
                            event["weeks_signal_to_combined_confirmation"] = k - start_i
                        elif event["late_breakout_rebound_high_date"] is None:
                            event["late_breakout_rebound_high_date"] = row["date"]

                event["ma20_reclaim_after_retest_date"] = event["ma20_ma40_reclaim_date"]
                milestone_indices = {
                    "retest": retest_i,
                    "ma20_ma40_reclaim": ma20_ma40_i,
                    "breakout_rebound_high": breakout_i,
                    "combined_confirmation": breakout_i,
                    "strict_bull_confirmation": strict_bull_i
                }
                for milestone, milestone_i in milestone_indices.items():
                    if milestone_i is None:
                        event["milestone_forward_horizons"][milestone] = []
                        continue
                    base_close = float(weekly_states[milestone_i]["close"])
                    metrics = []
                    for horizon in horizons:
                        future = weekly_states[milestone_i + 1:milestone_i + horizon + 1]
                        complete = len(future) == horizon
                        metrics.append({
                            "weeks": horizon, "complete": complete,
                            "observed_weeks": len(future),
                            "return_pct": round((float(future[-1]["close"]) / base_close - 1) * 100, 2) if complete else None,
                            "mfe_pct": round((max(float(x["close"]) for x in future) / base_close - 1) * 100, 2) if future else None,
                            "mae_pct": round((min(float(x["close"]) for x in future) / base_close - 1) * 100, 2) if future else None,
                            "made_lower_close": min(float(x["close"]) for x in future) < base_close if future else None
                        })
                    event["milestone_forward_horizons"][milestone] = metrics
                for horizon in horizons:
                    future = weekly_states[retest_i + 1:retest_i + horizon + 1]
                    complete = len(future) == horizon
                    event["forward_horizons"].append({
                        "weeks": horizon, "complete": complete,
                        "observed_weeks": len(future),
                        "return_pct": round((float(future[-1]["close"]) / float(weekly_states[retest_i]["close"]) - 1) * 100, 2) if complete else None,
                        "mfe_pct": round((max(float(x["close"]) for x in future) / float(weekly_states[retest_i]["close"]) - 1) * 100, 2) if future else None,
                        "mae_pct": round((min(float(x["close"]) for x in future) / float(weekly_states[retest_i]["close"]) - 1) * 100, 2) if future else None,
                        "made_lower_close": min(float(x["close"]) for x in future) < float(weekly_states[retest_i]["close"]) if future else None
                    })
            events.append(event)

        observed_retests = [x for x in events if x["retest_confirm_date"]]
        confirmed = [x for x in observed_retests if x["defended_prior_low"] is not None]
        defended = [x for x in confirmed if x["defended_prior_low"]]
        higher = [x for x in confirmed if x["formed_higher_low"]]
        too_far_candidates = [x for x in events if x["status"] == "candidate_too_far_above_anchor"]
        too_far_retests = [x for x in events if x["status"] == "retest_too_far_above_anchor"]
        retest_delays = [x["weeks_signal_to_retest"] for x in confirmed if x.get("weeks_signal_to_retest") is not None]
        milestone_summary = {}
        for milestone in ("retest", "ma20_ma40_reclaim", "breakout_rebound_high",
                          "combined_confirmation", "strict_bull_confirmation"):
            milestone_events = [x for x in events if x.get("milestone_forward_horizons", {}).get(milestone)]
            delay_field = {
                "retest": "weeks_signal_to_retest",
                "ma20_ma40_reclaim": "weeks_retest_to_ma20_ma40_reclaim",
                "breakout_rebound_high": "weeks_ma20_ma40_reclaim_to_breakout",
                "combined_confirmation": "weeks_signal_to_combined_confirmation"
            }.get(milestone)
            delays = [x.get(delay_field) for x in events if delay_field and x.get(delay_field) is not None]
            late_field = {
                "ma20_ma40_reclaim": "late_ma20_ma40_reclaim_date",
                "breakout_rebound_high": "late_breakout_rebound_high_date",
                "strict_bull_confirmation": "late_strict_bull_confirmation_date"
            }.get(milestone)
            milestone_summary[milestone] = {
                "event_count": len(milestone_events),
                "median_delay_weeks": round(median(delays), 1) if delays else None,
                "late_event_count": sum(1 for x in events if late_field and x.get(late_field)),
                "horizons": []
            }
            for horizon in horizons:
                samples = [metric for x in milestone_events
                           for metric in x["milestone_forward_horizons"][milestone]
                           if metric["weeks"] == horizon and metric["complete"]]
                returns = [x["return_pct"] for x in samples if x["return_pct"] is not None]
                milestone_summary[milestone]["horizons"].append({
                    "weeks": horizon, "complete_count": len(samples),
                    "mean_return_pct": round(mean(returns), 2) if returns else None,
                    "median_return_pct": round(median(returns), 2) if returns else None,
                    "mean_mfe_pct": round(mean([x["mfe_pct"] for x in samples]), 2) if samples else None,
                    "mean_mae_pct": round(mean([x["mae_pct"] for x in samples]), 2) if samples else None,
                    "made_lower_close_count": sum(bool(x["made_lower_close"]) for x in samples)
                })
        events_by_tolerance[str(round(tolerance * 100, 1))] = {
            "milestone_forward_audit": milestone_summary,
            "episode_count": len(events), "eligible_candidate_count": len(events) - len(too_far_candidates),
            "candidate_too_far_count": len(too_far_candidates),
            "observed_pullback_bounce_count": len(observed_retests),
            "retest_too_far_count": len(too_far_retests),
            "retest_confirmed_count": len(confirmed),
            "prior_low_defended_count": len(defended),
            "higher_low_count": len(higher),
            "prior_low_defended_rate_pct": round(len(defended) / len(confirmed) * 100, 2) if confirmed else None,
            "higher_low_rate_pct": round(len(higher) / len(confirmed) * 100, 2) if confirmed else None,
            "median_signal_to_retest_weeks": round(median(retest_delays), 1) if retest_delays else None,
            "median_max_adverse_excursion_pct": round(median([x["max_adverse_excursion_to_retest_pct"] for x in confirmed]), 2) if confirmed else None,
            "events": events
        }
    return {
        "method": "以每个连续底部构筑候选episode首周的滚动26周最低收盘作为前低锚点；候选信号本身须处于前低上方15%以内；其后须先反弹至少8%，再从反弹峰值回撤至少5%，回踩后首次出现周收盘高于前一周即确认回踩低点；回踩低点仍须处于前低上方15%以内才计入前低防守统计。所有状态逐周推进，不读取未来最终谷底。",
        "parameters": {"rebound_pct": rebound_pct * 100, "pullback_pct": pullback_pct * 100,
                       "max_anchor_distance_pct": max_anchor_distance_pct,
                       "min_rebound_weeks": min_rebound_weeks,
                       "max_reclaim_weeks": max_reclaim_weeks,
                       "max_breakout_weeks": max_breakout_weeks,
                       "low_tolerances_pct": [round(x * 100, 1) for x in tolerances]},
        "sensitivity_by_low_tolerance": events_by_tolerance,
        "research_only": True, "retrospective_only": False,
        "limitations": [
            "回踩确认采用收盘价较前一周上升，较简单但可能把短暂反弹误认为局部低点确认。",
            "容差是敏感性参数，不代表可接受的真实破位幅度，也未做样本外校准。",
            "episode可能重叠且同属一个熊市，事件数不等于独立周期样本或成功概率。",
            "前瞻收益只统计回踩确认后的完整13/26/52周；未完成窗口不外推。",
            "MA20/MA40修复必须在回踩确认后指定周数窗口内出现；反弹高点突破必须在均线修复后指定窗口内出现，逾期只记迟到事件，不追认原候选。",
            "组合确认要求先回踩确认，再收盘站上MA20/MA40且MA20高于MA40并抬升，随后收盘突破此前反弹峰值；严格牛市确认单独统计。",
            "突破里程碑前瞻结果从突破后的下一周开始计算，不能与回踩确认后的收益窗口混为一谈。"
        ]
    }


def regime_context_audit(weekly_states, horizons=(13, 26, 52)):
    """按候选出现当周可见信息，区分熊市底部、牛市内部调整与转换期。"""
    states = []
    bear_run = 0
    for i, row in enumerate(weekly_states):
        ma20, ma40, ma60 = row.get("ma20"), row.get("ma40"), row.get("ma60")
        hist = weekly_states[:i + 1]
        closes = [float(x["close"]) for x in hist]
        high52 = max(closes[-52:]) if len(closes) >= 52 else None
        ret26 = closes[-1] / closes[-27] - 1 if len(closes) >= 27 else None
        ret52 = closes[-1] / closes[-53] - 1 if len(closes) >= 53 else None
        prev20 = weekly_states[i - 4].get("ma20") if i >= 4 else None
        prev40 = weekly_states[i - 4].get("ma40") if i >= 4 else None
        bear_week = bool(ma20 is not None and prev20 is not None
                         and row["close"] < ma20 and ma20 < prev20)
        bear_run = bear_run + 1 if bear_week else 0
        confirmed_bear = bear_run >= 3
        bull_structure = bool(ma20 is not None and ma40 is not None and ma60 is not None
                              and row["close"] > ma20 > ma40 > ma60
                              and prev20 is not None and prev40 is not None
                              and ma20 > prev20 and ma40 > prev40)
        drawdown = row["close"] / high52 - 1 if high52 else None
        bull_context_correction = bool(
            ret52 is not None and ret52 >= 0.20 and ret26 is not None and ret26 > 0
            and ma60 is not None and row["close"] > ma60
            and prev40 is not None and ma40 is not None and ma40 > prev40
        )
        parabolic_breakdown = bool(
            ret26 is not None and ret26 >= 0.60
            and drawdown is not None and drawdown <= -0.20
        )
        if confirmed_bear:
            regime = "confirmed_bear_market"
        elif parabolic_breakdown:
            regime = "parabolic_advance_breakdown"
        elif bull_structure or bull_context_correction:
            regime = "bull_market_internal_pullback"
        elif (ma20 is not None and ma40 is not None and ma60 is not None
              and ma20 < ma40 < ma60 and ret52 is not None and ret52 < 0):
            regime = "bear_transition_or_early_bear"
        elif (ma20 is not None and row["close"] > ma20
              and drawdown is not None and drawdown <= -0.20):
            regime = "bear_recovery_or_transition"
        elif (ma20 is not None and ma40 is not None and row["close"] < ma20 < ma40):
            regime = "bear_transition_or_early_bear"
        else:
            regime = "unresolved_transition"
        states.append({
            "date": row["date"], "close": row["close"], "regime": regime,
            "confirmed_bear_run_weeks": bear_run,
            "drawdown_from_trailing_52w_high_pct": round(drawdown * 100, 2) if drawdown is not None else None,
            "return_26w_pct": round(ret26 * 100, 2) if ret26 is not None else None,
            "return_52w_pct": round(ret52 * 100, 2) if ret52 is not None else None,
            "ma20": ma20, "ma40": ma40, "ma60": ma60,
            "ma20_slope_4w_up": bool(prev20 is not None and ma20 is not None and ma20 > prev20),
            "ma40_slope_4w_up": bool(prev40 is not None and ma40 is not None and ma40 > prev40)
        })

    index = {x["date"]: i for i, x in enumerate(states)}
    episodes, active = [], []
    for row in weekly_states:
        if row.get("bottom_base_candidate"):
            active.append(row)
        elif active:
            episodes.append(active)
            active = []
    if active:
        episodes.append(active)

    events = []
    for ep in episodes:
        signal = ep[0]
        context = states[index[signal["date"]]]
        signal_index = index[signal["date"]]
        forward = {}
        for horizon in horizons:
            future = weekly_states[signal_index + 1:signal_index + 1 + horizon]
            complete = len(future) == horizon
            if complete and signal["close"]:
                closes_fwd = [float(x["close"]) for x in future]
                forward[f"future_{horizon}w"] = {
                    "complete": True,
                    "return_pct": round((closes_fwd[-1] / float(signal["close"]) - 1) * 100, 2),
                    "close_mfe_pct": round((max(closes_fwd) / float(signal["close"]) - 1) * 100, 2),
                    "close_mae_pct": round((min(closes_fwd) / float(signal["close"]) - 1) * 100, 2),
                    "made_lower_close": min(closes_fwd) < float(signal["close"])
                }
            else:
                forward[f"future_{horizon}w"] = {"complete": False, "return_pct": None,
                    "close_mfe_pct": None, "close_mae_pct": None, "made_lower_close": None}
        events.append({
            "signal_date": signal["date"], "signal_close": signal["close"],
            "episode_end_date": ep[-1]["date"], "episode_weeks": len(ep),
            "regime_at_signal": context["regime"],
            "context": context,
            "historical_outcome_audit": forward
        })
    counts = {}
    for event in events:
        key = event["regime_at_signal"]
        counts[key] = counts.get(key, 0) + 1
    forward_summary = {}
    for horizon in horizons:
        key = f"future_{horizon}w"
        grouped = {}
        for event in events:
            regime = event["regime_at_signal"]
            result = event["historical_outcome_audit"][key]
            bucket = grouped.setdefault(regime, [])
            if result["complete"]:
                bucket.append(result)
        forward_summary[str(horizon)] = {
            regime: {
                "complete_count": len(samples),
                "mean_return_pct": round(sum(x["return_pct"] for x in samples) / len(samples), 2) if samples else None,
                "median_return_pct": round(sorted(x["return_pct"] for x in samples)[len(samples)//2] if len(samples)%2 else (sorted(x["return_pct"] for x in samples)[len(samples)//2-1] + sorted(x["return_pct"] for x in samples)[len(samples)//2]) / 2, 2) if samples else None,
                "made_lower_close_count": sum(x["made_lower_close"] for x in samples)
            } for regime, samples in grouped.items()
        }
    return {
        "method": "每个连续底部候选episode首周分类；所有背景变量仅用信号周及此前周线数据。熊市确认要求连续3周收盘低于MA20且MA20较4周前下降；牛市内部调整可由完整周线多头排列确认，或由52周收益至少20%、26周收益为正、收盘高于MA60且MA40四周上行识别；若26周收益至少60%且从52周高点回撤至少20%，优先标记为加速上涨后破坏。其他情形归入转换/未决。",
        "classification_counts": counts, "candidate_episode_count": len(events),
        "forward_outcome_summary_by_regime": forward_summary,
        "events": events, "weekly_regime_states": states,
        "parameters": {"bear_confirmation_weeks": 3, "slope_lookback_weeks": 4,
                       "context_windows_weeks": [26, 52], "bull_context_min_return_52w_pct": 20, "bull_context_min_return_26w_pct": 0, "parabolic_26w_return_threshold_pct": 60},
        "research_only": True, "causal_at_signal": True,
        "limitations": [
            "该背景分类是研究分层，不是已验证的底部识别规则。",
            "熊市状态需先连续3周确认，必然存在滞后；熊市早期可能被归入转换期。",
            "周线MA结构可能无法区分牛市内部调整与熊市初段，需结合后续样本继续审计。",
            "候选episode可能相关，计数不是独立周期样本或概率。",
            "前瞻结果按周收盘价计算MFE/MAE，不含盘中极值；历史未来收益与事后牛熊标签不参与信号周分类。"
        ]
    }


def stage_transition_robustness_audit(weekly_states, regime_states=None,
                                      windows=(13, 26, 39), horizons=(13, 26, 52),
                                      persistence_weeks=(4, 8)):
    """阶段转移窗口敏感性与严格牛市确认门槛消融；所有门槛只用信号周及此前数据。"""
    if not windows or any(w < 1 for w in windows):
        raise ValueError("transition windows must be positive")
    if any(w < 1 for w in persistence_weeks):
        raise ValueError("persistence windows must be positive")
    sensitivity = {}
    for window in windows:
        result = stage_transition_sequence_audit(
            weekly_states, regime_states, max_gap_weeks=window, horizons=horizons)
        sensitivity[str(window)] = {
            "stage_episode_counts": result["stage_episode_counts"],
            "transitions": {
                key: {k: value for k, value in item.items() if k != "events"}
                for key, item in result["transitions"].items()
            },
            "complete_four_stage_sequence_count":
                result["exhaustion_to_full_sequence"]["complete_sequence_count"],
            "incomplete_four_stage_sequence_count":
                result["exhaustion_to_full_sequence"]["incomplete_sequence_count"],
            "complete_sequence_events":
                [x for x in result["exhaustion_to_full_sequence"]["events"]
                 if x["complete_four_stage_sequence"]]
        }

    regime_by_date = {x["date"]: x.get("regime", "unresolved_transition")
                      for x in (regime_states or [])}
    closes = [float(x["close"]) for x in weekly_states]
    index = {x["date"]: i for i, x in enumerate(weekly_states)}
    groups, active = [], []
    for row in weekly_states:
        if row.get("bull_trend_confirmed"):
            active.append(row)
        elif active:
            groups.append(active)
            active = []
    if active:
        groups.append(active)

    episodes = []
    for group in groups:
        first = group[0]
        i = index[first["date"]]
        prior26 = closes[max(0, i-26):i]
        breakout = bool(len(prior26) == 26 and float(first["close"]) > max(prior26))
        forward = {}
        for horizon in horizons:
            future = weekly_states[i+1:i+1+horizon]
            complete = len(future) == horizon
            future_closes = [float(x["close"]) for x in future]
            forward[str(horizon)] = {
                "complete": complete,
                "return_pct": round((future_closes[-1]/float(first["close"])-1)*100, 2)
                    if complete else None,
                "mae_pct": round((min(future_closes)/float(first["close"])-1)*100, 2)
                    if future_closes else None
            }
        episodes.append({
            "signal_date": first["date"], "signal_close": first["close"],
            "episode_end_date": group[-1]["date"], "episode_weeks": len(group),
            "regime_at_signal": regime_by_date.get(first["date"], "unresolved_transition"),
            "breakout_prior_26w_high_at_signal": breakout,
            "forward": forward
        })

    filter_audit = {}
    for required in persistence_weeks:
        accepted = [x for x in episodes if x["episode_weeks"] >= required]
        filter_audit[str(required)] = {
            "rule": f"严格确认状态连续保持至少{required}周；确认时间相对首次信号至少延后{required-1}周",
            "accepted_episode_count": len(accepted),
            "rejected_episode_count": len(episodes)-len(accepted),
            "median_added_delay_weeks": required-1 if accepted else None,
            "accepted_events": accepted
        }
    breakout_events = [x for x in episodes if x["breakout_prior_26w_high_at_signal"]]
    regime_groups = {}
    for event in episodes:
        regime_groups.setdefault(event["regime_at_signal"], []).append(event)
    return {
        "method": "13/26/39周分别重算每段阶段转移与完整四阶段链；严格确认质量审计按连续bull_trend_confirmed episode统计。附加门槛仅作离线消融，不改变实时或正式规则。",
        "window_sensitivity": sensitivity,
        "strict_bull_confirmation_episode_count": len(episodes),
        "strict_bull_confirmation_episodes": episodes,
        "by_regime": {
            regime: {"episode_count": len(items),
                     "episode_dates": [x["signal_date"] for x in items]}
            for regime, items in regime_groups.items()
        },
        "persistence_filter_ablation": filter_audit,
        "prior_26w_high_breakout_filter": {
            "accepted_episode_count": len(breakout_events),
            "rejected_episode_count": len(episodes)-len(breakout_events),
            "events": breakout_events
        },
        "known_2021_case": [x for x in episodes if x["signal_date"].startswith("2021-")],
        "causal_at_signal": True,
        "research_only": True,
        "limitations": [
            "窗口敏感性统计的episode可能重叠相关，不能解释为独立周期概率。",
            "持续性过滤的episode长度包含未来周数，只用于评估延迟与样本变化；不能回填为首次信号周已知条件。",
            "突破此前26周最高收盘价只在信号周以前的26周数据完整时判断；不足26周标记为否。",
            "周收盘价前瞻MAE不含盘中极值、交易成本和滑点。",
            "本审计不修改正式策略、仓位阈值、六阶段规则或定时任务。"
        ]
    }
