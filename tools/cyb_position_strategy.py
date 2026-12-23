#!/usr/bin/env python3
"""创业板独立仓位策略回放；不修改或替代周期识别规则。"""
from __future__ import annotations
import json
import sys
from pathlib import Path
from cyb_cycle_monitor import DEFAULT_CSV, load_rows, run

def target_position(snapshot):
    """返回收盘后目标仓位（0-1）；信号在当日收盘后形成，次日生效。"""
    state = snapshot["state"]
    if state == "正常观察":
        return 0.0
    if state == "深跌跟踪":
        progress = snapshot.get("rebound_progress_pct")
        progress = 0.0 if progress is None else max(0.0, min(100.0, progress))
        # 三档分批建仓，避免每日随价格微调导致过度换手。
        if progress <= 0:
            return 0.0
        if progress < 100.0 / 3.0:
            return 0.10
        if progress < 200.0 / 3.0:
            return 0.20
        return 0.30
    if state == "超跌反弹":
        return 0.60
    if state == "回撤修复":
        return 0.80
    if state == "确认后跟踪":
        drawdown = snapshot.get("post_confirmation_drawdown_pct") or 0.0
        if drawdown >= 20.0:
            return 0.0
        if drawdown >= 15.0:
            return 0.30
        if drawdown >= 10.0:
            return 0.60
        if drawdown >= 5.0:
            return 0.80
        return 1.0
    raise ValueError(f"未知周期阶段：{state}")

def portfolio_metrics(closes, positions, one_way_cost_bps=0.0):
    if len(closes) != len(positions):
        raise ValueError("收盘价与仓位序列长度必须一致")
    if one_way_cost_bps < 0:
        raise ValueError("交易成本不能为负数")
    equity = 1.0
    peak = 1.0
    max_drawdown = 0.0
    for i in range(1, len(closes)):
        # 前一日收盘后确定的仓位承受今日涨跌，避免使用未来信息。
        daily_return = (closes[i] / closes[i-1] - 1.0) * positions[i-1]
        equity *= 1.0 + daily_return
        # 今日收盘按新目标仓位再平衡；成本按单边成交额×费率扣除。
        traded_fraction = abs(positions[i] - positions[i-1])
        transaction_cost = traded_fraction * one_way_cost_bps / 10000.0
        equity *= max(0.0, 1.0 - transaction_cost)
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, 1.0 - equity / peak)
    years = max((len(closes)-1) / 252.0, 1/252.0)
    cagr = equity ** (1.0 / years) - 1.0
    changes = sum(1 for i in range(1, len(positions)) if positions[i] != positions[i-1])
    turnover = sum(abs(positions[i] - positions[i-1]) for i in range(1, len(positions)))
    return {
        "total_return_pct": round((equity - 1.0) * 100, 2),
        "cagr_pct": round(cagr * 100, 2),
        "max_drawdown_pct": round(max_drawdown * 100, 2),
        "average_exposure_pct": round(sum(positions) / len(positions) * 100, 2),
        "position_change_count": changes,
        "one_way_turnover_pct": round(turnover * 100, 2),
        "ending_equity": round(equity, 4),
        "one_way_cost_bps": one_way_cost_bps,
    }

def _episode_stats(daily_returns, positions, cost_bps):
    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    for ret, traded in daily_returns:
        equity *= 1.0 + ret
        equity *= max(0.0, 1.0 - traded * cost_bps / 10000.0)
        peak = max(peak, equity)
        max_dd = max(max_dd, 1.0 - equity / peak)
    return {
        "days": len(daily_returns),
        "return_pct": round((equity - 1.0) * 100, 2),
        "max_drawdown_pct": round(max_dd * 100, 2),
        "average_exposure_pct": round(sum(positions) / len(positions) * 100, 2) if positions else 0.0,
    }

def regime_analysis(history, positions, cost_bps=10):
    """用上一交易日已知的过去252日收益率给下一日行情分类，避免前视偏差。"""
    buckets = {"牛市": [], "震荡市": [], "熊市": []}
    bucket_positions = {"牛市": [], "震荡市": [], "熊市": []}
    benchmark_buckets = {"牛市": [], "震荡市": [], "熊市": []}
    episodes = []
    annual = {}
    current_regime = None
    current_returns = []
    current_positions = []
    for i in range(1, len(history)):
        prev_close = history[i-1]["close"]
        today_close = history[i]["close"]
        lookback = history[max(0, i-1-252)]["close"]
        trailing_return = prev_close / lookback - 1.0 if i-1 >= 252 else 0.0
        regime = "牛市" if trailing_return >= 0.20 else ("熊市" if trailing_return <= -0.20 else "震荡市")
        index_return = today_close / prev_close - 1.0
        daily_return = index_return * positions[i-1]
        traded = abs(positions[i] - positions[i-1])
        buckets[regime].append((daily_return, traded))
        bucket_positions[regime].append(positions[i-1])
        benchmark_buckets[regime].append((index_return, 0.0))
        if current_regime != regime:
            if current_returns:
                episodes.append({"regime": current_regime, **_episode_stats(current_returns, current_positions, cost_bps)})
            current_regime = regime
            current_returns = []
            current_positions = []
        current_returns.append((daily_return, traded))
        current_positions.append(positions[i-1])
        year = history[i]["date"][:4]
        annual.setdefault(year, []).append((daily_return, traded))
    if current_returns:
        episodes.append({"regime": current_regime, **_episode_stats(current_returns, current_positions, cost_bps)})
    summary = {}
    for regime in ("牛市", "震荡市", "熊市"):
        vals = buckets[regime]
        if not vals:
            summary[regime] = {"days": 0, "return_pct": None, "max_drawdown_pct": None, "average_exposure_pct": None}
        else:
            summary[regime] = _episode_stats(vals, bucket_positions[regime], cost_bps)
        benchmark_vals = benchmark_buckets[regime]
        benchmark_summary = _episode_stats(benchmark_vals, [1.0] * len(benchmark_vals), 0) if benchmark_vals else {
            "days": 0, "return_pct": None, "max_drawdown_pct": None, "average_exposure_pct": None
        }
        summary[regime]["benchmark_100pct"] = benchmark_summary
        summary[regime]["excess_return_pct"] = (
            round(summary[regime]["return_pct"] - benchmark_summary["return_pct"], 2)
            if summary[regime]["return_pct"] is not None and benchmark_summary["return_pct"] is not None else None
        )
    # Annual attribution uses actual daily P&L, not a synthetic position estimate.
    annual_rows = []
    for year, vals in sorted(annual.items()):
        equity = 1.0
        for ret, traded in vals:
            equity *= 1.0 + ret
            equity *= max(0.0, 1.0 - traded * cost_bps / 10000.0)
        annual_rows.append({"year": year, "return_pct": round((equity-1.0)*100, 2), "days": len(vals)})
    return {
        "method": "按上一交易日已知的过去252个交易日指数收益率分类：>=+20%牛市，<=-20%熊市，其余震荡市；今日策略收益按前一日收盘后仓位计算。成本为单边10bp。",
        "cost_bps": cost_bps,
        "regime_summary": summary,
        "contiguous_regime_episodes": episodes,
        "annual_returns": annual_rows,
        "note": "牛/熊/震荡分类是可复现的机械定义，不代表官方牛熊市划分。分组收益将不连续的同类交易日合并，最大回撤仅在连续市场阶段片段内计算；请同时查看连续阶段样本。"
    }


def split_period_validation(history, positions, split_year=2020):
    """固定时间切分：开发段与后续验证段独立重置权益；验证段首日使用切分日前已知仓位。"""
    split_index = next((i for i, row in enumerate(history) if int(row["date"][:4]) >= split_year), None)
    if split_index is None or split_index < 1 or split_index >= len(history):
        raise ValueError(f"历史数据不足，无法按{split_year}年切分")
    closes = [x["close"] for x in history]
    def period_result(start, end, label):
        # start是该区间首个收益日，保留前一日价格与收盘后仓位作为已知初始条件。
        px = closes[start-1:end]
        pos = positions[start-1:end]
        costs = [portfolio_metrics(px, pos, bps) for bps in (0, 2, 5, 10, 20)]
        benchmark = portfolio_metrics(px, [1.0] * len(px), 0)
        return {
            "label": label,
            "start": history[start]["date"],
            "end": history[end-1]["date"],
            "trading_days": end-start,
            "initial_position_pct": round(pos[0]*100, 1),
            "strategy_cost_sensitivity": costs,
            "buy_and_hold_100pct": benchmark,
        }
    return {
        "split_year": split_year,
        "method": "按日历时间固定切分；开发段和验证段各自期初权益重置为1。验证段首日收益使用切分日前一交易日已形成的仓位，避免切分边界产生前视偏差。成本按每次单边仓位变化×费率计算。",
        "development": period_result(1, split_index, f"开发段（至{split_year-1}年）"),
        "validation": period_result(split_index, len(history), f"后续验证段（{split_year}年起）"),
        "caveat": "这是固定时间切片的历史验证，不是严格独立的前瞻样本外测试：策略规则及历史结果已在完整历史区间被反复讨论和检视。验证段结果不能视为完全未触碰样本，也不代表未来收益。"
    }


def _window_metrics(history, positions, start, end, cost_bps=10):
    """计算[start,end)区间收益；保留start前一日价格及已知仓位，避免窗口边界前视。"""
    if start < 1 or end <= start:
        raise ValueError("滚动窗口必须包含至少一个收益日及其前一交易日")
    closes = [row["close"] for row in history[start-1:end]]
    window_positions = positions[start-1:end]
    result = portfolio_metrics(closes, window_positions, cost_bps)
    return {
        "start": history[start]["date"],
        "end": history[end-1]["date"],
        "trading_days": end-start,
        "total_return_pct": result["total_return_pct"],
        "cagr_pct": result["cagr_pct"],
        "max_drawdown_pct": result["max_drawdown_pct"],
        "average_exposure_pct": result["average_exposure_pct"],
        "position_change_count": result["position_change_count"],
        "one_way_turnover_pct": result["one_way_turnover_pct"],
        "cost_bps": cost_bps,
    }


def rolling_stability_analysis(history, positions, cost_bps=10, rolling_years=3):
    """策略冻结后的逐年及逐自然年滚动窗口检验；不调整任何信号或仓位参数。"""
    if len(history) != len(positions):
        raise ValueError("历史行情与仓位序列长度不一致")
    years = sorted({int(row["date"][:4]) for row in history})
    annual_rows = []
    rolling_rows = []
    for year in years:
        indices = [i for i, row in enumerate(history) if int(row["date"][:4]) == year]
        first, last = indices[0], indices[-1] + 1
        # 第一个数据年份没有前置交易日，首日不产生收益；后续年份首日沿用上一交易日仓位。
        start = max(1, first)
        annual_rows.append({"year": year, **_window_metrics(history, positions, start, last, cost_bps)})
        if year - years[0] + 1 >= rolling_years:
            window_start_year = year - rolling_years + 1
            start_idx = next(i for i, row in enumerate(history) if int(row["date"][:4]) >= window_start_year)
            end_idx = last
            rolling_rows.append({
                "window": f"{window_start_year}-{year}",
                **_window_metrics(history, positions, max(1, start_idx), end_idx, cost_bps),
            })
    return {
        "method": f"逐自然年及每个自然年末回看{rolling_years}年的滚动窗口；所有区间均按收盘后仓位次日生效，窗口首个收益日使用窗口前一交易日已知仓位。统一采用单边{cost_bps}bp成本。首个数据年份从第二条行情开始计算。",
        "cost_bps": cost_bps,
        "rolling_years": rolling_years,
        "annual": annual_rows,
        "rolling": rolling_rows,
        "caveat": "这是同一段历史上的滚动稳健性检查，不是独立样本外验证。窗口之间高度重叠，不能把每个窗口视为独立样本；结果用于观察策略是否依赖少数年份，不用于保证未来收益。",
    }


def return_concentration_analysis(history, positions, cost_bps=10):
    """分解各自然年对全样本复合增长的贡献，并做单年归零敏感性检查。"""
    if len(history) != len(positions) or len(history) < 2:
        raise ValueError("行情与仓位序列长度不匹配或样本不足")
    yearly_factors = {}
    for i in range(1, len(history)):
        year = history[i]["date"][:4]
        daily_return = (history[i]["close"] / history[i-1]["close"] - 1.0) * positions[i-1]
        traded = abs(positions[i] - positions[i-1])
        factor = (1.0 + daily_return) * max(0.0, 1.0 - traded * cost_bps / 10000.0)
        yearly_factors[year] = yearly_factors.get(year, 1.0) * factor
    total_factor = 1.0
    for factor in yearly_factors.values():
        total_factor *= factor
    total_log_growth = sum(__import__("math").log(factor) for factor in yearly_factors.values() if factor > 0)
    rows = []
    for year, factor in sorted(yearly_factors.items()):
        log_growth = __import__("math").log(factor) if factor > 0 else None
        rows.append({
            "year": int(year),
            "return_pct": round((factor - 1.0) * 100.0, 2),
            "log_growth_contribution_pct": round(log_growth / total_log_growth * 100.0, 2) if log_growth is not None and total_log_growth != 0 else None,
            "full_period_return_if_year_flat_pct": round((total_factor / factor - 1.0) * 100.0, 2) if factor > 0 else None,
        })
    strongest = max(rows, key=lambda x: x["return_pct"])
    return {
        "method": "逐日按前一日收盘后仓位计算收益，并按单边成交额扣除成本；以自然年复合收益分解全样本对数增长贡献。单年归零情景仅将该年收益因子替换为1，其他年份保持不变，不代表真实可交易反事实。",
        "cost_bps": cost_bps,
        "full_period_return_pct": round((total_factor - 1.0) * 100.0, 2),
        "strongest_year": strongest["year"],
        "strongest_year_return_pct": strongest["return_pct"],
        "strongest_year_log_growth_contribution_pct": strongest["log_growth_contribution_pct"],
        "full_period_return_if_strongest_year_flat_pct": strongest["full_period_return_if_year_flat_pct"],
        "annual_contributions": rows,
        "caveat": "对数增长贡献占比可能因其他年份为负而超过100%；年度样本并非独立。单年归零仅用于识别收益集中度，不是重新运行策略或剔除该年市场路径。"
    }



def state_attribution_analysis(history, positions, cost_bps=10):
    """按前一日收盘后已知周期状态归因当日策略收益，并统计状态切换与换手。"""
    if len(history) != len(positions) or len(history) < 2:
        raise ValueError("行情与仓位序列长度不匹配或样本不足")
    states = [row.get("state", "未知") for row in history]
    buckets = {}
    transitions = {}
    for i in range(1, len(history)):
        state = states[i-1]
        bucket = buckets.setdefault(state, {"returns": [], "positions": [], "trades": [], "benchmark": []})
        index_return = history[i]["close"] / history[i-1]["close"] - 1.0
        traded = abs(positions[i] - positions[i-1])
        bucket["returns"].append((index_return * positions[i-1], traded))
        bucket["positions"].append(positions[i-1])
        bucket["trades"].append(traded)
        bucket["benchmark"].append((index_return, 0.0))
        if states[i] != states[i-1]:
            key = f"{states[i-1]}→{states[i]}"
            transitions[key] = transitions.get(key, 0) + 1
    rows = []
    for state, bucket in buckets.items():
        strat = _episode_stats(bucket["returns"], bucket["positions"], cost_bps)
        bench = _episode_stats(bucket["benchmark"], [1.0] * len(bucket["benchmark"]), 0)
        rows.append({
            "state": state,
            **strat,
            "benchmark_100pct_return_pct": bench["return_pct"],
            "excess_return_pct": round(strat["return_pct"] - bench["return_pct"], 2),
            "position_change_days": sum(1 for x in bucket["trades"] if x > 1e-12),
            "one_way_turnover_pct": round(sum(bucket["trades"]) * 100, 2),
            "estimated_cost_drag_pct": round(sum(bucket["trades"]) * cost_bps / 100.0, 2),
        })
    rows.sort(key=lambda x: x["days"], reverse=True)
    return {
        "method": "收益按前一交易日收盘后已知的周期状态归类；当日持有前一日仓位，收盘调仓成本归入前一日状态。基准为同状态日100%持有指数。状态标签为周期模型输出，不代表市场官方分类。",
        "cost_bps": cost_bps,
        "state_rows": rows,
        "transition_count": sum(transitions.values()),
        "transition_matrix": [{"transition": k, "count": v} for k, v in sorted(transitions.items(), key=lambda x: (-x[1], x[0]))],
        "caveat": "分组状态可能不连续，分组最大回撤不是连续持有回撤；交易成本拖累为按仓位变化额乘费率的近似归因，不能替代逐笔成交记录。",
    }



def state_episode_analysis(history, positions, cost_bps=10):
    """按每日收益实际承受的前一日周期状态，拆分连续状态片段。"""
    if len(history) != len(positions) or len(history) < 2:
        raise ValueError("行情与仓位序列长度不匹配或样本不足")
    episodes = []
    current_state = None
    current = []
    for i in range(1, len(history)):
        state = history[i-1]["state"]
        index_return = history[i]["close"] / history[i-1]["close"] - 1.0
        traded = abs(positions[i] - positions[i-1])
        item = (i, index_return * positions[i-1], traded, index_return, positions[i-1])
        if current and state != current_state:
            _append_state_episode(episodes, history, current_state, current, cost_bps)
            current = []
        current_state = state
        current.append(item)
    if current:
        _append_state_episode(episodes, history, current_state, current, cost_bps)
    worst = sorted(episodes, key=lambda x: x["strategy_return_pct"])[:10]
    best = sorted(episodes, key=lambda x: x["strategy_return_pct"], reverse=True)[:5]
    return {
        "method": "按当日收益实际承受的前一日收盘后周期状态，拆分连续不间断片段；策略收益含单边成本，基准为同期100%持有指数。",
        "cost_bps": cost_bps,
        "episode_count": len(episodes),
        "worst_strategy_episodes": worst,
        "best_strategy_episodes": best,
        "caveat": "片段收益是历史区间归因，不是独立样本；片段起止由周期模型状态切换定义，不能据此推断未来信号表现。"
    }


def _append_state_episode(episodes, history, state, items, cost_bps):
    strat_returns = [(x[1], x[2]) for x in items]
    benchmark_returns = [(x[3], 0.0) for x in items]
    exposures = [x[4] for x in items]
    turnover = sum(x[2] for x in items)
    strat = _episode_stats(strat_returns, exposures, cost_bps)
    bench = _episode_stats(benchmark_returns, [1.0] * len(benchmark_returns), 0)
    first_i, last_i = items[0][0], items[-1][0]
    episodes.append({
        "state": state,
        "start": history[first_i-1]["date"],
        "end": history[last_i]["date"],
        "days": len(items),
        "strategy_return_pct": strat["return_pct"],
        "benchmark_return_pct": bench["return_pct"],
        "excess_return_pct": round(strat["return_pct"] - bench["return_pct"], 2),
        "max_drawdown_pct": strat["max_drawdown_pct"],
        "average_exposure_pct": strat["average_exposure_pct"],
        "one_way_turnover_pct": round(turnover * 100, 2),
        "estimated_cost_drag_pct": round(turnover * cost_bps / 100.0, 2),
    })



def deep_tracking_progress_analysis(history, horizons=(20, 60, 120)):
    """按深跌跟踪阶段首次触及的反弹进度档，统计未来收益与路径回撤。"""
    if len(history) < 2:
        raise ValueError("历史行情不足")
    if any(h <= 0 for h in horizons):
        raise ValueError("前瞻观察窗口必须为正整数")
    bins = (
        ("初步反弹（0–1/3）", 0.0, 100.0 / 3.0),
        ("中段反弹（1/3–2/3）", 100.0 / 3.0, 200.0 / 3.0),
        ("接近确认（2/3–100%）", 200.0 / 3.0, 100.000001),
    )
    samples = {label: [] for label, _, _ in bins}
    episode_count = 0
    in_episode = False
    episode_seen = set()
    for i, row in enumerate(history):
        active = row.get("state") == "深跌跟踪"
        if active and not in_episode:
            episode_count += 1
            episode_seen = set()
        in_episode = active
        if not active:
            continue
        progress = row.get("rebound_progress_pct")
        if progress is None:
            continue
        for label, lower, upper in bins:
            if label in episode_seen or not (lower < progress <= upper if lower > 0 else lower <= progress < upper):
                continue
            episode_seen.add(label)
            samples[label].append((i, float(progress)))
            break

    rows = []
    for label, _, _ in bins:
        entries = samples[label]
        result = {"stage": label, "episode_samples": len(entries)}
        for horizon in horizons:
            outcomes = []
            for index, _ in entries:
                end = index + horizon
                if end >= len(history):
                    continue
                start_close = float(history[index]["close"])
                path = [float(x["close"]) for x in history[index:end + 1]]
                forward_return = path[-1] / start_close - 1.0
                peak = start_close
                max_drawdown = 0.0
                for close in path[1:]:
                    peak = max(peak, close)
                    max_drawdown = max(max_drawdown, 1.0 - close / peak)
                outcomes.append((forward_return, max_drawdown))
            result[f"forward_{horizon}d"] = {
                "samples": len(outcomes),
                "average_return_pct": round(sum(x[0] for x in outcomes) / len(outcomes) * 100, 2) if outcomes else None,
                "median_return_pct": round((sorted(x[0] for x in outcomes)[(len(outcomes)-1)//2] + sorted(x[0] for x in outcomes)[len(outcomes)//2]) / 2 * 100, 2) if outcomes else None,
                "positive_rate_pct": round(sum(x[0] > 0 for x in outcomes) / len(outcomes) * 100, 1) if outcomes else None,
                "average_max_drawdown_pct": round(sum(x[1] for x in outcomes) / len(outcomes) * 100, 2) if outcomes else None,
            }
        rows.append(result)
    return {
        "method": "每段连续深跌跟踪状态中，每个反弹进度档只取首次触及日；在该日收盘后观察未来20/60/120个交易日指数收益及路径最大回撤。信号日收盘后可知，未来收益从信号日收盘起算；不使用未来数据生成信号。",
        "episode_count": episode_count,
        "bins": rows,
        "caveat": "同一周期可能贡献多个进度档样本，且相邻周期的前瞻窗口可能重叠；样本数量是周期片段数而非独立统计样本。该分析是指数价格前瞻统计，不是策略净收益回测，也不构成仓位参数优化或未来收益保证。",
    }


def recovery_exposure_sensitivity(history, positions, cost_bps=10):
    """仅对回撤修复阶段设置仓位上限；基准策略保持不变，用于风险敏感性对照。"""
    closes = [x["close"] for x in history]
    scenarios = []
    baseline = portfolio_metrics(closes, positions, cost_bps)
    scenarios.append({"scenario": "原策略：回撤修复80%", **baseline,
                      "cagr_change_pp": 0.0, "max_drawdown_change_pp": 0.0})
    for cap in (0.60, 0.50, 0.40):
        adjusted = [min(p, cap) if history[i]["state"] == "回撤修复" else p
                    for i, p in enumerate(positions)]
        stats = portfolio_metrics(closes, adjusted, cost_bps)
        period_rows = []
        for label, start, end in (("开发段", "2010-01-01", "2019-12-31"),
                                  ("验证段", "2020-01-01", history[-1]["date"])):
            indices = [i for i, row in enumerate(history) if start <= row["date"] <= end]
            if len(indices) < 2:
                continue
            # 若区间首条行情就是全样本首日，则缺少前一交易日价格，不能计算该日收益；
            # 从第二条行情开始，且保留区间首个收益日前一日的价格与收盘后仓位。
            left, right = max(1, indices[0]), indices[-1]
            if right < left:
                continue
            part = _window_metrics(history, adjusted, left, right + 1, cost_bps)
            benchmark = _window_metrics(history, [1.0] * len(history), left, right + 1, 0)
            period_rows.append({
                "period": label,
                **part,
                "benchmark_100pct": {
                    "total_return_pct": benchmark["total_return_pct"],
                    "cagr_pct": benchmark["cagr_pct"],
                    "max_drawdown_pct": benchmark["max_drawdown_pct"],
                },
                "excess_return_pct": round(part["total_return_pct"] - benchmark["total_return_pct"], 2),
            })
        scenarios.append({
            "scenario": f"回撤修复仓位上限{int(cap*100)}%",
            **stats,
            "cagr_change_pp": round(stats["cagr_pct"] - baseline["cagr_pct"], 2),
            "max_drawdown_change_pp": round(stats["max_drawdown_pct"] - baseline["max_drawdown_pct"], 2),
            "period_breakdown": period_rows,
        })
    return {
        "method": "只在收盘后状态为回撤修复时，将该日目标仓位限制为指定上限；其他状态规则不变。仓位次日生效，成本统一按单边10bp。",
        "scenarios": scenarios,
        "caveat": "这是历史敏感性对照，不是优化后的独立样本外验证；不能仅凭历史结果认定某个上限未来更优。"
    }



def deep_tracking_position_sensitivity(history, baseline_positions, cost_bps=10):
    """仅替换深跌跟踪三档仓位；其余状态沿用正式策略，收盘信号次日生效。"""
    if len(history) != len(baseline_positions) or len(history) < 2:
        raise ValueError("历史行情与仓位序列长度不匹配或样本不足")
    closes = [float(row["close"]) for row in history]
    scenarios = (
        ("现行方案：10/20/30%", (0.10, 0.20, 0.30)),
        ("提前建仓：20/20/30%", (0.20, 0.20, 0.30)),
        ("均衡建仓：15/20/25%", (0.15, 0.20, 0.25)),
    )
    split_index = next((i for i, row in enumerate(history) if int(row["date"][:4]) >= 2020), None)
    if split_index is None or split_index < 1 or split_index >= len(history):
        raise ValueError("历史数据不足，无法按2020年切分开发段与验证段")

    period_specs = (
        ("开发段（至2019年）", 1, split_index),
        ("验证段（2020年至最新）", split_index, len(history)),
    )
    rows = []
    for label, tiers in scenarios:
        adjusted = list(baseline_positions)
        for i, row in enumerate(history):
            if row.get("state") != "深跌跟踪":
                continue
            progress = row.get("rebound_progress_pct")
            progress = 0.0 if progress is None else max(0.0, min(100.0, float(progress)))
            if progress <= 0.0:
                adjusted[i] = 0.0
            elif progress < 100.0 / 3.0:
                adjusted[i] = tiers[0]
            elif progress < 200.0 / 3.0:
                adjusted[i] = tiers[1]
            else:
                adjusted[i] = tiers[2]

        full = portfolio_metrics(closes, adjusted, cost_bps)
        period_rows = []
        for period_label, start, end in period_specs:
            result = _window_metrics(history, adjusted, start, end, cost_bps)
            benchmark = _window_metrics(history, [1.0] * len(history), start, end, 0)
            period_rows.append({
                "period": period_label,
                **result,
                "benchmark_100pct": {
                    "total_return_pct": benchmark["total_return_pct"],
                    "cagr_pct": benchmark["cagr_pct"],
                    "max_drawdown_pct": benchmark["max_drawdown_pct"],
                },
                "excess_return_pct": round(result["total_return_pct"] - benchmark["total_return_pct"], 2),
            })
        rows.append({
            "scenario": label,
            **full,
            "period_breakdown": period_rows,
        })
    benchmark_full = portfolio_metrics(closes, [1.0] * len(history), 0)
    return {
        "method": "只替换深跌跟踪状态的三档仓位，progress<=0仍为0%；其他周期状态完全沿用现行target_position。收盘后形成的仓位从下一交易日开始承担收益；统一单边10bp成本。开发段为2010–2019，验证段为2020年至最新；区间首个收益日保留前一交易日价格及已知仓位。",
        "scenarios": rows,
        "buy_and_hold_100pct_full_sample": benchmark_full,
        "caveat": "这是固定规则下的历史敏感性研究，不是独立前瞻样本外验证。开发段与验证段都曾被用于策略讨论；候选梯度不应仅凭历史结果直接替换正式规则。现金收益、税费、ETF跟踪误差未单独建模。",
    }



def rebound_failure_diagnostics(events, history):
    """比较候选反弹最终失败与正式确认的结构特征；仅使用事件终点可知数据。"""
    date_index = {row["date"]: i for i, row in enumerate(history)}
    groups = {"失败反弹": [], "正式确认": []}
    for event in events:
        result = event.get("result")
        group = "正式确认" if result == "正式确认" else "失败反弹" if result == "候选谷底被跌破" else None
        if group is None:
            continue
        trough = event.get("trough_close")
        peak = event.get("rebound_peak")
        start = event.get("rebound_start")
        end = event.get("confirmation_date") or event.get("end_date")
        if not trough or not peak or not start or not end:
            continue
        start_i, end_i = date_index.get(start), date_index.get(end)
        if start_i is None or end_i is None:
            continue
        duration = max(0, end_i - start_i)
        pullback = event.get("pullback_low")
        groups[group].append({
            "max_rebound_pct": (peak / trough - 1) * 100,
            "duration_days": duration,
            "pullback_from_peak_pct": (1 - pullback / peak) * 100 if pullback else None,
            "recovery75": bool(event.get("recovery75_date")),
        })
    output = {}
    for name, items in groups.items():
        n = len(items)
        def avg(key):
            values = [x[key] for x in items if x[key] is not None]
            return round(sum(values) / len(values), 2) if values else None
        output[name] = {
            "episodes": n,
            "average_max_rebound_pct": avg("max_rebound_pct"),
            "median_max_rebound_pct": round(sorted(x["max_rebound_pct"] for x in items)[(n-1)//2], 2) if n else None,
            "average_duration_trading_days": avg("duration_days"),
            "average_pullback_from_peak_pct": avg("pullback_from_peak_pct"),
            "recovery75_rate_pct": round(sum(x["recovery75"] for x in items) / n * 100, 1) if n else None,
        }
    return {
        "method": "以事件最终结果分组：候选谷底被跌破=失败反弹，突破原反弹高点=正式确认；比较反弹最大幅度、从反弹启动到事件终点的交易日数、回撤幅度及75%恢复信号。分组标签仅用于事后诊断，不可作为实时预测信号。",
        "groups": output,
        "caveat": "事件样本可能较少且同一大周期可能有多次反弹；描述性统计不能证明某个阈值具有预测能力。正式确认组天然包含较长存活的事件，存在结果分组偏差。",
    }



def rebound_landmark_validation(events, history, horizons=(5, 10, 20)):
    """在反弹启动后的固定交易日截面提取特征，预测其后才发生的事件结果。"""
    date_index = {row["date"]: i for i, row in enumerate(history)}
    closes = [float(row["close"]) for row in history]

    def mean(values):
        return sum(values) / len(values) if values else None

    def sma_at(index, window):
        if index + 1 < window:
            return None
        return mean(closes[index - window + 1:index + 1])

    records = []
    for event in events:
        result = event.get("result")
        label = "正式确认" if result == "正式确认" else "失败反弹" if result == "候选谷底被跌破" else None
        if label is None:
            continue
        start_i = date_index.get(event.get("rebound_start"))
        end_i = date_index.get(event.get("confirmation_date") or event.get("end_date"))
        trough = event.get("trough_close")
        if start_i is None or end_i is None or not trough or end_i <= start_i:
            continue
        for horizon in horizons:
            landmark_i = start_i + int(horizon)
            # 只纳入截面之后才出现最终结果的事件，避免把已知结果当作预测。
            if landmark_i >= end_i or landmark_i >= len(history):
                continue
            close = closes[landmark_i]
            peak = max(closes[start_i:landmark_i + 1])
            sma20 = sma_at(landmark_i, 20)
            sma20_prev = sma_at(landmark_i - 5, 20) if landmark_i >= 5 else None
            sma60 = sma_at(landmark_i, 60)
            records.append({
                "horizon_days": int(horizon),
                "label": label,
                "rebound_pct": (close / float(trough) - 1) * 100,
                "max_rebound_to_date_pct": (peak / float(trough) - 1) * 100,
                "pullback_from_peak_pct": (1 - close / peak) * 100 if peak else None,
                "close_vs_sma20_pct": (close / sma20 - 1) * 100 if sma20 else None,
                "sma20_slope_5d_pct": (sma20 / sma20_prev - 1) * 100 if sma20 and sma20_prev else None,
                "close_vs_sma60_pct": (close / sma60 - 1) * 100 if sma60 else None,
            })

    feature_keys = (
        "rebound_pct", "max_rebound_to_date_pct", "pullback_from_peak_pct",
        "close_vs_sma20_pct", "sma20_slope_5d_pct", "close_vs_sma60_pct",
    )
    landmark_rows = []
    for horizon in horizons:
        horizon_records = [x for x in records if x["horizon_days"] == int(horizon)]
        groups = {}
        for label in ("失败反弹", "正式确认"):
            subset = [x for x in horizon_records if x["label"] == label]
            groups[label] = {
                "episodes": len(subset),
                **{
                    key: round(mean([x[key] for x in subset if x[key] is not None]), 2)
                    if any(x[key] is not None for x in subset) else None
                    for key in feature_keys
                },
            }
        landmark_rows.append({
            "horizon_trading_days": int(horizon),
            "eligible_episodes": len(horizon_records),
            "groups": groups,
        })
    return {
        "method": "每个反弹启动后第N个交易日收盘作为观察截面；只纳入截面之后才失败或正式确认的事件。所有特征仅使用截面当日及之前收盘价；事件最终标签仅用于评估。均线使用收盘价简单移动平均。",
        "landmarks": landmark_rows,
        "feature_definitions": {
            "rebound_pct": "截面收盘价相对本次候选谷底涨幅",
            "max_rebound_to_date_pct": "截面前已出现的最高收盘价相对候选谷底涨幅",
            "pullback_from_peak_pct": "截面收盘价相对截面前最高收盘价回撤",
            "close_vs_sma20_pct": "截面收盘价相对20日均线偏离",
            "sma20_slope_5d_pct": "20日均线相对5个交易日前的变化",
            "close_vs_sma60_pct": "截面收盘价相对60日均线偏离",
        },
        "caveat": "这是小样本探索性、事后标签的时间截面比较，不是已校准预测模型；早期已结束的事件会被排除，因此不同截面的样本数不同。当前周期引擎只向历史记录提供收盘价，未纳入成交量特征。",
    }


def rebound_rule_confusion(events, history, horizons=(5, 10, 20)):
    """对固定候选规则作探索性混淆矩阵；不搜索最优阈值。"""
    date_index = {row["date"]: i for i, row in enumerate(history)}
    closes = [float(row["close"]) for row in history]

    def avg(values):
        return sum(values) / len(values) if values else None

    def sma(index, window):
        if index + 1 < window:
            return None
        return avg(closes[index-window+1:index+1])

    output = []
    for horizon in horizons:
        rows = []
        for event in events:
            result = event.get("result")
            if result not in ("正式确认", "候选谷底被跌破"):
                continue
            start = date_index.get(event.get("rebound_start"))
            end = date_index.get(event.get("confirmation_date") or event.get("end_date"))
            if start is None or end is None or start + int(horizon) >= end:
                continue
            i = start + int(horizon)
            m20, m60 = sma(i,20), sma(i,60)
            m20_old = sma(i-5,20) if i >= 5 else None
            if m20 is None or m60 is None or m20_old is None:
                continue
            close = closes[i]
            vs60 = (close/m60-1)*100
            slope = (m20/m20_old-1)*100 if m20_old else 0
            # 固定观察规则：中期趋势位置明显转强，且短中期均线斜率为正。
            predicted = vs60 >= 8.0 and slope > 2.0
            actual = result == "正式确认"
            rows.append({"predicted_confirmed": predicted, "actual_confirmed": actual,
                         "close_vs_sma60_pct": round(vs60,2), "sma20_slope_5d_pct":round(slope,2)})
        tp=sum(x["predicted_confirmed"] and x["actual_confirmed"] for x in rows)
        fp=sum(x["predicted_confirmed"] and not x["actual_confirmed"] for x in rows)
        fn=sum((not x["predicted_confirmed"]) and x["actual_confirmed"] for x in rows)
        tn=sum((not x["predicted_confirmed"]) and not x["actual_confirmed"] for x in rows)
        n=len(rows)
        output.append({
            "horizon_trading_days":int(horizon),"episodes":n,
            "rule":"收盘价高于MA60至少8%，且MA20近5日斜率大于2%，判为反转候选",
            "confusion":{"true_positive":tp,"false_positive":fp,"false_negative":fn,"true_negative":tn},
            "precision_pct":round(tp/(tp+fp)*100,1) if tp+fp else None,
            "recall_pct":round(tp/(tp+fn)*100,1) if tp+fn else None,
            "specificity_pct":round(tn/(tn+fp)*100,1) if tn+fp else None,
            "accuracy_pct":round((tp+tn)/n*100,1) if n else None,
            "predicted_candidate_count":tp+fp,
        })
    return {
        "method":"固定阈值探索，不在本样本内寻优：收盘价相对MA60偏离≥8%，且MA20近5个交易日斜率>2%时提示反转候选。标签为之后是否正式确认。指标为同一历史样本上的描述性混淆矩阵，不是样本外预测表现。",
        "thresholds":{"close_vs_sma60_pct_min":8.0,"sma20_slope_5d_pct_min":2.0},
        "results":output,
        "caveat":"样本仅十余个事件且存在同一周期相关性；准确率、精确率、召回率不稳定，不得直接作为实盘买卖或仓位规则。需积累更多事件并进行按时间切分验证。",
    }


def rebound_event_time_split_validation(events, history, horizon=10, train_fraction=0.70):
    """每个反弹事件只取一个截面，并按事件时间顺序留出后段样本。"""
    date_index = {row["date"]: i for i, row in enumerate(history)}
    closes = [float(row["close"]) for row in history]

    def mean(values):
        return sum(values) / len(values) if values else None

    def sma(index, window):
        if index + 1 < window:
            return None
        return mean(closes[index-window+1:index+1])

    records = []
    for event in events:
        result = event.get("result")
        if result not in ("正式确认", "候选谷底被跌破"):
            continue
        start = date_index.get(event.get("rebound_start"))
        end_date = event.get("confirmation_date") or event.get("end_date")
        end = date_index.get(end_date)
        if start is None or end is None or start + int(horizon) >= end:
            continue
        i = start + int(horizon)
        m20, m60 = sma(i, 20), sma(i, 60)
        m20_old = sma(i-5, 20) if i >= 5 else None
        if m20 is None or m60 is None or m20_old is None:
            continue
        close = closes[i]
        vs60 = (close/m60-1)*100
        slope = (m20/m20_old-1)*100 if m20_old else 0.0
        path = closes[start:i+1]
        peak_value = max(path)
        peak_pos = max(j for j, value in enumerate(path) if value == peak_value)
        post_peak = path[peak_pos:]
        pullback_low = min(post_peak) if len(post_peak) > 1 else None
        pullback_depth = (1-close/peak_value)*100 if peak_value else None
        # trough_close is fixed before rebound_start by the cycle engine; use the
        # recorded start close as an additional fully observable reference.
        known_trough = float(event["trough_close"]) if event.get("trough_close") else None
        start_close = float(history[start]["close"])
        higher_low = (pullback_low/known_trough-1)*100 if pullback_low is not None and known_trough else None
        low_vs_start = (pullback_low/start_close-1)*100 if pullback_low is not None and start_close else None
        recovery_from_low = (close/pullback_low-1)*100 if pullback_low is not None and pullback_low else None
        recovery_50 = bool(pullback_low is not None and close >= pullback_low + 0.50*(peak_value-pullback_low))
        recovery_75 = bool(pullback_low is not None and close >= pullback_low + 0.75*(peak_value-pullback_low))
        reclaimed_start = close > start_close
        structure_combo = bool(higher_low is not None and higher_low > 0 and recovery_50 and reclaimed_start)
        forward = {}
        for forward_horizon in (20, 40, 60):
            forward_end = i + forward_horizon
            if forward_end < len(closes):
                forward_path = closes[i:forward_end + 1]
                running_peak = forward_path[0]
                worst_drawdown = 0.0
                for forward_close in forward_path[1:]:
                    running_peak = max(running_peak, forward_close)
                    worst_drawdown = min(worst_drawdown, (forward_close / running_peak - 1) * 100)
                forward[f"{forward_horizon}d"] = {
                    "return_pct": round((forward_path[-1] / forward_path[0] - 1) * 100, 2),
                    "max_favorable_excursion_pct": round((max(forward_path) / forward_path[0] - 1) * 100, 2),
                    "max_adverse_drawdown_pct": round(worst_drawdown, 2),
                }
            else:
                forward[f"{forward_horizon}d"] = None
        records.append({
            "rebound_start": event.get("rebound_start"),
            "landmark_date": history[i]["date"],
            "outcome_date": end_date,
            "days_from_signal_to_outcome": end-i,
            "actual_confirmed": result == "正式确认",
            "predicted_confirmed": vs60 >= 8.0 and slope > 2.0,
            "close_vs_sma60_pct": round(vs60, 2),
            "sma20_slope_5d_pct": round(slope, 2),
            "pullback_observed": pullback_low is not None,
            "pullback_depth_pct": round(pullback_depth, 2) if pullback_depth is not None else None,
            "pullback_low_vs_trough_pct": round(higher_low, 2) if higher_low is not None else None,
            "pullback_low_vs_rebound_start_pct": round(low_vs_start, 2) if low_vs_start is not None else None,
            "recovery_from_pullback_low_pct": round(recovery_from_low, 2) if recovery_from_low is not None else None,
            "reclaimed_rebound_start_close": reclaimed_start,
            "recovered_50pct_of_pullback": recovery_50,
            "recovered_75pct_of_pullback": recovery_75,
            "structure_combo_candidate": structure_combo,
            "forward_performance": forward,
        })

    records.sort(key=lambda x: x["rebound_start"])
    split_at = int(len(records) * train_fraction)
    if len(records) >= 2:
        split_at = min(max(1, split_at), len(records)-1)
    else:
        split_at = len(records)

    def summarize(subset):
        tp=sum(x["predicted_confirmed"] and x["actual_confirmed"] for x in subset)
        fp=sum(x["predicted_confirmed"] and not x["actual_confirmed"] for x in subset)
        fn=sum((not x["predicted_confirmed"]) and x["actual_confirmed"] for x in subset)
        tn=sum((not x["predicted_confirmed"]) and not x["actual_confirmed"] for x in subset)
        n=len(subset)
        leads=[x["days_from_signal_to_outcome"] for x in subset]
        return {
            "episodes":n,
            "date_range":{
                "first_rebound_start":subset[0]["rebound_start"] if n else None,
                "last_rebound_start":subset[-1]["rebound_start"] if n else None,
            },
            "confusion":{"true_positive":tp,"false_positive":fp,"false_negative":fn,"true_negative":tn},
            "precision_pct":round(tp/(tp+fp)*100,1) if tp+fp else None,
            "recall_pct":round(tp/(tp+fn)*100,1) if tp+fn else None,
            "specificity_pct":round(tn/(tn+fp)*100,1) if tn+fp else None,
            "accuracy_pct":round((tp+tn)/n*100,1) if n else None,
            "average_days_signal_to_outcome":round(mean(leads),1) if leads else None,
        }

    train, test = records[:split_at], records[split_at:]

    def structure_groups(subset):
        result = {}
        for label, confirmed in (("失败反弹", False), ("正式确认", True)):
            group = [x for x in subset if x["actual_confirmed"] == confirmed]
            def avg(key):
                values = [x[key] for x in group if x.get(key) is not None]
                return round(mean(values), 2) if values else None
            result[label] = {
                "episodes": len(group),
                "pullback_observed_count": sum(x["pullback_observed"] for x in group),
                "recovered_50pct_count": sum(x["recovered_50pct_of_pullback"] for x in group),
                "recovered_75pct_count": sum(x["recovered_75pct_of_pullback"] for x in group),
                "reclaimed_rebound_start_count": sum(x["reclaimed_rebound_start_close"] for x in group),
                "structure_combo_candidate_count": sum(x["structure_combo_candidate"] for x in group),
                "average_pullback_depth_pct": avg("pullback_depth_pct"),
                "average_pullback_low_vs_trough_pct": avg("pullback_low_vs_trough_pct"),
                "average_pullback_low_vs_rebound_start_pct": avg("pullback_low_vs_rebound_start_pct"),
                "average_recovery_from_pullback_low_pct": avg("recovery_from_pullback_low_pct"),
            }
        return result

    def forward_groups(subset, key, positive_label, negative_label):
        grouped = {}
        for label, predicate in (
            (positive_label, lambda x: bool(x.get(key))),
            (negative_label, lambda x: not bool(x.get(key))),
        ):
            group = [x for x in subset if predicate(x)]
            horizons = {}
            for horizon_label in ("20d", "40d", "60d"):
                rows = [x["forward_performance"].get(horizon_label) for x in group
                        if x["forward_performance"].get(horizon_label) is not None]
                horizons[horizon_label] = {
                    "episodes": len(rows),
                    "average_return_pct": round(mean([x["return_pct"] for x in rows]), 2) if rows else None,
                    "average_max_favorable_excursion_pct": round(mean([x["max_favorable_excursion_pct"] for x in rows]), 2) if rows else None,
                    "average_max_adverse_drawdown_pct": round(mean([x["max_adverse_drawdown_pct"] for x in rows]), 2) if rows else None,
                }
            grouped[label] = {"episodes": len(group), "horizons": horizons}
        return grouped

    return {
        "method":"每个反弹事件只取启动后第10个交易日一个截面；按反弹启动日期排序，前70%作为早期段，后30%作为时间留出段。新增结构特征仅用截面及之前收盘价；候选谷底在反弹启动前已固定，另以反弹启动收盘价作可观察基准。新增组合条件为回撤低点高于候选谷底、收复至少50%回撤区间且重新站上反弹启动收盘价。前瞻表现从第10日截面收盘起算，20/40/60交易日窗口分别报告样本覆盖、期末收益、最大有利波动及最大不利回撤；不完整窗口不补值。",
        "horizon_trading_days":int(horizon),
        "total_eligible_episodes":len(records),
        "train":summarize(train),
        "test":summarize(test),
        "train_structure_by_outcome":structure_groups(train),
        "test_structure_by_outcome":structure_groups(test),
        "forward_performance_by_outcome":forward_groups(records, "actual_confirmed", "正式确认", "失败反弹"),
        "forward_performance_by_structure_combo":forward_groups(records, "structure_combo_candidate", "组合候选", "非组合候选"),
        "records":records,
        "caveat":"事件级时间留出比重复窗口统计更严格，但样本仍很小；训练段也未用于拟合参数，测试段指标只作初步稳定性检查。平均信号至结果天数是事件结果出现的间隔，不代表实际可兑现收益或完全可交易的预警提前量。",
    }


def position_stability_analysis(history, baseline_positions, cost_bps=10, buffer_points=0.5, confirm_days=2):
    """Compare deep-tracking tier transition rules; research only, never changes target_position()."""
    if len(history) != len(baseline_positions) or len(history) < 2:
        raise ValueError("历史行情与仓位序列长度不匹配或样本不足")
    if buffer_points < 0 or confirm_days < 1:
        raise ValueError("缓冲区间和确认天数参数无效")
    edges = (100.0 / 3.0, 200.0 / 3.0)

    def raw_tier(progress):
        progress = 0.0 if progress is None else max(0.0, min(100.0, float(progress)))
        if progress <= 0.0:
            return 0.0
        if progress < edges[0]:
            return 0.10
        if progress < edges[1]:
            return 0.20
        return 0.30

    # A: frozen, stateless current rule; B: both upgrades and downgrades require
    # two consecutive closes; C: 0.5 percentage-point hysteresis around tier edges.
    a_positions = list(baseline_positions)
    b_positions = []
    c_positions = []
    b_current = 0.0
    b_candidate = None
    b_streak = 0
    c_current = 0.0
    in_deep = False
    for row, base in zip(history, baseline_positions):
        if row.get("state") != "深跌跟踪":
            b_positions.append(base)
            c_positions.append(base)
            b_current, b_candidate, b_streak = 0.0, None, 0
            c_current, in_deep = 0.0, False
            continue
        progress = row.get("rebound_progress_pct")
        desired = raw_tier(progress)
        # B: initialize a new deep-tracking episode at zero; every tier change
        # (including 0->10) needs confirm_days consecutive closes.
        if not in_deep:
            b_current, b_candidate, b_streak = 0.0, None, 0
            c_current = 0.0
            in_deep = True
        if desired == b_current:
            b_candidate, b_streak = None, 0
        else:
            if desired == b_candidate:
                b_streak += 1
            else:
                b_candidate, b_streak = desired, 1
            if b_streak >= confirm_days:
                b_current = desired
                b_candidate, b_streak = None, 0
        b_positions.append(b_current)

        # C: immediate 0->10 entry, but tier changes at edges have a symmetric
        # buffer in rebound-progress percentage points (not index-price percent).
        p = 0.0 if progress is None else max(0.0, min(100.0, float(progress)))
        if p <= 0:
            c_current = 0.0
        elif c_current <= 0.0:
            c_current = 0.10
        elif c_current == 0.10:
            if p >= edges[0] + buffer_points:
                c_current = 0.20
        elif c_current == 0.20:
            if p < edges[0] - buffer_points:
                c_current = 0.10
            elif p >= edges[1] + buffer_points:
                c_current = 0.30
        elif c_current == 0.30 and p < edges[1] - buffer_points:
            c_current = 0.20
        c_positions.append(c_current)

    scenarios = (
        ("A 现行单日切换", a_positions),
        (f"B 连续{confirm_days}日确认", b_positions),
        (f"C ±{buffer_points:g}个百分点缓冲", c_positions),
    )
    rows = []
    for name, positions in scenarios:
        stats = portfolio_metrics([float(x["close"]) for x in history], positions, cost_bps)
        deep_changes = 0
        deep_turnover = 0.0
        deep_days = 0
        for i in range(1, len(history)):
            if history[i].get("state") == "深跌跟踪" and history[i-1].get("state") == "深跌跟踪":
                deep_days += 1
                delta = abs(positions[i] - positions[i-1])
                deep_turnover += delta
                deep_changes += delta > 1e-12
        rows.append({
            "scenario": name,
            **stats,
            "deep_tracking_position_change_count": int(deep_changes),
            "deep_tracking_one_way_turnover_pct": round(deep_turnover * 100, 2),
            "deep_tracking_sessions": deep_days,
            "latest_target_position_pct": round(positions[-1] * 100, 1),
        })
    return {
        "method": "只对深跌跟踪的0/10/20/30%档位切换做稳定性对照；其他周期阶段沿用正式策略。A为现行单日档位；B为升档和降档均需连续2个交易日满足；C在1/3与2/3反弹完成度边界两侧设置±0.5个百分点滞回带，0→10%仍即时。收盘后信号次日生效，统一单边10bp成本。",
        "buffer_points": buffer_points,
        "confirm_days": confirm_days,
        "scenarios": rows,
        "formal_rule_changed": False,
        "caveat": "B/C均为研究对照，不参与current_target_position_pct计算，不替代正式规则。全历史回放存在规则讨论与样本反复检视，不能视为独立样本外验证；成本为单边10bp假设，现金收益、税费及ETF跟踪误差未单独建模。",
    }

def run_strategy(rows):
    cycle = run(rows, include_history=True)
    history = cycle["daily_history"]
    closes = [x["close"] for x in history]
    positions = [target_position(x) for x in history]
    # Dashboard headline uses the project standard one-way 10bp cost assumption.
    strategy_stats = portfolio_metrics(closes, positions, one_way_cost_bps=10)
    buy_hold = portfolio_metrics(closes, [1.0] * len(closes))
    cost_sensitivity = [portfolio_metrics(closes, positions, bps) for bps in (2, 5, 10, 20)]
    latest = history[-1]
    regimes = regime_analysis(history, positions, cost_bps=10)
    split_validation = split_period_validation(history, positions, split_year=2020)
    rolling_stability = rolling_stability_analysis(history, positions, cost_bps=10, rolling_years=3)
    return_concentration = return_concentration_analysis(history, positions, cost_bps=10)
    state_attribution = state_attribution_analysis(history, positions, cost_bps=10)
    state_episodes = state_episode_analysis(history, positions, cost_bps=10)
    recovery_sensitivity = recovery_exposure_sensitivity(history, positions, cost_bps=10)
    deep_tracking_progress = deep_tracking_progress_analysis(history)
    deep_tracking_sensitivity = deep_tracking_position_sensitivity(history, positions, cost_bps=10)
    position_stability = position_stability_analysis(history, positions, cost_bps=10)
    rebound_diagnostics = rebound_failure_diagnostics(cycle["events"], history)
    rebound_landmarks = rebound_landmark_validation(cycle["events"], history)
    rebound_rule_metrics = rebound_rule_confusion(cycle["events"], history)
    rebound_time_split = rebound_event_time_split_validation(cycle["events"], history)
    return {
        "version": "Position Strategy V1.0",
        "data_start": cycle["data_start"],
        "data_end": cycle["data_end"],
        "trading_days": cycle["trading_days"],
        "cycle_state": cycle["state"],
        "current_target_position_pct": round(positions[-1] * 100, 1),
        "current_stage_rule": {
            "正常观察": "0%",
            "深跌跟踪": "0–30%，分三档10/20/30%建仓；反弹达到20%时转入60%",
            "超跌反弹": "60%",
            "回撤修复": "80%",
            "确认后跟踪": "回撤不足5%为100%；5/10/15%回撤阶梯降至80/60/30%；20%回撤降至0%并进入新周期",
        }[cycle["state"]],
        "latest_post_confirmation_drawdown_pct": latest.get("post_confirmation_drawdown_pct"),
        "strategy": strategy_stats,
        "headline_cost_basis": "单边10bp；主指标与成本敏感性中的10bp情景保持一致",
        "buy_and_hold_100pct": buy_hold,
        "cost_sensitivity": cost_sensitivity,
        "regime_analysis": regimes,
        "split_validation": split_validation,
        "rolling_stability": rolling_stability,
        "return_concentration": return_concentration,
        "state_attribution": state_attribution,
        "state_episodes": state_episodes,
        "recovery_exposure_sensitivity": recovery_sensitivity,
        "deep_tracking_progress_analysis": deep_tracking_progress,
        "deep_tracking_position_sensitivity": deep_tracking_sensitivity,
        "position_stability_analysis": position_stability,
        "rebound_failure_diagnostics": rebound_diagnostics,
        "rebound_landmark_validation": rebound_landmarks,
        "rebound_rule_confusion": rebound_rule_metrics,
        "rebound_event_time_split": rebound_time_split,
        "comparison_note": "仓位在收盘后确定，下一交易日生效。成本敏感性按每100%单边成交额分别扣除2/5/10/20个基点；这是综合成本假设，不等同于真实券商费率。现金收益未计入，税费及ETF跟踪误差未单独建模。回放为规则检验，不是未来收益预测。",
    }

def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV
    print(json.dumps(run_strategy(load_rows(path)), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
