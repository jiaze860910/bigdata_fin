#!/usr/bin/env python3
"""创业板完整大周期研究版（独立实验，不接入正式仓位/六阶段/定时任务）。

双轨输出：
1) retrospective_cycles：百分比 ZigZag 仅用于事后标注主要拐点，包含确认日期；
2) walk_forward_states：每个已完成周只使用截至该周的数据，记录趋势状态、预警和确认。
不把事后拐点日期冒充实时可识别日期。
"""
from __future__ import annotations
import argparse
import csv
import json
from datetime import date, timedelta
from pathlib import Path
from statistics import mean, median
from cyb_bottom_formation import bottom_formation_experiment, second_retest_structure_audit, regime_context_audit, stage_transition_sequence_audit, stage_transition_robustness_audit
from cyb_bottom_reversal import bottom_reversal_state_machine_audit
from cyb_dual_path_cycle import dual_path_cycle_audit, causal_dual_path_replay, confirmation_quality_audit
from cyb_lifecycle_audit import full_cycle_lifecycle_audit
from cyb_monthly_ema_fan import monthly_ema_fan_audit, monthly_fan_weekly_gate_audit, monthly_fan_walk_forward_audit, monthly_fan_three_path_audit
from cyb_event_level_audit import event_level_recovery_audit, bottom_candidate_precondition_audit, bottom_candidate_lifecycle_audit, bottom_candidate_exit_classification_audit, bottom_candidate_exit_robustness_audit
from cyb_weekly_monthly_cross_layer import weekly_monthly_cross_layer_audit
from cyb_cross_layer_oos import chronological_cross_layer_validation
from cyb_leave_one_cycle_out import leave_one_cycle_out_validation
from cyb_monthly_direction_lock import monthly_candidate_direction_lock_replay
from cyb_four_scheme_ablation import four_scheme_incremental_ablation
from cyb_direction_lock_start_sensitivity import direction_lock_start_date_sensitivity
from cyb_direction_lock_persistence import historical_checkpoint_audit
from cyb_targeted_confirmation_contrast import targeted_confirmation_contrast
from cyb_trend_momentum_maturity import trend_momentum_maturity_audit
from cyb_trend_momentum_divergence import trend_momentum_divergence_audit
from cyb_dual_recovery_paths import dual_recovery_path_audit
from cyb_midcycle_reacceleration import midcycle_reacceleration_audit
from cyb_top_bear_transition import top_bear_transition_audit
from cyb_top_risk_causal import causal_top_risk_replay
from cyb_top_auxiliary_factors import causal_auxiliary_top_risk_audit
from cyb_top_data_quality import volume_data_audit

DEFAULT_CSV = Path("real_data/01_指数数据/cyb_index_daily.csv")
DEFAULT_OUTPUT = Path("research/cyb_major_cycle_research.json")
START_DATE = date(2013, 1, 1)


def load_daily(path: Path):
    by_date = {}
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or not {"date", "close"}.issubset(reader.fieldnames):
            raise ValueError("CSV必须包含date、close字段")
        for n, row in enumerate(reader, 2):
            try:
                d = date.fromisoformat(row["date"][:10])
                c = float(row["close"].replace(",", ""))
            except Exception as exc:
                raise ValueError(f"第{n}行无效：{exc}") from exc
            if c <= 0:
                raise ValueError(f"第{n}行收盘价必须大于0")
            if d in by_date and by_date[d] != c:
                raise ValueError(f"日期重复且收盘价冲突：{d}")
            by_date[d] = c
    rows = sorted(by_date.items())
    if len(rows) < 260:
        raise ValueError("历史数据不足260个交易日")
    return rows



def load_daily_ohlc(path: Path):
    """读取事件研究所需的日线OHLC；主周期引擎仍使用原有(date, close)输入。"""
    output = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"date", "high", "low", "close"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("OHLC CSV必须包含date、high、low、close字段")
        for n, row in enumerate(reader, 2):
            try:
                d = date.fromisoformat(row["date"][:10])
                close = float(row["close"].replace(",", ""))
                high = float(row["high"].replace(",", ""))
                low = float(row["low"].replace(",", ""))
            except Exception as exc:
                raise ValueError(f"第{n}行OHLC无效：{exc}") from exc
            if low <= 0 or high < low or not low <= close <= high:
                raise ValueError(f"第{n}行OHLC价格关系无效")
            output.append((d, close, high, low))
    return sorted(output, key=lambda x: x[0])


def load_daily_ohlcv(path: Path):
    """读取月度顶部辅助因子研究所需OHLCV；不改变主引擎数据输入。"""
    output = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"date", "open", "high", "low", "close", "volume"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("OHLCV CSV必须包含date/open/high/low/close/volume字段")
        for n, row in enumerate(reader, 2):
            try:
                d = date.fromisoformat(row["date"][:10])
                values = [float(row[k].replace(",", "")) for k in ("open","high","low","close","volume")]
            except Exception as exc:
                raise ValueError(f"第{n}行OHLCV无效：{exc}") from exc
            op, high, low, close, volume = values
            if low <= 0 or high < low or not low <= close <= high or volume < 0:
                raise ValueError(f"第{n}行OHLCV价格或成交量关系无效")
            output.append((d, op, high, low, close, volume))
    return sorted(output, key=lambda x: x[0])


def weekly_bars(rows):
    """每个ISO周仅保留该周最后一个实际交易日的收盘价。"""
    grouped = {}
    for d, close in rows:
        iso = d.isocalendar()
        grouped[(iso.year, iso.week)] = (d, float(close))
    return [v for _, v in sorted(grouped.items())]


def sma(values, n):
    return mean(values[-n:]) if len(values) >= n else None


def retrospective_pivots(weekly, reversal_pct):
    """确认式ZigZag：极值日期与后来达到反向幅度的确认日期分开记录。"""
    if not 0 < reversal_pct < 1:
        raise ValueError("reversal_pct必须在0和1之间")
    pivots = []
    direction = None
    extreme_i = 0
    high_i = low_i = 0
    high = low = weekly[0][1]
    for i in range(1, len(weekly)):
        d, c = weekly[i]
        if c > high:
            high, high_i = c, i
        if c < low:
            low, low_i = c, i
        if direction is None:
            if c >= low * (1 + reversal_pct):
                pivots.append({"type": "trough", "date": weekly[low_i][0].isoformat(),
                               "price": round(low, 3), "confirmed_date": d.isoformat(),
                               "confirmation_price": round(c, 3)})
                direction, extreme_i = "up", i
                high, high_i = c, i
            elif c <= high * (1 - reversal_pct):
                pivots.append({"type": "peak", "date": weekly[high_i][0].isoformat(),
                               "price": round(high, 3), "confirmed_date": d.isoformat(),
                               "confirmation_price": round(c, 3)})
                direction, extreme_i = "down", i
                low, low_i = c, i
        elif direction == "up":
            if c > high:
                high, high_i = c, i
            elif c <= high * (1 - reversal_pct):
                pivots.append({"type": "peak", "date": weekly[high_i][0].isoformat(),
                               "price": round(high, 3), "confirmed_date": d.isoformat(),
                               "confirmation_price": round(c, 3)})
                direction, low, low_i = "down", c, i
        else:
            if c < low:
                low, low_i = c, i
            elif c >= low * (1 + reversal_pct):
                pivots.append({"type": "trough", "date": weekly[low_i][0].isoformat(),
                               "price": round(low, 3), "confirmed_date": d.isoformat(),
                               "confirmation_price": round(c, 3)})
                direction, high, high_i = "up", c, i
    # 当前未完成的末端极值不算已确认拐点
    return pivots


def pair_cycles(pivots, start_date=START_DATE):
    """按严格的谷底→顶部→后续谷底顺序配对；未入选的前置波段谷底也必须更新锚点。"""
    cycles, trough = [], None
    for p in pivots:
        if p["type"] == "trough":
            if trough is not None and cycles and cycles[-1].get("end_trough") is None:
                cycles[-1]["end_trough"] = p
            # 无论是否已到研究起点，都更新最近谷底，避免沿用过时的前置锚点。
            trough = p
        elif p["type"] == "peak" and trough is not None:
            if date.fromisoformat(p["date"]) >= start_date:
                cycles.append({"start_trough": trough, "peak": p, "end_trough": None})
    result = []
    for i, c in enumerate(cycles, 1):
        a, b, z = c["start_trough"], c["peak"], c["end_trough"]
        result.append({
            "cycle_no": i, "start_trough": a, "peak": b, "end_trough": z,
            "rise_pct": round((b["price"] / a["price"] - 1) * 100, 2),
            "drawdown_to_end_pct": round((z["price"] / b["price"] - 1) * 100, 2) if z else None,
            "status": "completed" if z else "peak_confirmed_end_trough_pending"
        })
    return result


def peak_regime_diagnostics(weekly, pivots):
    """在事后峰值日期读取当时可得的周线均线结构；只诊断，不改写ZigZag拐点。"""
    index_by_date = {d.isoformat(): i for i, (d, _) in enumerate(weekly)}
    closes = [float(c) for _, c in weekly]
    output = []
    for pivot in pivots:
        if pivot["type"] != "peak" or pivot["date"] not in index_by_date:
            continue
        i = index_by_date[pivot["date"]]
        hist = closes[:i + 1]
        ma20, ma40, ma60 = sma(hist, 20), sma(hist, 40), sma(hist, 60)
        prev20 = sma(hist[:-4], 20) if len(hist) >= 24 else None
        prev40 = sma(hist[:-4], 40) if len(hist) >= 44 else None
        prev60 = sma(hist[:-4], 60) if len(hist) >= 64 else None
        ready = all(x is not None for x in (ma20, ma40, ma60, prev20, prev40, prev60))
        price_above_ma40 = bool(ready and pivot["price"] > ma40)
        ma40_above_ma60 = bool(ready and ma40 > ma60)
        ma40_rising = bool(ready and ma40 > prev40)
        ma60_rising = bool(ready and ma60 > prev60)
        strong_long_term = bool(price_above_ma40 and ma40_above_ma60 and ma40_rising and ma60_rising)
        output.append({
            "peak_date": pivot["date"], "peak_price": pivot["price"],
            "ma20": round(ma20, 3) if ma20 is not None else None,
            "ma40": round(ma40, 3) if ma40 is not None else None,
            "ma60": round(ma60, 3) if ma60 is not None else None,
            "ma20_4w_change_pct": round((ma20 / prev20 - 1) * 100, 2) if ma20 is not None and prev20 else None,
            "ma40_4w_change_pct": round((ma40 / prev40 - 1) * 100, 2) if ma40 is not None and prev40 else None,
            "ma60_4w_change_pct": round((ma60 / prev60 - 1) * 100, 2) if ma60 is not None and prev60 else None,
            "price_above_ma40": price_above_ma40 if ready else None,
            "ma40_above_ma60": ma40_above_ma60 if ready else None,
            "ma40_rising_4w": ma40_rising if ready else None,
            "ma60_rising_4w": ma60_rising if ready else None,
            "strong_long_term_structure": strong_long_term if ready else None,
            "diagnostic_ready": ready
        })
    return output



def cycle_duration_diagnostics(cycles):
    """事后诊断谷底至顶部持续时间；不得作为实时确认信号。"""
    output = []
    for cycle in cycles:
        trough = cycle["start_trough"]
        peak = cycle["peak"]
        days = (date.fromisoformat(peak["date"]) -
                date.fromisoformat(trough["date"])).days
        weeks = round(days / 7, 2)
        end_trough = cycle.get("end_trough")
        post_peak_drawdown = (
            round((end_trough["price"] / peak["price"] - 1) * 100, 2)
            if end_trough else None
        )
        output.append({
            "cycle_no": cycle["cycle_no"],
            "start_trough_date": trough["date"],
            "peak_date": peak["date"],
            "end_trough_date": end_trough["date"] if end_trough else None,
            "trough_to_peak_days": days,
            "trough_to_peak_weeks": weeks,
            "rise_pct": cycle["rise_pct"],
            "passes_26_week_duration": weeks >= 26,
            "passes_39_week_duration": weeks >= 39,
            "passes_52_week_duration": weeks >= 52,
            "post_peak_drawdown_pct": post_peak_drawdown,
            "retrospective_only": True
        })
    return output



def historical_cycle_label_audit(research):
    """跨阈值历史标签审计；保守分类，低支持度或指标冲突时保留未定。"""
    records = {}
    threshold_names = list(research.keys())
    for threshold, result in research.items():
        for cycle in result.get("cycles", []):
            start = cycle["start_trough"]["date"]
            peak = cycle["peak"]["date"]
            key = (start, peak)
            item = records.setdefault(key, {
                "start_trough_date": start,
                "peak_date": peak,
                "thresholds_supporting": [],
                "observations": []
            })
            item["thresholds_supporting"].append(threshold)
            diag = next((x for x in result.get("duration_diagnostics", [])
                         if x["start_trough_date"] == start and x["peak_date"] == peak), {})
            item["observations"].append({
                "threshold": threshold,
                "duration_weeks": diag.get("trough_to_peak_weeks"),
                "rise_pct": cycle.get("rise_pct"),
                "post_peak_drawdown_pct": diag.get("post_peak_drawdown_pct"),
                "peak_confirmed_date": cycle.get("peak", {}).get("confirmed_date"),
                "end_trough_date": cycle.get("end_trough", {}).get("date")
                    if cycle.get("end_trough") else None,
                "end_trough_confirmed_date": cycle.get("end_trough", {}).get("confirmed_date")
                    if cycle.get("end_trough") else None
            })

    output = []
    total = len(threshold_names)
    majority_support = total // 2 + 1
    for item in records.values():
        obs = item["observations"]
        durations = [x["duration_weeks"] for x in obs if x["duration_weeks"] is not None]
        rises = [x["rise_pct"] for x in obs if x["rise_pct"] is not None]
        drawdowns = [x["post_peak_drawdown_pct"] for x in obs
                     if x["post_peak_drawdown_pct"] is not None]
        support = len(item["thresholds_supporting"])
        closed_count = sum(1 for x in obs if x.get("end_trough_date"))
        end_dates = sorted({x["end_trough_date"] for x in obs if x.get("end_trough_date")})
        if closed_count == 0:
            completion_status = "peak_confirmed_end_trough_pending"
        elif closed_count < len(obs):
            completion_status = "thresholds_disagree_on_completion"
        elif len(end_dates) == 1:
            completion_status = "completed_boundary_consensus_among_supporting_thresholds"
        else:
            completion_status = "completed_boundary_disagreement_among_supporting_thresholds"

        # 不用不同阈值的最大值/最小值拼接出一个从未真实出现过的周期。
        # 必须达到多数阈值支持，且所有支持观察都满足同一类条件。
        all_major = bool(obs) and all(
            x["duration_weeks"] is not None and x["duration_weeks"] >= 26
            and x["rise_pct"] is not None and x["rise_pct"] >= 50
            for x in obs
        )
        all_short_rally = bool(obs) and all(
            x["duration_weeks"] is not None and x["duration_weeks"] < 26
            and x["post_peak_drawdown_pct"] is not None
            and x["post_peak_drawdown_pct"] <= -20
            for x in obs
        )
        if support >= majority_support and all_major:
            cycle_type = "major_bull_candidate"
            reason = "多数阈值支持，且所有支持观察均持续至少26周、涨幅至少50%；仅为事后候选"
        elif support >= majority_support and all_short_rally:
            cycle_type = "bear_market_rally"
            reason = "多数阈值支持，且所有支持观察均不足26周、后续回撤至少20%"
        elif support < majority_support:
            cycle_type = "unresolved"
            reason = "支持阈值不足多数；不能仅凭单一阈值将其认定为完整周期或熊市反弹"
        else:
            cycle_type = "unresolved"
            reason = "支持阈值之间的持续时间、涨幅或后续回撤条件不一致，暂不分类"

        output.append({
            "start_trough_date": item["start_trough_date"],
            "peak_date": item["peak_date"],
            "cycle_type": cycle_type,
            "cycle_completion_status": completion_status,
            "peak_confirmed_dates": sorted({x["peak_confirmed_date"] for x in obs if x.get("peak_confirmed_date")}),
            "end_trough_dates": end_dates,
            "threshold_support_count": support,
            "threshold_total": total,
            "completion_support_count": closed_count,
            "completion_support_ratio_pct": round(closed_count / total * 100, 1),
            "threshold_support_ratio_pct": round(support / total * 100, 1),
            "thresholds_supporting": sorted(item["thresholds_supporting"]),
            "duration_weeks_range": [min(durations), max(durations)] if durations else None,
            "rise_pct_range": [min(rises), max(rises)] if rises else None,
            "post_peak_drawdown_pct_range": [min(drawdowns), max(drawdowns)] if drawdowns else None,
            "observations": obs,
            "label_reason": reason,
            "retrospective_only": True,
            "label_status": "candidate_not_frozen"
        })
    output.sort(key=lambda x: (x["start_trough_date"], x["peak_date"]))
    return {
        "method": "按谷底与顶部日期精确配对统计20/30/35/40/45%阈值支持度；分类要求多数阈值支持且所有支持观察一致满足条件",
        "thresholds_evaluated": threshold_names,
        "majority_support_required": majority_support,
        "cycles": output,
        "limitations": [
            "阈值支持度是算法敏感性统计，不代表独立样本或统计置信概率。",
            "26周、50%涨幅、20%后续回撤仅为本轮历史标签审计规则，不是实时信号或正式周期规则。",
            "分类不再跨阈值取最大持续时间、最大涨幅或最大回撤拼接条件；冲突或少数阈值支持时保留未定。",
            "周期标签、是否存在后续谷底及结束日期是否跨阈值一致，分别输出；完成状态的日期一致性仅在识别出该周期的阈值子集中判断，并同时报告其占全部阈值比例；未确认后续谷底的开放周期不能视为已完成牛熊周期。",
            "周期起点和顶部日期为事后拐点；实时识别必须另行使用当时可得数据验收。"
        ]
    }



def pivot_confirmation_delay_audit(research):
    """按阈值报告事后拐点从发生到被算法确认的延迟；用于评估实时滞后风险。"""
    grouped = {}
    for threshold, result in research.items():
        for pivot in result.get("confirmed_pivots", []):
            pivot_date = pivot["date"]
            confirmed_date = pivot.get("confirmed_date")
            if not confirmed_date:
                continue
            days = (date.fromisoformat(confirmed_date) - date.fromisoformat(pivot_date)).days
            key = (pivot["type"], pivot_date)
            item = grouped.setdefault(key, {
                "pivot_type": pivot["type"],
                "pivot_date": pivot_date,
                "pivot_price": pivot.get("price"),
                "confirmations": []
            })
            item["confirmations"].append({
                "threshold": threshold,
                "confirmed_date": confirmed_date,
                "delay_days": days,
                "delay_weeks": round(days / 7, 2)
            })
    output = []
    for item in grouped.values():
        delays = sorted(x["delay_days"] for x in item["confirmations"])
        mid = len(delays) // 2
        median_days = (delays[mid] if len(delays) % 2 else
                       (delays[mid - 1] + delays[mid]) / 2)
        item["threshold_support_count"] = len(item["confirmations"])
        item["delay_days_range"] = [min(delays), max(delays)]
        item["delay_weeks_range"] = [round(min(delays) / 7, 2), round(max(delays) / 7, 2)]
        item["median_delay_days"] = round(median_days, 1)
        item["median_delay_weeks"] = round(median_days / 7, 2)
        item["confirmations"].sort(key=lambda x: x["threshold"])
        output.append(item)
    output.sort(key=lambda x: (x["pivot_date"], x["pivot_type"]))
    return {
        "method": "逐阈值计算 confirmed_date - pivot_date；仅用于历史确认延迟审计，不代表任何实时状态的未来表现。",
        "pivots": output,
        "limitations": [
            "百分比ZigZag确认日期由反向阈值触发，天然滞后于事后拐点日期。",
            "不同阈值的确认延迟不可直接视为独立样本。",
            "历史延迟不等于未来延迟，实时识别器仍需逐周walk-forward验收。"
        ]
    }


def pivot_forward_structure_diagnostics(weekly, research, horizons=(13, 26, 52, 104)):
    """对各阈值确认的事后拐点，统计后续固定周数内的价格路径；仅用于历史结构审计。"""
    index_by_date = {d.isoformat(): i for i, (d, _) in enumerate(weekly)}
    pivot_support = {}
    for threshold, result in research.items():
        for pivot in result.get("confirmed_pivots", []):
            key = (pivot["type"], pivot["date"])
            item = pivot_support.setdefault(key, {
                "type": pivot["type"], "date": pivot["date"],
                "price": pivot["price"], "thresholds_supporting": []
            })
            item["thresholds_supporting"].append(threshold)

    closes = [float(c) for _, c in weekly]
    output = []
    for key, pivot in sorted(pivot_support.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        start_i = index_by_date.get(pivot["date"])
        if start_i is None:
            continue
        row = {
            "pivot_type": pivot["type"],
            "pivot_date": pivot["date"],
            "pivot_price": pivot["price"],
            "threshold_support_count": len(pivot["thresholds_supporting"]),
            "thresholds_supporting": sorted(pivot["thresholds_supporting"]),
            "horizons": []
        }
        for weeks in horizons:
            end_i = min(len(weekly) - 1, start_i + weeks)
            future = weekly[start_i:end_i + 1]
            vals = [float(x[1]) for x in future]
            max_i = max(range(len(vals)), key=lambda j: vals[j])
            min_i = min(range(len(vals)), key=lambda j: vals[j])
            running_peak = vals[0]
            max_drawdown = 0.0
            max_drawdown_date = future[0][0].isoformat()
            for j, value in enumerate(vals):
                running_peak = max(running_peak, value)
                dd = (value / running_peak - 1) * 100
                if dd < max_drawdown:
                    max_drawdown = dd
                    max_drawdown_date = future[j][0].isoformat()
            horizon = {
                "requested_weeks": weeks,
                "observed_weeks": end_i - start_i,
                "complete": end_i - start_i >= weeks,
                "end_date": future[-1][0].isoformat(),
                "max_close_date": future[max_i][0].isoformat(),
                "max_close": round(vals[max_i], 3),
                "max_return_from_pivot_pct": round((vals[max_i] / pivot["price"] - 1) * 100, 2),
                "min_close_date": future[min_i][0].isoformat(),
                "min_close": round(vals[min_i], 3),
                "min_return_from_pivot_pct": round((vals[min_i] / pivot["price"] - 1) * 100, 2),
                "max_peak_to_trough_drawdown_pct": round(max_drawdown, 2),
                "max_drawdown_date": max_drawdown_date
            }
            row["horizons"].append(horizon)
        output.append(row)
    return {
        "method": "对每个阈值识别的周线拐点，计算拐点后13/26/52/104周收盘路径、区间高低点及滚动峰谷回撤；仅事后诊断",
        "horizons_weeks": list(horizons),
        "pivots": output,
        "limitations": [
            "固定期限路径只用于区分低点后的反弹、回撤和持续性，不是实时识别规则。",
            "周线价格为每个ISO周最后一个实际交易日收盘价，可能遗漏周内极值。",
            "未走完的期限标记complete=false，不将部分窗口与完整窗口等同。",
            "不同阈值识别的拐点可能高度相关，不是独立统计样本。"
        ]
    }



def bear_phase_audit(weekly, research, label_audit):
    """由相邻的大级别上涨候选反推出完整熊市区间，并单列最新未完成下跌段。"""
    candidates = [
        x for x in label_audit.get("cycles", [])
        if x.get("cycle_type") == "major_bull_candidate"
    ]
    candidates.sort(key=lambda x: x["start_trough_date"])
    index_by_date = {d.isoformat(): i for i, (d, _) in enumerate(weekly)}
    close_by_date = {d.isoformat(): float(c) for d, c in weekly}
    pivots_by_date = {}
    for threshold, result in research.items():
        for pivot in result.get("confirmed_pivots", []):
            key = (pivot["type"], pivot["date"])
            item = pivots_by_date.setdefault(key, {
                "type": pivot["type"], "date": pivot["date"],
                "price": pivot["price"], "thresholds": [], "confirmed_dates": []
            })
            item["thresholds"].append(threshold)
            item["confirmed_dates"].append(pivot.get("confirmed_date"))

    regimes = []
    for previous, following in zip(candidates, candidates[1:]):
        peak_date = previous["peak_date"]
        trough_date = following["start_trough_date"]
        if peak_date not in index_by_date or trough_date not in index_by_date:
            continue
        peak_price = close_by_date[peak_date]
        trough_price = close_by_date[trough_date]
        peak_pivot = pivots_by_date.get(("peak", peak_date), {})
        trough_pivot = pivots_by_date.get(("trough", trough_date), {})
        days = (date.fromisoformat(trough_date) - date.fromisoformat(peak_date)).days
        intermediate_peaks = [
            p for (kind, dt), p in pivots_by_date.items()
            if kind == "peak" and peak_date < dt < trough_date
        ]
        regimes.append({
            "start_peak_date": peak_date,
            "start_peak_price": round(peak_price, 3),
            "end_trough_date": trough_date,
            "end_trough_price": round(trough_price, 3),
            "drawdown_pct": round((trough_price / peak_price - 1) * 100, 2),
            "duration_days": days,
            "duration_weeks": round(days / 7, 2),
            "start_peak_threshold_support_count": len(peak_pivot.get("thresholds", [])),
            "end_trough_threshold_support_count": len(trough_pivot.get("thresholds", [])),
            "peak_confirmation_dates": sorted({x for x in peak_pivot.get("confirmed_dates", []) if x}),
            "trough_confirmation_dates": sorted({x for x in trough_pivot.get("confirmed_dates", []) if x}),
            "intermediate_peak_count": len(intermediate_peaks),
            "intermediate_peak_dates": sorted(p["date"] for p in intermediate_peaks),
            "status": "historical_bear_phase_candidate",
            "method_note": "相邻两段多数阈值支持的大级别上涨候选之间，以前一段顶部至后一段起始谷底定义熊市区间；中间反弹不拆成独立牛市。"
        })

    if candidates:
        last = candidates[-1]
        peak_date = last["peak_date"]
        if peak_date in index_by_date:
            peak_i = index_by_date[peak_date]
            latest_date, latest_close = weekly[-1]
            peak_price = close_by_date[peak_date]
            post_peak = weekly[peak_i:]
            low_i = min(range(len(post_peak)), key=lambda i: post_peak[i][1])
            low_date, low_close = post_peak[low_i]
            latest_days = (latest_date - date.fromisoformat(peak_date)).days
            peak_pivot = pivots_by_date.get(("peak", peak_date), {})
            regimes.append({
                "start_peak_date": peak_date,
                "start_peak_price": round(peak_price, 3),
                "end_trough_date": None,
                "end_trough_price": None,
                "drawdown_pct": None,
                "duration_days": latest_days,
                "duration_weeks": round(latest_days / 7, 2),
                "start_peak_threshold_support_count": len(peak_pivot.get("thresholds", [])),
                "end_trough_threshold_support_count": 0,
                "peak_confirmation_dates": sorted({x for x in peak_pivot.get("confirmed_dates", []) if x}),
                "trough_confirmation_dates": [],
                "intermediate_peak_count": 0,
                "intermediate_peak_dates": [],
                "status": "open_bear_phase_trough_unconfirmed",
                "as_of_date": latest_date.isoformat(),
                "latest_close": round(float(latest_close), 3),
                "latest_drawdown_from_peak_pct": round((float(latest_close) / peak_price - 1) * 100, 2),
                "lowest_close_since_peak": round(float(low_close), 3),
                "lowest_close_date_since_peak": low_date.isoformat(),
                "drawdown_to_lowest_close_pct": round((float(low_close) / peak_price - 1) * 100, 2),
                "method_note": "最新上涨候选顶部之后尚未形成可确认的下一轮大级别底部；当前跌幅仅为进行中状态，不标记熊市结束。"
            })

    return {
        "method": "相邻major_bull_candidate之间的顶部至下一轮底部作为完整熊市区间；最新候选顶部之后单列开放下跌段",
        "regimes": regimes,
        "limitations": [
            "熊市边界依赖前后大级别上涨候选的历史标签，属于事后周期重建，不是实时信号。",
            "若相邻大级别上涨候选标签日后被修订，对应熊市区间也会变化。",
            "开放下跌段的当前回撤不能代替已确认熊市底部；未确认前不输出完成周期。",
            "中间反弹被合并到同一熊市区间，避免把未获多数阈值支持的反弹误判为新牛市。"
        ]
    }


def walk_forward(weekly, start_date=START_DATE):
    """完成周线上的保守趋势分类；所有指标只取当前及历史周线。"""
    closes = [x[1] for x in weekly]
    output, state = [], "未定"
    warning_run = confirmation_run = 0
    first_warning = first_confirm = None
    for i, (d, close) in enumerate(weekly):
        if d < start_date:
            continue
        hist = closes[:i+1]
        m20, m40, m60 = sma(hist, 20), sma(hist, 40), sma(hist, 60)
        prev20 = sma(hist[:-4], 20) if len(hist) > 23 else None
        prev40 = sma(hist[:-4], 40) if len(hist) > 43 else None
        ready = all(x is not None for x in (m20, m40, m60, prev20, prev40))
        bull = bool(ready and close > m20 > m40 > m60 and m20 > prev20 and m40 > prev40)
        bear = bool(ready and close < m20 < m40 and m20 < prev20 and m40 < prev40)
        warning = bool(ready and close < m20 and m20 < prev20)
        warning_run = warning_run + 1 if warning else 0
        confirmation_run = confirmation_run + 1 if bull else 0
        if warning_run >= 3 and state != "熊市确认":
            state = "熊市观察"
            if first_warning is None:
                first_warning = d.isoformat()
        if confirmation_run >= 3 and state != "牛市确认":
            state = "牛市确认"
            if first_confirm is None:
                first_confirm = d.isoformat()
        elif bear and state != "熊市确认":
            state = "熊市确认"
        elif not bull and not bear and warning_run == 0 and state == "熊市观察":
            state = "趋势过渡"
        output.append({
            "week_end": d.isoformat(), "close": round(close, 3),
            "ma20": round(m20, 3) if m20 else None,
            "ma40": round(m40, 3) if m40 else None,
            "ma60": round(m60, 3) if m60 else None,
            "ma20_4w_change_pct": round((m20 / prev20 - 1) * 100, 2) if m20 and prev20 else None,
            "ma40_4w_change_pct": round((m40 / prev40 - 1) * 100, 2) if m40 and prev40 else None,
            "bull_structure": bull, "bear_structure": bear,
            "bear_warning_3w": warning_run >= 3,
            "bull_confirmation_3w": confirmation_run >= 3,
            "state": state
        })
    return {"weekly_states": output, "first_bear_warning_date": first_warning,
            "first_bull_confirmation_date": first_confirm}


def realtime_cycle_experiment(weekly, label_audit, start_date=START_DATE, consecutive_weeks=3):
    """独立、因果式周线候选/确认实验，并审计连续信号episode；不接入正式系统。"""
    if consecutive_weeks < 1:
        raise ValueError("consecutive_weeks必须大于0")
    closes = [float(x[1]) for x in weekly]
    observations = {key: [] for key in ("bear_candidate", "bull_candidate", "bear_confirmed", "bull_confirmed")}
    events = []
    for i, (d, close) in enumerate(weekly):
        if d < start_date:
            continue
        hist = closes[:i + 1]
        ma20, ma40, ma60 = sma(hist, 20), sma(hist, 40), sma(hist, 60)
        prev20 = sma(hist[:-4], 20) if len(hist) >= 24 else None
        prev40 = sma(hist[:-4], 40) if len(hist) >= 44 else None
        ready = all(x is not None for x in (ma20, ma40, ma60, prev20, prev40))
        conditions = {
            "bear_candidate": bool(ready and close < ma20 and ma20 < prev20),
            "bull_candidate": bool(ready and close > ma20 and ma20 > prev20),
            "bear_confirmed": bool(ready and close < ma20 < ma40 and ma20 < prev20 and ma40 < prev40),
            "bull_confirmed": bool(ready and close > ma20 > ma40 > ma60 and ma20 > prev20 and ma40 > prev40)
        }
        day = d.isoformat()
        for key, active in conditions.items():
            observations[key].append({"date": day, "active": active, "close": round(float(close), 3)})
        for key, active in conditions.items():
            run = 0
            if active:
                j = len(observations[key]) - 1
                while j >= 0 and observations[key][j]["active"]:
                    run += 1
                    j -= 1
            if active and run == consecutive_weeks:
                direction, stage = key.split("_", 1)
                events.append({"date": day, "direction": direction, "stage": "candidate" if stage == "candidate" else "confirmed",
                               "close": round(float(close), 3)})

    def make_episodes(key):
        direction, stage = key.split("_", 1)
        result, current = [], None
        for item in observations[key]:
            if item["active"]:
                if current is None:
                    current = {"direction": direction, "stage": "candidate" if stage == "candidate" else "confirmed",
                               "start_date": item["date"], "end_date": item["date"], "weeks": 0,
                               "first_trigger_date": None}
                current["end_date"] = item["date"]
                current["weeks"] += 1
                if current["weeks"] == consecutive_weeks:
                    current["first_trigger_date"] = item["date"]
            elif current is not None:
                current["status"] = "triggered" if current["first_trigger_date"] else "too_short_no_trigger"
                result.append(current)
                current = None
        if current is not None:
            current["status"] = "triggered" if current["first_trigger_date"] else "open_too_short"
            result.append(current)
        return result

    episodes = []
    for key in observations:
        episodes.extend(make_episodes(key))
    candidate_episodes = [e for e in episodes if e["stage"] == "candidate"]
    confirmed_episodes = [e for e in episodes if e["stage"] == "confirmed"]
    for candidate in candidate_episodes:
        linked = [e for e in confirmed_episodes if e["direction"] == candidate["direction"]
                  and e["start_date"] <= candidate["end_date"] and e["end_date"] >= candidate["start_date"]]
        candidate["confirmation_episode_start"] = linked[0]["start_date"] if linked else None
        if not candidate["first_trigger_date"]:
            candidate["outcome"] = "below_trigger_threshold"
        elif linked:
            candidate["outcome"] = "confirmed"
        elif candidate["end_date"] == (weekly[-1][0].isoformat() if weekly else None):
            candidate["outcome"] = "pending_open"
        else:
            candidate["outcome"] = "withdrawn_without_confirmation"
        opposite = "bear" if candidate["direction"] == "bull" else "bull"
        next_opposite = [e for e in candidate_episodes if candidate["first_trigger_date"]
                         and e["direction"] == opposite and e["first_trigger_date"]
                         and e["start_date"] > candidate["end_date"]
                         and (date.fromisoformat(e["start_date"]) - date.fromisoformat(candidate["end_date"])).days <= 13 * 7]
        candidate["reversed_within_13_weeks"] = bool(next_opposite)

    anchors = []
    for cycle in label_audit.get("cycles", []):
        if cycle.get("cycle_type") != "major_bull_candidate":
            continue
        anchors.extend([
            {"anchor_type": "trough", "date": cycle["start_trough_date"], "expected_direction": "bull"},
            {"anchor_type": "peak", "date": cycle["peak_date"], "expected_direction": "bear"}
        ])
    anchors.sort(key=lambda x: (x["date"], x["anchor_type"]))

    def match_episodes(stage, episode_list):
        used = set()
        matches = []
        for anchor in anchors:
            later_same_direction = [a["date"] for a in anchors
                                    if a["expected_direction"] == anchor["expected_direction"] and a["date"] > anchor["date"]]
            boundary = min(later_same_direction) if later_same_direction else None
            candidates = [(idx, ep) for idx, ep in enumerate(episode_list)
                          if idx not in used and ep["first_trigger_date"] is not None
                          and ep["direction"] == anchor["expected_direction"]
                          and ep["start_date"] >= anchor["date"]
                          and (boundary is None or ep["start_date"] < boundary)]
            chosen = min(candidates, key=lambda pair: pair[1]["start_date"]) if candidates else None
            if chosen:
                idx, ep = chosen
                used.add(idx)
                event_date = ep["first_trigger_date"]
                delay_days = ((date.fromisoformat(event_date) - date.fromisoformat(anchor["date"])).days
                              if event_date else None)
                matches.append({"anchor_type": anchor["anchor_type"], "anchor_date": anchor["date"],
                                "expected_direction": anchor["expected_direction"], "matched_episode_start": ep["start_date"],
                                "matched_episode_end": ep["end_date"], "signal_date": event_date,
                                "delay_days": delay_days, "delay_weeks": round(delay_days / 7, 2) if delay_days is not None else None,
                                "match_status": "matched_episode_triggered" if event_date else "matched_episode_but_no_trigger"})
            else:
                matches.append({"anchor_type": anchor["anchor_type"], "anchor_date": anchor["date"],
                                "expected_direction": anchor["expected_direction"], "matched_episode_start": None,
                                "matched_episode_end": None, "signal_date": None, "delay_days": None,
                                "delay_weeks": None, "match_status": "no_episode_in_anchor_window"})
        return matches

    candidate_matches = match_episodes("candidate", candidate_episodes)
    confirmed_matches = match_episodes("confirmed", confirmed_episodes)
    last_confirmed = next((e for e in reversed(events) if e["stage"] == "confirmed"), None)
    quality = {
        "method": "将连续为真的周线条件合并为episode；episode达到连续周数门槛才产生触发日期。历史锚点按方向和相邻同方向锚点窗口一对一匹配，每个episode最多匹配一次。",
        "candidate_episode_counts": {
            "bull": sum(e["direction"] == "bull" for e in candidate_episodes),
            "bear": sum(e["direction"] == "bear" for e in candidate_episodes)
        },
        "candidate_outcomes": {
            "confirmed": sum(e["outcome"] == "confirmed" for e in candidate_episodes),
            "withdrawn_without_confirmation": sum(e["outcome"] == "withdrawn_without_confirmation" for e in candidate_episodes),
            "pending_open": sum(e["outcome"] == "pending_open" for e in candidate_episodes),
            "below_trigger_threshold": sum(e["outcome"] == "below_trigger_threshold" for e in candidate_episodes),
            "reversed_within_13_weeks": sum(e["reversed_within_13_weeks"] for e in candidate_episodes)
        },
        "confirmation_episode_counts": {
            "bull": sum(e["direction"] == "bull" for e in confirmed_episodes),
            "bear": sum(e["direction"] == "bear" for e in confirmed_episodes)
        },
        "candidate_episodes": candidate_episodes,
        "confirmation_episodes": confirmed_episodes,
        "candidate_anchor_matches": candidate_matches,
        "confirmed_anchor_matches": confirmed_matches,
        "limitations": [
            "episode重叠用于候选与确认的过程关联，不等于历史大周期识别成功。",
            "历史锚点来自事后标签；锚点窗口是一种审计配对约定，不是实时预测区间。",
            "未匹配episode不自动判定为误报；未匹配锚点也不自动判定为漏报。",
            "13周反向仅为描述性观察窗口，不是正式规则或止损阈值。"
        ]
    }
    return {
        "method": (
            f"周线候选：连续{consecutive_weeks}周收盘价位于MA20同侧且MA20四周斜率同向；"
            f"确认：连续{consecutive_weeks}周满足严格周线多/空头均线结构及MA20/40同向斜率。"
            "每周只使用当周及此前数据；事后候选拐点仅用于延迟对照。"
        ),
        "parameters": {"consecutive_weeks": consecutive_weeks, "ma20_slope_lookback_weeks": 4,
                       "start_date": start_date.isoformat()},
        "event_counts": {
            "bull_candidate": sum(1 for e in events if e["direction"] == "bull" and e["stage"] == "candidate"),
            "bear_candidate": sum(1 for e in events if e["direction"] == "bear" and e["stage"] == "candidate"),
            "bull_confirmed": sum(1 for e in events if e["direction"] == "bull" and e["stage"] == "confirmed"),
            "bear_confirmed": sum(1 for e in events if e["direction"] == "bear" and e["stage"] == "confirmed")
        },
        "signal_quality_audit": quality,
        "anchor_matches": candidate_matches,
        "events": events,
        "latest_week": weekly[-1][0].isoformat() if weekly else None,
        "latest_confirmed_direction": last_confirmed["direction"] if last_confirmed else None,
        "latest_confirmation_date": last_confirmed["date"] if last_confirmed else None,
        "limitations": [
            "这是独立研究实验，不是已验收的实时周期引擎，也不产生仓位指令。",
            "候选锚点来自事后历史标签，样本数量有限；延迟匹配不能代表统计置信度。",
            "均线条件可能在震荡市反复触发；本版尚未对误报率、漏报率和参数稳健性作充分验证。",
            "不使用未来数据生成每周事件；不修改原walk_forward、正式六阶段或策略A。"
        ]
    }



def cycle_transition_quality_audit(label_audit, realtime_audit, as_of_date=None, transition_weeks=13):
    """将实时信号episode放入事后牛/熊阶段背景中；只做历史归因，不判定误报。"""
    cycles = [x for x in label_audit.get("cycles", [])
              if x.get("cycle_type") == "major_bull_candidate"]
    cycles.sort(key=lambda x: x["start_trough_date"])
    if not cycles:
        return {"method": "无多数阈值支持的完整上涨候选，无法建立阶段参照。",
                "phases": [], "episode_classifications": [],
                "limitations": ["事后阶段标签不足；不推断牛熊阶段。"]}

    anchors = []
    phases = []
    for i, cycle in enumerate(cycles):
        trough = date.fromisoformat(cycle["start_trough_date"])
        peak = date.fromisoformat(cycle["peak_date"])
        anchors.extend([
            {"date": trough, "type": "trough", "cycle_start": cycle["start_trough_date"]},
            {"date": peak, "type": "peak", "cycle_start": cycle["start_trough_date"]}
        ])
        phases.append({
            "phase": "major_bull",
            "start_date": cycle["start_trough_date"],
            "end_date": cycle["peak_date"],
            "source_cycle_start": cycle["start_trough_date"],
            "status": "retrospective_candidate"
        })
        if i + 1 < len(cycles):
            next_trough = cycles[i + 1]["start_trough_date"]
            phases.append({
                "phase": "bear_market",
                "start_date": cycle["peak_date"],
                "end_date": next_trough,
                "source_cycle_start": cycle["start_trough_date"],
                "status": "retrospective_candidate"
            })
        elif as_of_date:
            phases.append({
                "phase": "bear_market",
                "start_date": cycle["peak_date"],
                "end_date": as_of_date,
                "source_cycle_start": cycle["start_trough_date"],
                "status": "open_unconfirmed"
            })

    window_days = transition_weeks * 7
    episode_rows = []
    sources = [
        ("candidate", realtime_audit.get("signal_quality_audit", {}).get("candidate_episodes", [])),
        ("confirmed", realtime_audit.get("signal_quality_audit", {}).get("confirmation_episodes", []))
    ]
    for stage, episodes in sources:
        for ep in episodes:
            signal_date = ep.get("first_trigger_date")
            if not signal_date:
                continue
            d = date.fromisoformat(signal_date)
            nearby = [a for a in anchors if abs((d - a["date"]).days) <= window_days]
            if nearby:
                nearest = min(nearby, key=lambda a: abs((d - a["date"]).days))
                phase = "transition_window"
                phase_detail = f"near_{nearest['type']}"
                anchor_date = nearest["date"].isoformat()
            else:
                matching = [p for p in phases
                            if date.fromisoformat(p["start_date"]) <= d <= date.fromisoformat(p["end_date"])]
                chosen = matching[0] if matching else None
                phase = chosen["phase"] if chosen else "unclassified"
                phase_detail = chosen["status"] if chosen else "outside_supported_cycle_windows"
                anchor_date = None
            if phase == "major_bull":
                interpretation = "bull_trend_continuation" if ep["direction"] == "bull" else "bear_signal_inside_bull"
            elif phase == "bear_market":
                interpretation = "bear_trend_continuation" if ep["direction"] == "bear" else "bull_rally_inside_bear"
            elif phase == "transition_window":
                interpretation = "near_major_turning_point"
            else:
                interpretation = "unclassified"
            episode_rows.append({
                "stage": stage, "direction": ep["direction"],
                "episode_start": ep["start_date"], "episode_end": ep["end_date"],
                "signal_date": signal_date, "phase": phase, "phase_detail": phase_detail,
                "nearest_anchor_date": anchor_date, "interpretation": interpretation
            })

    def summarize(rows):
        result = {}
        for phase in ("major_bull", "bear_market", "transition_window", "unclassified"):
            subset = [x for x in rows if x["phase"] == phase]
            result[phase] = {
                "total": len(subset),
                "bull_candidate": sum(x["stage"] == "candidate" and x["direction"] == "bull" for x in subset),
                "bear_candidate": sum(x["stage"] == "candidate" and x["direction"] == "bear" for x in subset),
                "bull_confirmed": sum(x["stage"] == "confirmed" and x["direction"] == "bull" for x in subset),
                "bear_confirmed": sum(x["stage"] == "confirmed" and x["direction"] == "bear" for x in subset),
                "interpretations": {
                    key: sum(x["interpretation"] == key for x in subset)
                    for key in ("bull_trend_continuation", "bear_signal_inside_bull",
                                "bear_trend_continuation", "bull_rally_inside_bear",
                                "near_major_turning_point", "unclassified")
                }
            }
        return result

    return {
        "method": (
            "先用多数阈值支持的事后major_bull_candidate构造上涨段（谷底至顶部）与熊市段（前一顶部至下一谷底）；"
            f"拐点前后各{transition_weeks}周单列为转换观察窗口，再按episode首次触发日期归类。"
        ),
        "transition_window_weeks_each_side": transition_weeks,
        "phases": phases,
        "episode_counts_by_phase": summarize(episode_rows),
        "episode_classifications": episode_rows,
        "anchor_transition_matches": {
            "candidate": realtime_audit.get("signal_quality_audit", {}).get("candidate_anchor_matches", []),
            "confirmed": realtime_audit.get("signal_quality_audit", {}).get("confirmed_anchor_matches", [])
        },
        "limitations": [
            "牛熊阶段来自事后历史候选标签，不是实时可用信息；本审计只回答信号发生在什么历史阶段。",
            "转换窗口宽度是审计分层约定，不是正式牛熊边界或交易阈值。",
            "上涨段内的下跌信号可能是内部调整；熊市段内的上涨信号可能是熊市反弹，均不自动判定误报。",
            "同一episode可能同时出现在候选与确认两个阶段统计中；二者不可相加视为独立样本。",
            "样本周期数量有限，结果不能解释为未来准确率或概率。"
        ],
        "retrospective_only": True
    }



def bull_signal_forward_event_study(rows, transition_audit, horizons=(13, 26, 52),
                                    prior_low_lookback=26):
    """多头候选/确认信号的前瞻路径事件研究；只评估后续表现，不改变信号规则。"""
    grouped = {}
    for d, close, high, low in rows:
        iso = d.isocalendar()
        key = (iso.year, iso.week)
        if key not in grouped:
            grouped[key] = {"date": d, "close": float(close),
                            "high": float(high), "low": float(low)}
        else:
            bar = grouped[key]
            if d > bar["date"]:
                bar["date"], bar["close"] = d, float(close)
            bar["high"] = max(bar["high"], float(high))
            bar["low"] = min(bar["low"], float(low))
    weekly = [grouped[k] for k in sorted(grouped)]
    index = {bar["date"].isoformat(): i for i, bar in enumerate(weekly)}

    # 同一信号日期的候选与确认合并，避免重复计数；不同日期仍分别保留。
    unique = {}
    for item in transition_audit.get("episode_classifications", []):
        if item.get("direction") != "bull" or item.get("phase") not in ("bear_market", "major_bull"):
            continue
        signal_date = item.get("signal_date")
        if signal_date not in index:
            continue
        key = (item["phase"], signal_date)
        if key not in unique:
            unique[key] = {"phase": item["phase"], "signal_date": signal_date,
                           "signal_stages": []}
        stage = item.get("stage")
        if stage and stage not in unique[key]["signal_stages"]:
            unique[key]["signal_stages"].append(stage)

    events = []
    for key in sorted(unique, key=lambda x: (x[0], x[1])):
        event = unique[key]
        i = index[event["signal_date"]]
        signal_close = weekly[i]["close"]
        prior = weekly[max(0, i-prior_low_lookback):i]
        prior_low = min((x["low"] for x in prior), default=None)
        horizons_out = []
        for horizon in horizons:
            future = weekly[i+1:i+1+horizon]
            observed = len(future)
            complete = observed >= horizon
            target = weekly[i+horizon] if complete else None
            max_high = max((x["high"] for x in future), default=None)
            min_low = min((x["low"] for x in future), default=None)
            horizons_out.append({
                "horizon_weeks": horizon,
                "observed_weeks": observed,
                "complete": complete,
                "forward_close_date": target["date"].isoformat() if target else None,
                "forward_close_return_pct": round((target["close"]/signal_close-1)*100, 2) if target else None,
                "max_favorable_excursion_pct": round((max_high/signal_close-1)*100, 2) if max_high is not None else None,
                "max_adverse_excursion_pct": round((min_low/signal_close-1)*100, 2) if min_low is not None else None,
                "prior_lookback_low": round(prior_low, 3) if prior_low is not None else None,
                "made_new_low_vs_prior_lookback": bool(min_low < prior_low) if min_low is not None and prior_low is not None else None,
                "future_close_below_prior_lookback_low": bool(target["close"] < prior_low) if target and prior_low is not None else None
            })
        events.append({
            "phase": event["phase"], "signal_date": event["signal_date"],
            "signal_stages": sorted(event["signal_stages"]),
            "signal_close": round(signal_close, 3),
            "prior_low_lookback_weeks": prior_low_lookback,
            "horizons": horizons_out
        })

    summaries = {}
    for phase in ("bear_market", "major_bull"):
        subset = [e for e in events if e["phase"] == phase]
        summaries[phase] = {
            "unique_signal_count": len(subset),
            "candidate_included": sum("candidate" in e["signal_stages"] for e in subset),
            "confirmed_included": sum("confirmed" in e["signal_stages"] for e in subset),
            "horizons": []
        }
        for horizon in horizons:
            rows_h = [h for e in subset for h in e["horizons"]
                      if h["horizon_weeks"] == horizon and h["complete"]]
            summaries[phase]["horizons"].append({
                "horizon_weeks": horizon,
                "complete_sample_count": len(rows_h),
                "mean_forward_close_return_pct": round(mean([x["forward_close_return_pct"] for x in rows_h]), 2) if rows_h else None,
                "median_forward_close_return_pct": round(median([x["forward_close_return_pct"] for x in rows_h]), 2) if rows_h else None,
                "mean_mfe_pct": round(mean([x["max_favorable_excursion_pct"] for x in rows_h]), 2) if rows_h else None,
                "mean_mae_pct": round(mean([x["max_adverse_excursion_pct"] for x in rows_h]), 2) if rows_h else None,
                "new_lookback_low_count": sum(x["made_new_low_vs_prior_lookback"] is True for x in rows_h)
            })
    return {
        "method": "按周聚合日线OHLC；信号周收盘价作为基准，统计之后13/26/52周收盘收益、期间最高/最低价MFE/MAE，以及是否跌破信号前26周最低价。候选与确认若同日触发则合并为一个独立事件。",
        "horizons_weeks": list(horizons),
        "prior_low_lookback_weeks": prior_low_lookback,
        "events": events,
        "summary_by_phase": summaries,
        "limitations": [
            "这是事后前瞻事件研究，使用未来价格只评估信号后表现，不可用于当时决策。",
            "牛熊阶段来自事后历史标签；熊市多头信号样本很少，不能据此估算可靠成功概率。",
            "窗口未完整覆盖时只报告已观察周数，不计算完整窗口收益；不对缺失未来数据外推。",
            "信号事件可能在时间上重叠，样本不满足独立同分布假设；均值仅作描述。",
            "跌破此前26周最低价是局部风险观察，不等同于跌破整个熊市的最终历史谷底。"
        ],
        "retrospective_only": True
    }




def bear_bull_signal_trough_proximity_audit(daily_ohlc, bear_audit, forward_event_study):
    """复核事后熊市谷底锚点，并测量多头信号至区间实际最低收盘价的位置。"""
    regimes = bear_audit.get("regimes", [])
    daily = sorted(daily_ohlc, key=lambda x: x[0])
    regime_lows = {}
    regime_anchor_audit = {}
    for regime in regimes:
        peak_date = date.fromisoformat(regime["start_peak_date"])
        anchor_date = date.fromisoformat(regime["end_trough_date"]) if regime.get("end_trough_date") else None
        key = regime["start_peak_date"]
        if anchor_date is None:
            regime_lows[key] = None
            regime_anchor_audit[key] = {
                "status": "open_trough_unconfirmed", "anchor_date": None,
                "observed_min_close_date": None, "observed_min_close": None,
                "anchor_price_difference_pct": None
            }
            continue
        interval = [(d, float(c), float(h), float(l)) for d, c, h, l in daily
                    if peak_date <= d <= anchor_date]
        if not interval:
            regime_lows[key] = None
            regime_anchor_audit[key] = {"status": "missing_daily_coverage"}
            continue
        min_close_row = min(interval, key=lambda x: x[1])
        min_low_row = min(interval, key=lambda x: x[3])
        anchor_price = float(regime["end_trough_price"])
        regime_lows[key] = {
            "date": min_close_row[0], "close": min_close_row[1],
            "intraday_low_date": min_low_row[0], "intraday_low": min_low_row[3]
        }
        regime_anchor_audit[key] = {
            "status": "anchor_audited",
            "anchor_date": regime["end_trough_date"],
            "anchor_price": round(anchor_price, 3),
            "observed_min_close_date": min_close_row[0].isoformat(),
            "observed_min_close": round(min_close_row[1], 3),
            "anchor_price_difference_pct": round((anchor_price / min_close_row[1] - 1) * 100, 2),
            "observed_min_intraday_low_date": min_low_row[0].isoformat(),
            "observed_min_intraday_low": round(min_low_row[3], 3),
            "anchor_date_lag_weeks_after_min_close": round((anchor_date - min_close_row[0]).days / 7, 1)
        }

    events = []
    for event in forward_event_study.get("events", []):
        if event.get("phase") != "bear_market":
            continue
        signal_date = date.fromisoformat(event["signal_date"])
        matched = None
        for regime in regimes:
            peak = date.fromisoformat(regime["start_peak_date"])
            anchor = date.fromisoformat(regime["end_trough_date"]) if regime.get("end_trough_date") else None
            if peak <= signal_date and (anchor is None or signal_date <= anchor):
                matched = regime
                break
        if matched is None:
            continue
        key = matched["start_peak_date"]
        observed = regime_lows.get(key)
        signal_close = float(event["signal_close"])
        if observed is None:
            events.append({
                "signal_date": event["signal_date"], "signal_stages": event.get("signal_stages", []),
                "bear_market_start_peak": key, "status": "insufficient_followup",
                "signal_close": round(signal_close, 3), "observed_min_close_date": None,
                "observed_min_close": None, "weeks_to_observed_min_close": None,
                "signal_to_observed_min_close_return_pct": None,
                "within_13_weeks_of_observed_min_close": None,
                "within_26_weeks_of_observed_min_close": None,
                "within_52_weeks_of_observed_min_close": None
            })
            continue
        days_to_low = (observed["date"] - signal_date).days
        weeks_to_low = days_to_low / 7
        events.append({
            "signal_date": event["signal_date"], "signal_stages": event.get("signal_stages", []),
            "bear_market_start_peak": key, "status": "observed_close_low_measured",
            "signal_close": round(signal_close, 3),
            "historical_cycle_trough_anchor_date": matched["end_trough_date"],
            "observed_min_close_date": observed["date"].isoformat(),
            "observed_min_close": round(observed["close"], 3),
            "weeks_to_observed_min_close": round(weeks_to_low, 1),
            "signal_to_observed_min_close_return_pct": round((observed["close"] / signal_close - 1) * 100, 2),
            "signal_above_observed_min_close_pct": round((signal_close / observed["close"] - 1) * 100, 2),
            "within_13_weeks_of_observed_min_close": 0 <= weeks_to_low <= 13,
            "within_26_weeks_of_observed_min_close": 0 <= weeks_to_low <= 26,
            "within_52_weeks_of_observed_min_close": 0 <= weeks_to_low <= 52,
            "signal_after_observed_min_close": weeks_to_low < 0
        })

    measured = [e for e in events if e.get("weeks_to_observed_min_close") is not None and e["weeks_to_observed_min_close"] >= 0]
    summaries = {}
    for key in sorted({e["bear_market_start_peak"] for e in events}):
        subset = [e for e in events if e["bear_market_start_peak"] == key]
        valid = [e for e in subset if e.get("weeks_to_observed_min_close") is not None and e["weeks_to_observed_min_close"] >= 0]
        summaries[key] = {
            "signal_count": len(subset), "measured_count": len(valid),
            "within_13_weeks_count": sum(e["within_13_weeks_of_observed_min_close"] for e in valid),
            "within_26_weeks_count": sum(e["within_26_weeks_of_observed_min_close"] for e in valid),
            "within_52_weeks_count": sum(e["within_52_weeks_of_observed_min_close"] for e in valid),
            "median_weeks_to_observed_min_close": round(median([e["weeks_to_observed_min_close"] for e in valid]), 1) if valid else None,
            "median_signal_above_observed_min_close_pct": round(median([e["signal_above_observed_min_close_pct"] for e in valid]), 2) if valid else None
        }
    return {
        "method": "先在每轮熊市顶部至原历史谷底锚点区间内复核最低日收盘价；信号距离按该最低收盘价日期计算。盘中最低价另列，不与收盘周期口径混用。",
        "regime_anchor_audit": regime_anchor_audit,
        "events": events,
        "summary_by_bear_market_start_peak": summaries,
        "aggregate": {
            "historical_signal_count": len(events), "measured_count": len(measured),
            "within_13_weeks_count": sum(e["within_13_weeks_of_observed_min_close"] for e in measured),
            "within_26_weeks_count": sum(e["within_26_weeks_of_observed_min_close"] for e in measured),
            "within_52_weeks_count": sum(e["within_52_weeks_of_observed_min_close"] for e in measured),
            "median_weeks_to_observed_min_close": round(median([e["weeks_to_observed_min_close"] for e in measured]), 1) if measured else None
        },
        "limitations": [
            "最低收盘价只在已重建熊市区间及原谷底锚点日期范围内复核；不能证明锚点之后不会出现更低价格。",
            "历史周期锚点和最低价均为事后信息，不能作为信号当时可用的条件。",
            "仅有两轮已完成熊市，样本不足以形成可靠概率或实时阈值。",
            "开放熊市无最终谷底时标记insufficient_followup，不计算距离。",
            "接近事后最低收盘价不等于当时可以确认底部，本审计不生成交易规则。"
        ],
        "retrospective_only": True
    }



def historical_trough_coverage_audit(weekly_states, daily_ohlc, bear_phase_audit, window_weeks=26):
    """仅事后审计真实熊市最低收盘附近，候选信号是否及时出现；绝不用于实时分类。"""
    from datetime import timedelta
    regimes = bear_phase_audit.get("regimes", [])
    candidates = {
        "downside_exhaustion_candidate": [x for x in weekly_states if x.get("downside_exhaustion_candidate")],
        "bottom_base_candidate": [x for x in weekly_states if x.get("bottom_base_candidate")],
        "trend_reversal_watch": [x for x in weekly_states if x.get("trend_reversal_watch")],
        "bull_trend_confirmed": [x for x in weekly_states if x.get("bull_trend_confirmed")]
    }
    daily = [(d, float(close)) for d, close, high, low in daily_ohlc]
    audits = []
    for regime in regimes:
        start = date.fromisoformat(regime["start_peak_date"])
        end = date.fromisoformat(regime["end_trough_date"]) if regime.get("end_trough_date") else max(d for d, _ in daily)
        segment = [(d, c) for d, c in daily if start <= d <= end]
        if not segment:
            continue
        trough_date, trough_close = min(segment, key=lambda x: x[1])
        signal_audit = {}
        for kind, rows in candidates.items():
            nearby = []
            for row in rows:
                signal_date = date.fromisoformat(row["date"])
                delta = (trough_date - signal_date).days / 7
                if abs(delta) <= window_weeks:
                    nearby.append((abs(delta), delta, row))
            nearby.sort(key=lambda x: x[0])
            if nearby:
                _, lead, row = nearby[0]
                signal_audit[kind] = {
                    "nearest_signal_date": row["date"],
                    "weeks_before_trough": round(lead, 2),
                    "signal_close": row["close"],
                    "trough_to_signal_price_change_pct": round((trough_close / float(row["close"]) - 1) * 100, 2),
                    "signal_stage": row.get("research_stage")
                }
            else:
                signal_audit[kind] = {"nearest_signal_date": None, "weeks_before_trough": None}
        audits.append({
            "bear_start_peak_date": regime["start_peak_date"],
            "bear_end_date_label": regime.get("end_trough_date"),
            "actual_lowest_daily_close_date": trough_date.isoformat(),
            "actual_lowest_daily_close": round(trough_close, 3),
            "window_weeks": window_weeks,
            "candidate_signals_near_trough": signal_audit,
            "retrospective_benchmark_only": True
        })
    return {
        "method": "以事后重建的熊市区间寻找区间内最低日收盘价，再检查前后26周内各类因果周线候选信号的最近日期与提前/滞后；最低点只用于评估，不参与任何实时信号生成。",
        "bear_trough_count": len(audits), "audits": audits,
        "limitations": [
            "最低日收盘价是事后基准，不可能在当时实时知道。",
            "每轮熊市样本很少，不能据此计算可靠准确率或成功概率。",
            "候选信号出现在最低点附近不代表确认后不会再创新低。"
        ]
    }



def major_bull_confirmation_sequence_audit(weekly_states, regime_states=None,
                                           breakout_window=26, retest_window=13,
                                           pullback_tolerance_pct=5.0,
                                           forward_horizons=(13, 26, 52)):
    """研究趋势修复后是否依次突破前高、真实回踩、再收复；每一步只用当时已知数据。"""
    if breakout_window < 1 or retest_window < 1 or not 0 <= pullback_tolerance_pct < 100:
        raise ValueError("invalid sequence audit parameters")
    regime_by_date = {x["date"]: x.get("regime", "unresolved_transition")
                      for x in (regime_states or [])}
    closes = [float(x["close"]) for x in weekly_states]

    def forward_audit(confirm_i):
        result = {}
        base = closes[confirm_i]
        for horizon in forward_horizons:
            end_i = confirm_i + horizon
            if end_i >= len(closes):
                result[str(horizon)] = {"complete": False, "return_pct": None,
                                        "mfe_pct": None, "mae_pct": None}
                continue
            path = closes[confirm_i + 1:end_i + 1]
            result[str(horizon)] = {
                "complete": True,
                "return_pct": round((closes[end_i] / base - 1) * 100, 2),
                "mfe_pct": round((max(path) / base - 1) * 100, 2),
                "mae_pct": round((min(path) / base - 1) * 100, 2)
            }
        return result

    events = []
    i = 0
    while i < len(weekly_states):
        if not weekly_states[i].get("trend_reversal_watch", False):
            i += 1
            continue
        signal_i = i
        signal = weekly_states[i]
        while i + 1 < len(weekly_states) and weekly_states[i + 1].get("trend_reversal_watch", False):
            i += 1

        breakout = None
        breakout_last = min(len(weekly_states) - 1, signal_i + breakout_window)
        for j in range(signal_i + 1, breakout_last + 1):
            prior = closes[max(0, j - 26):j]
            if len(prior) == 26 and closes[j] > max(prior):
                breakout = j
                break

        retest = None
        pullback_i = None
        invalidated = False
        retest_window_complete = False
        if breakout is not None:
            floor = closes[breakout] * (1 - pullback_tolerance_pct / 100)
            retest_last = min(len(weekly_states) - 1, breakout + retest_window)
            retest_window_complete = len(weekly_states) - 1 >= breakout + retest_window
            for j in range(breakout + 1, retest_last + 1):
                if closes[j] < floor:
                    invalidated = True
                    break
                if closes[j] < closes[breakout]:
                    pullback_i = j
                elif pullback_i is not None and closes[j] >= closes[breakout]:
                    retest = j
                    break

        if breakout is None:
            status = ("no_breakout_within_window" if len(weekly_states) - 1 >= signal_i + breakout_window
                      else "pending_breakout_window")
        elif invalidated:
            status = "breakout_failed_pullback"
        elif retest is not None:
            status = "breakout_and_retest_held"
        elif retest_window_complete:
            status = "breakout_without_retest_confirmation"
        else:
            status = "pending_retest_window"

        events.append({
            "signal_date": signal["date"], "signal_close": closes[signal_i],
            "regime_at_signal": regime_by_date.get(signal["date"], "unresolved_transition"),
            "breakout_date": weekly_states[breakout]["date"] if breakout is not None else None,
            "breakout_close": closes[breakout] if breakout is not None else None,
            "breakout_wait_weeks": breakout - signal_i if breakout is not None else None,
            "pullback_date": weekly_states[pullback_i]["date"] if pullback_i is not None else None,
            "pullback_close": closes[pullback_i] if pullback_i is not None else None,
            "retest_hold_date": weekly_states[retest]["date"] if retest is not None else None,
            "retest_wait_weeks": retest - breakout if retest is not None and breakout is not None else None,
            "pullback_floor_pct": -pullback_tolerance_pct,
            "sequence_status": status,
            "confirmation_forward_audit": forward_audit(retest) if retest is not None else {},
            "causal_at_each_step": True
        })
        i += 1

    return {
        "method": "趋势修复观察episode首周之后26周内突破此前26周最高周收盘；突破后必须先出现至少一次低于突破位、但未跌破-5%容忍底线的周收盘回踩，再于13周窗口内重新收于突破位或之上。未走完窗口标记pending；跌破容忍底线标记失败。",
        "events": events, "event_count": len(events),
        "breakout_count": sum(x["breakout_date"] is not None for x in events),
        "breakout_and_retest_held_count": sum(x["sequence_status"] == "breakout_and_retest_held" for x in events),
        "pending_count": sum(x["sequence_status"].startswith("pending_") for x in events),
        "failed_pullback_count": sum(x["sequence_status"] == "breakout_failed_pullback" for x in events),
        "by_regime": {regime: {"count": sum(x["regime_at_signal"] == regime for x in events),
                               "dates": [x["signal_date"] for x in events if x["regime_at_signal"] == regime]}
                      for regime in sorted({x["regime_at_signal"] for x in events})},
        "research_only": True, "causal_at_each_step": True,
        "limitations": [
            "5%回踩容忍度、26周突破窗口和13周回踩窗口是研究参数，不是正式周期规则。",
            "回踩判断使用周收盘价，不含盘中低点；未走完观察窗口的事件标记pending，不判为失败。",
            "前瞻收益/MFE/MAE只在对应完整观察期可用时计算，使用周收盘价而非盘中极值。",
            "同一大级别周期内事件可能相关，数量不是独立样本或成功概率。",
            "历史背景标签只用于分组，不参与突破与回踩条件。"
        ]
    }



def major_bull_persistence_ablation(weekly_states, sequence_audit,
                                    persistence_weeks=(2, 3, 4),
                                    forward_horizons=(13, 26, 52),
                                    continuation_window=13,
                                    continuation_pct=3.0):
    """对已完成突破-真实回踩-重新收复序列，离线比较持续性与周线结构门槛。"""
    if any(x < 1 for x in persistence_weeks) or continuation_window < 1:
        raise ValueError("persistence and continuation windows must be positive")
    dates = [x["date"] for x in weekly_states]
    closes = [float(x["close"]) for x in weekly_states]
    index = {d: i for i, d in enumerate(dates)}

    def forward(i):
        result = {}
        for h in forward_horizons:
            end = i + h
            if end >= len(closes):
                result[str(h)] = {"complete": False, "return_pct": None,
                                 "mfe_pct": None, "mae_pct": None}
                continue
            path = closes[i+1:end+1]
            base = closes[i]
            result[str(h)] = {
                "complete": True,
                "return_pct": round((closes[end] / base - 1) * 100, 2),
                "mfe_pct": round((max(path) / base - 1) * 100, 2),
                "mae_pct": round((min(path) / base - 1) * 100, 2)
            }
        return result

    candidates = []
    for event in sequence_audit.get("events", []):
        if event.get("sequence_status") != "breakout_and_retest_held":
            continue
        confirm_date = event.get("retest_hold_date")
        breakout_date = event.get("breakout_date")
        if confirm_date not in index or breakout_date not in index:
            continue
        ci, bi = index[confirm_date], index[breakout_date]
        breakout_close = closes[bi]
        row = weekly_states[ci]
        ma_values = [row.get("ma20"), row.get("ma40"), row.get("ma60")]
        prior_i = ci - 4
        ma_ready = prior_i >= 0 and all(v is not None for v in ma_values) and all(
            weekly_states[prior_i].get(k) is not None for k in ("ma20", "ma40", "ma60"))
        ma_structure = bool(
            ma_ready and closes[ci] > float(ma_values[0]) > float(ma_values[1]) > float(ma_values[2])
            and float(ma_values[0]) > float(weekly_states[prior_i]["ma20"])
            and float(ma_values[1]) > float(weekly_states[prior_i]["ma40"])
            and float(ma_values[2]) > float(weekly_states[prior_i]["ma60"])
        )
        persistence = {}
        for required in persistence_weeks:
            future = closes[ci+1:ci+1+required]
            complete = len(future) == required
            persistence[str(required)] = {
                "complete": complete,
                "passed": all(x >= breakout_close for x in future) if complete else None,
                "observed_weeks": len(future),
                "added_delay_weeks": required if complete and all(x >= breakout_close for x in future) else None
            }
        future_cont = closes[ci+1:ci+1+continuation_window]
        continuation_complete = len(future_cont) == continuation_window
        continuation = {
            "complete": continuation_complete,
            "reached_threshold": bool(continuation_complete and
                max(future_cont) >= closes[ci] * (1 + continuation_pct / 100)),
            "observed_weeks": len(future_cont),
            "threshold_pct": continuation_pct
        }
        candidates.append({
            "signal_date": event["signal_date"],
            "breakout_date": breakout_date,
            "breakout_close": round(breakout_close, 3),
            "retest_confirm_date": confirm_date,
            "retest_confirm_close": round(closes[ci], 3),
            "regime_at_signal": event.get("regime_at_signal"),
            "ma_structure_at_confirmation": ma_structure if ma_ready else None,
            "ma_structure_data_ready": ma_ready,
            "persistence": persistence,
            "continuation_strength_outcome": continuation,
            "forward_from_retest_confirmation": forward(ci)
        })

    variants = {"baseline": lambda e: True}
    for n in persistence_weeks:
        variants[f"hold_{n}_weeks"] = lambda e, n=n: e["persistence"][str(n)]["passed"] is True
    variants["weekly_ma20_40_60_structure"] = lambda e: e["ma_structure_at_confirmation"] is True
    for n in persistence_weeks:
        variants[f"hold_{n}_weeks_plus_ma_structure"] = lambda e, n=n: (
            e["persistence"][str(n)]["passed"] is True and
            e["ma_structure_at_confirmation"] is True)

    ablation = {}
    for name, predicate in variants.items():
        accepted, rejected, pending = [], [], []
        for event in candidates:
            if name == "baseline":
                accepted.append(event)
                continue
            if name.startswith("hold_"):
                n = int(name.split("_")[1])
                check = event["persistence"][str(n)]
                if not check["complete"] or ("plus_ma_structure" in name and not event["ma_structure_data_ready"]):
                    pending.append(event)
                elif predicate(event):
                    accepted.append(event)
                else:
                    rejected.append(event)
            else:
                if not event["ma_structure_data_ready"]:
                    pending.append(event)
                elif predicate(event):
                    accepted.append(event)
                else:
                    rejected.append(event)
        delays = []
        accepted_forward = []
        for event in accepted:
            delay = int(name.split("_")[1]) if name.startswith("hold_") else 0
            delays.append(delay)
            accepted_i = index[event["retest_confirm_date"]] + delay
            accepted_forward.append(forward(accepted_i))
        ablation[name] = {
            "accepted_count": len(accepted),
            "rejected_count": len(rejected),
            "pending_count": len(pending),
            "median_added_delay_weeks": round(median(delays), 1) if delays else None,
            "accepted_dates": [
                dates[index[x["retest_confirm_date"]] + (int(name.split("_")[1]) if name.startswith("hold_") else 0)]
                for x in accepted
            ],
            "rejected_dates": [x["retest_confirm_date"] for x in rejected],
            "pending_dates": [x["retest_confirm_date"] for x in pending],
            "accepted_forward_audit": {
                str(h): {
                    "complete_count": sum(x[str(h)]["complete"] for x in accepted_forward),
                    "mean_return_pct": round(mean([
                        x[str(h)]["return_pct"] for x in accepted_forward if x[str(h)]["complete"]]), 2)
                        if any(x[str(h)]["complete"] for x in accepted_forward) else None,
                    "mean_mae_pct": round(mean([
                        x[str(h)]["mae_pct"] for x in accepted_forward if x[str(h)]["complete"]]), 2)
                        if any(x[str(h)]["complete"] for x in accepted_forward) else None
                } for h in forward_horizons
            }
        }

    return {
        "method": "只对V1.0.8已完成突破、真实回踩、重新收复的事件做离线消融。持续性要求重新收复后连续N周收盘不低于突破位；周线结构要求确认周收盘>MA20>MA40>MA60且三条均线均高于4周前。观察窗口未完成标记pending。另报告13周内是否较重新收复确认周收盘价再上涨3%，该项是未来结果诊断，不是可用实时过滤条件。",
        "baseline_sequence_event_count": len(candidates),
        "events": candidates,
        "variant_comparison": ablation,
        "continuation_strength_diagnostic": {
            "window_weeks": continuation_window,
            "threshold_pct": continuation_pct,
            "complete_count": sum(x["continuation_strength_outcome"]["complete"] for x in candidates),
            "reached_count": sum(x["continuation_strength_outcome"]["reached_threshold"] for x in candidates),
            "not_reached_count": sum(x["continuation_strength_outcome"]["complete"] and not x["continuation_strength_outcome"]["reached_threshold"] for x in candidates),
            "pending_count": sum(not x["continuation_strength_outcome"]["complete"] for x in candidates)
        },
        "research_only": True,
        "causal_filter_inputs": "所有持续性与均线结构门槛只使用确认周及之前数据；持续性门槛的确认日期按满足N周后的日期延迟计量。",
        "limitations": [
            "事件可能来自同一轮市场波动且彼此相关，数量不是独立周期样本或成功概率。",
            "持续性过滤会增加确认延迟；未来窗口未完成时必须保留pending，不得视为失败。",
            "周线均线结构可能在确认周之前已经形成，但本审计只检查重新收复周是否满足，不追溯改写信号日期。",
            "13周内再上涨3%是事后结果诊断，不能作为实时信号条件。",
            "前瞻收益按周收盘价计算，不含盘中极值、交易成本与滑点。",
            "本实验不修改策略A、正式六阶段、仓位阈值或定时任务。"
        ]
    }


def major_bull_post_confirmation_structure_audit(
        weekly_states, sequence_audit, horizons=(13, 26, 52),
        ma40_break_weeks=2, ma40_recovery_window=8):
    """评估突破回踩确认后中长期结构是否持续；前瞻窗口仅作结果审计。"""
    if any(h < 1 for h in horizons) or ma40_break_weeks < 1 or ma40_recovery_window < 1:
        raise ValueError("audit windows must be positive")
    dates = [x["date"] for x in weekly_states]
    closes = [float(x["close"]) for x in weekly_states]
    index = {d: i for i, d in enumerate(dates)}
    events = []

    for event in sequence_audit.get("events", []):
        if event.get("sequence_status") != "breakout_and_retest_held":
            continue
        confirm_date = event.get("retest_hold_date")
        if confirm_date not in index:
            continue
        ci = index[confirm_date]
        base = closes[ci]
        prior13 = closes[max(0, ci-13):ci]
        prior13_low = min(prior13) if len(prior13) == 13 else None
        prior13_high = max(prior13) if len(prior13) == 13 else None
        outcomes = {}
        first_ma40_break = None
        first_lower_low = None

        for horizon in horizons:
            future_rows = weekly_states[ci+1:ci+1+horizon]
            complete = len(future_rows) == horizon
            path = [float(x["close"]) for x in future_rows]
            if not path:
                outcomes[str(horizon)] = {
                    "complete": complete, "observed_weeks": 0,
                    "return_pct": None, "mfe_pct": None, "mae_pct": None,
                    "peak_to_trough_drawdown_pct": None,
                    "below_ma20_weeks": None, "below_ma40_weeks": None,
                    "max_consecutive_below_ma40": None,
                    "ma40_break_date": None, "ma40_recovered_within_window": None,
                    "broke_preconfirmation_13w_low": None
                }
                continue

            below20 = [float(r["close"]) < float(r["ma20"])
                       for r in future_rows if r.get("ma20") is not None]
            below40 = [float(r["close"]) < float(r["ma40"])
                       for r in future_rows if r.get("ma40") is not None]
            max_streak = streak = 0
            for flag in below40:
                streak = streak + 1 if flag else 0
                max_streak = max(max_streak, streak)

            break_i = None
            for k in range(len(future_rows)):
                r = future_rows[k]
                if (k + 1 >= ma40_break_weeks and r.get("ma40") is not None
                        and float(r["close"]) < float(r["ma40"])):
                    window = future_rows[k-ma40_break_weeks+1:k+1]
                    if (all(x.get("ma40") is not None and float(x["close"]) < float(x["ma40"])
                            for x in window) and
                        all(x.get("ma40") is not None and
                           (ci + k - ma40_break_weeks + 1 + q - 4 < 0 or
                            weekly_states[ci + k - ma40_break_weeks + 1 + q - 4].get("ma40") is None or
                            float(x["ma40"]) <= float(weekly_states[ci + k - ma40_break_weeks + 1 + q - 4]["ma40"]))
                            for q, x in enumerate(window))):
                        break_i = k - ma40_break_weeks + 1
                        break
            break_date = future_rows[break_i]["date"] if break_i is not None else None
            recovered = None
            if break_i is not None:
                recovery_slice = future_rows[break_i+1:break_i+1+ma40_recovery_window]
                recovered = any(x.get("ma40") is not None and
                                float(x["close"]) >= float(x["ma40"]) for x in recovery_slice)
            lower_low = bool(prior13_low is not None and min(path) < prior13_low)
            lower_low_date = next((r["date"] for r in future_rows
                                   if prior13_low is not None and float(r["close"]) < prior13_low), None)
            peak = base
            max_dd = 0.0
            for value in path:
                peak = max(peak, value)
                max_dd = min(max_dd, (value / peak - 1) * 100)
            result = {
                "complete": complete, "observed_weeks": len(path),
                "return_pct": round((path[-1] / base - 1) * 100, 2) if complete else None,
                "mfe_pct": round((max(path) / base - 1) * 100, 2),
                "mae_pct": round((min(path) / base - 1) * 100, 2),
                "peak_to_trough_drawdown_pct": round(max_dd, 2),
                "below_ma20_weeks": sum(below20),
                "below_ma40_weeks": sum(below40),
                "max_consecutive_below_ma40": max_streak,
                "ma40_break_date": break_date,
                "ma40_recovered_within_window": recovered,
                "broke_preconfirmation_13w_low": lower_low,
                "preconfirmation_13w_low": round(prior13_low, 3) if prior13_low is not None else None,
                "preconfirmation_13w_high": round(prior13_high, 3) if prior13_high is not None else None,
                "lower_low_date": lower_low_date
            }
            outcomes[str(horizon)] = result
            if break_date is not None and (first_ma40_break is None or break_date < first_ma40_break):
                first_ma40_break = break_date
            if lower_low_date is not None and (first_lower_low is None or lower_low_date < first_lower_low):
                first_lower_low = lower_low_date

        events.append({
            "signal_date": event.get("signal_date"),
            "regime_at_signal": event.get("regime_at_signal"),
            "breakout_date": event.get("breakout_date"),
            "retest_confirm_date": confirm_date,
            "retest_confirm_close": round(base, 3),
            "first_ma40_structural_break_date": first_ma40_break,
            "first_preconfirmation_13w_low_break_date": first_lower_low,
            "forward_structure": outcomes
        })

    summary = {}
    for horizon in horizons:
        key = str(horizon)
        complete_events = [e for e in events if e["forward_structure"][key]["complete"]]
        summary[key] = {
            "complete_event_count": len(complete_events),
            "ma40_break_count": sum(e["forward_structure"][key]["ma40_break_date"] is not None for e in complete_events),
            "ma40_recovered_count": sum(e["forward_structure"][key]["ma40_recovered_within_window"] is True for e in complete_events),
            "preconfirmation_13w_low_break_count": sum(e["forward_structure"][key]["broke_preconfirmation_13w_low"] is True for e in complete_events),
            "mean_return_pct": round(mean([e["forward_structure"][key]["return_pct"] for e in complete_events]), 2) if complete_events else None,
            "mean_mae_pct": round(mean([e["forward_structure"][key]["mae_pct"] for e in complete_events]), 2) if complete_events else None
        }
    return {
        "method": "对V1.0.8已完成突破、真实回踩、重新收复的事件，分别观察后续13/26/52周。记录周收盘低于MA20/MA40的周数、连续低于MA40长度、MA40下行且连续收盘失守的结构破坏、之后8周内收复情况，以及是否跌破确认前13周最低收盘。所有未来路径仅用于事后质量审计，不作为信号周过滤条件。",
        "event_count": len(events), "events": events,
        "horizon_summary": summary,
        "parameters": {"horizons_weeks": list(horizons),
                       "ma40_break_consecutive_weeks": ma40_break_weeks,
                       "ma40_recovery_window_weeks": ma40_recovery_window,
                       "prior_low_lookback_weeks": 13},
        "research_only": True, "causal_signal_date_inputs": True,
        "limitations": [
            "前瞻结构指标是确认后的结果审计，不能伪装成确认当时已知的过滤条件。",
            "周收盘价不能替代盘中高低点；MA40结构破坏需满足连续收盘低于MA40且MA40不高于对应4周前水平。",
            "跌破确认前13周最低收盘是结构恶化指标，不单独等同熊市确认。",
            "同一轮行情的事件可能高度相关，样本数量不代表独立周期概率。",
            "未完成13/26/52周窗口标记不完整，不外推收益或结构结论。",
            "本研究不修改策略A、正式六阶段、仓位阈值或定时任务。"
        ]
    }


def major_bull_breakdown_sensitivity_audit(
        weekly_states, sequence_audit, horizons=(13, 26, 52),
        ma40_streak_windows=(2, 3, 4), recovery_window=8):
    """比较确认后结构破坏触发器；未来数据只用于事后审计，不作为确认过滤。"""
    if any(h < 1 for h in horizons) or any(n < 1 for n in ma40_streak_windows) or recovery_window < 1:
        raise ValueError("audit windows must be positive")
    dates = [x["date"] for x in weekly_states]
    index = {d: i for i, d in enumerate(dates)}
    events = []
    for event in sequence_audit.get("events", []):
        if event.get("sequence_status") != "breakout_and_retest_held":
            continue
        confirm_date = event.get("retest_hold_date")
        if confirm_date not in index:
            continue
        ci = index[confirm_date]
        prior = weekly_states[max(0, ci-13):ci]
        prior_low = min(float(x["close"]) for x in prior) if len(prior) == 13 else None
        max_h = max(horizons)
        future = weekly_states[ci+1:ci+1+max_h]
        below = [x.get("ma40") is not None and float(x["close"]) < float(x["ma40"]) for x in future]
        simple_dates = {}
        for n in ma40_streak_windows:
            simple_dates[str(n)] = next((future[i]["date"] for i in range(n-1, len(future))
                if all(below[j] for j in range(i-n+1, i+1))), None)
        strict_date = None
        for i in range(1, len(future)):
            if i < 1 or not below[i-1] or not below[i]:
                continue
            ok = True
            for j in (i-1, i):
                gi = ci + 1 + j
                prev_i = gi - 4
                if prev_i >= 0:
                    old = weekly_states[prev_i].get("ma40")
                    now = future[j].get("ma40")
                    if old is not None and now is not None and float(now) > float(old):
                        ok = False
            if ok:
                strict_date = future[i]["date"]
                break
        low_date = next((x["date"] for x in future
                         if prior_low is not None and float(x["close"]) < prior_low), None)

        def recovery_after(trigger_date):
            if trigger_date is None:
                return None
            ti = next(i for i, x in enumerate(future) if x["date"] == trigger_date)
            return any(x.get("ma40") is not None and float(x["close"]) >= float(x["ma40"])
                       for x in future[ti+1:ti+1+recovery_window])

        trigger_dates = {
            **{f"ma40_below_{n}w": d for n, d in ((int(k), v) for k, v in simple_dates.items())},
            "strict_ma40_downtrend": strict_date,
            "prior_13w_low_break": low_date
        }
        trigger_delays = {
            name: (index[d] - ci if d is not None else None)
            for name, d in trigger_dates.items()
        }
        either_date = min((d for d in trigger_dates.values() if d is not None), default=None)
        both_date = (max(simple_dates.get("2") or "", low_date or "")
                     if simple_dates.get("2") and low_date else None)
        event_out = {
            "signal_date": event.get("signal_date"),
            "regime_at_signal": event.get("regime_at_signal"),
            "retest_confirm_date": confirm_date,
            "preconfirmation_13w_low": round(prior_low, 3) if prior_low is not None else None,
            "ma40_below_streak_trigger_dates": simple_dates,
            "strict_ma40_downtrend_trigger_date": strict_date,
            "preconfirmation_13w_low_break_date": low_date,
            "trigger_delay_weeks_after_confirmation": trigger_delays,
            "either_trigger_first_date": either_date,
            "both_2w_ma40_streak_and_prior_low_date": both_date,
            "recovery_within_8w": {
                **{f"ma40_below_{n}w": recovery_after(d) for n, d in
                   ((int(k), v) for k, v in simple_dates.items())},
                "strict_ma40_downtrend": recovery_after(strict_date),
                "prior_13w_low_break": recovery_after(low_date)
            },
            "horizons": {}
        }
        for h in horizons:
            rows_h = future[:h]
            complete = len(rows_h) == h
            def within(d):
                return d is not None and any(x["date"] == d for x in rows_h)
            triggers = {f"ma40_below_{n}w": within(d) for n, d in
                        ((int(k), v) for k, v in simple_dates.items())}
            triggers["strict_ma40_downtrend"] = within(strict_date)
            triggers["prior_13w_low_break"] = within(low_date)
            first_simple = min((d for d in simple_dates.values() if d and within(d)), default=None)
            low_in = low_date if within(low_date) else None
            triggers["either_ma40_streak_or_prior_low"] = bool(first_simple or low_in)
            triggers["both_ma40_streak_and_prior_low"] = bool(first_simple and low_in)
            event_out["horizons"][str(h)] = {
                "complete": complete, "observed_weeks": len(rows_h),
                "triggered": triggers,
                "first_ma40_streak_date": first_simple,
                "prior_low_break_date": low_in
            }
        events.append(event_out)

    summary = {}
    for h in horizons:
        key = str(h)
        complete = [e for e in events if e["horizons"][key]["complete"]]
        names = [f"ma40_below_{n}w" for n in ma40_streak_windows] + [
            "strict_ma40_downtrend", "prior_13w_low_break",
            "either_ma40_streak_or_prior_low", "both_ma40_streak_and_prior_low"]
        summary[key] = {
            "complete_event_count": len(complete),
            "trigger_counts": {name: sum(bool(e["horizons"][key]["triggered"][name]) for e in complete)
                               for name in names}
        }
    return {
        "method": "对每个已完成突破回踩确认事件，比较连续2/3/4周收盘低于MA40（不要求MA40斜率）、原严格MA40下行且连续失守、跌破确认前13周最低收盘，以及组合触发。触发后8周内重新站回MA40仅作为恢复/潜在误报诊断。",
        "event_count": len(events), "events": events, "horizon_summary": summary,
        "parameters": {"horizons_weeks": list(horizons),
                       "ma40_below_streak_weeks": list(ma40_streak_windows),
                       "recovery_window_weeks": recovery_window,
                       "prior_low_lookback_weeks": 13},
        "research_only": True, "causal_inputs_at_confirmation": True,
        "limitations": [
            "所有触发均发生在突破回踩确认之后；仅作确认后风险监测条件研究，不回溯修改原确认日。",
            "8周内收复MA40是事后恢复诊断，不等同于误报的统计真值。",
            "不同事件可能来自同一轮行情，不能把事件数解释为独立样本概率。",
            "未完成的13/26/52周窗口保留不完整状态，不外推。",
            "本实验不修改策略A、正式六阶段、仓位阈值或定时任务。"
        ]
    }



def trend_reversal_episode_risk_cohort_audit(
        weekly_states, regime_states, horizons=(13, 26, 52),
        ma40_streak_windows=(2, 3, 4), recovery_window=8,
        severe_drawdown_pct=20.0, severe_drawdown_thresholds=(15.0, 20.0, 25.0)):
    """在全部趋势修复观察episode中审计结构风险预警；独立于是否最终完成突破回踩确认。"""
    if any(h < 1 for h in horizons) or any(n < 1 for n in ma40_streak_windows):
        raise ValueError("audit windows must be positive")
    if recovery_window < 1 or not 0 < severe_drawdown_pct < 100:
        raise ValueError("invalid recovery or drawdown threshold")
    if not severe_drawdown_thresholds or any(not 0 < x < 100 for x in severe_drawdown_thresholds):
        raise ValueError("severe drawdown thresholds must be between 0 and 100")
    dates = [x["date"] for x in weekly_states]
    index = {d: i for i, d in enumerate(dates)}
    regimes = {x["date"]: x.get("regime", "unresolved_transition") for x in regime_states}
    episodes, active = [], []
    for row in weekly_states:
        if row.get("trend_reversal_watch", False):
            active.append(row)
        elif active:
            episodes.append(active)
            active = []
    if active:
        episodes.append(active)

    events = []
    for ep in episodes:
        signal = ep[0]
        si = index[signal["date"]]
        base = float(signal["close"])
        prior = weekly_states[max(0, si-13):si]
        prior_low = min((float(x["close"]) for x in prior), default=None) if len(prior) == 13 else None
        future = weekly_states[si+1:si+1+max(horizons)]
        below = [x.get("ma40") is not None and float(x["close"]) < float(x["ma40"]) for x in future]
        streak_dates = {}
        for n in ma40_streak_windows:
            streak_dates[str(n)] = next((future[i]["date"] for i in range(n-1, len(future))
                if all(below[j] for j in range(i-n+1, i+1))), None)
        strict_date = None
        for i in range(1, len(future)):
            if not (below[i-1] and below[i]):
                continue
            indices = (si + i, si + i + 1)
            if all(
                gi >= 4 and weekly_states[gi].get("ma40") is not None
                and weekly_states[gi-4].get("ma40") is not None
                and float(weekly_states[gi]["ma40"]) <= float(weekly_states[gi-4]["ma40"])
                for gi in indices
            ):
                strict_date = future[i]["date"]
                break
        low_break_date = next((x["date"] for x in future
                               if prior_low is not None and float(x["close"]) < prior_low), None)
        severe_dates = {
            str(int(threshold)): next((x["date"] for x in future
                if float(x["close"]) <= base * (1-threshold/100)), None)
            for threshold in sorted(set(severe_drawdown_thresholds) | {float(severe_drawdown_pct)})
        }
        severe_date = severe_dates[str(int(severe_drawdown_pct))]
        trigger_dates = {
            **{f"ma40_below_{n}w": d for n, d in ((int(k), v) for k, v in streak_dates.items())},
            "strict_ma40_downtrend": strict_date,
            "prior_13w_low_break": low_break_date
        }

        def weeks_after(d):
            return index[d] - si if d is not None else None

        def recovered_ma40(d):
            if d is None:
                return None
            ti = next((i for i, x in enumerate(future) if x["date"] == d), None)
            if ti is None:
                return None
            return any(x.get("ma40") is not None and float(x["close"]) >= float(x["ma40"])
                       for x in future[ti+1:ti+1+recovery_window])

        trigger_diagnostics = {}
        for name, trigger_date in trigger_dates.items():
            delay = weeks_after(trigger_date)
            trigger_diagnostics[name] = {
                "date": trigger_date, "weeks_after_signal": delay,
                "before_20pct_drawdown": bool(trigger_date and severe_date and trigger_date <= severe_date),
                "after_20pct_drawdown": bool(trigger_date and severe_date and trigger_date > severe_date),
                "no_20pct_drawdown_in_observed_window": severe_date is None,
                "no_20pct_drawdown_in_complete_52w_window": bool(len(future) >= 52 and severe_date is None),
                "52w_outcome_complete": len(future) >= 52,
                "recovered_ma40_within_8w": recovered_ma40(trigger_date),
                "relative_to_severe_thresholds": {
                    threshold: {
                        "first_drawdown_date": severe_dates[threshold],
                        "trigger_before_drawdown": bool(trigger_date and severe_dates[threshold] and trigger_date <= severe_dates[threshold]),
                        "trigger_after_drawdown": bool(trigger_date and severe_dates[threshold] and trigger_date > severe_dates[threshold])
                    } for threshold in severe_dates
                }
            }
        horizons_out = {}
        for h in horizons:
            path = future[:h]
            complete = len(path) == h
            triggers = {name: bool(d and any(x["date"] == d for x in path))
                        for name, d in trigger_dates.items()}
            path_closes = [float(x["close"]) for x in path]
            horizons_out[str(h)] = {
                "complete": complete, "observed_weeks": len(path),
                "return_pct": round((path_closes[-1]/base-1)*100, 2) if complete else None,
                "close_mfe_pct": round((max(path_closes)/base-1)*100, 2) if complete else None,
                "close_mae_pct": round((min(path_closes)/base-1)*100, 2) if complete else None,
                "severe_20pct_drawdown": bool(complete and min(path_closes) <= base*(1-severe_drawdown_pct/100)) if complete else None,
                "severe_drawdown_by_threshold": {
                    threshold: (bool(complete and min(path_closes) <= base*(1-float(threshold)/100)) if complete else None)
                    for threshold in severe_dates
                },
                "triggered": triggers
            }
        events.append({
            "signal_date": signal["date"], "signal_close": round(base, 3),
            "episode_end_date": ep[-1]["date"], "episode_weeks": len(ep),
            "regime_at_signal": regimes.get(signal["date"], "unresolved_transition"),
            "pre_signal_13w_low": round(prior_low, 3) if prior_low is not None else None,
            "first_20pct_drawdown_date": severe_date,
            "first_severe_drawdown_dates": severe_dates,
            "trigger_diagnostics": trigger_diagnostics,
            "forward_horizons": horizons_out
        })

    by_regime = {}
    for regime in sorted({x["regime_at_signal"] for x in events}):
        subset = [x for x in events if x["regime_at_signal"] == regime]
        item = {"episode_count": len(subset), "horizons": {}}
        for h in horizons:
            complete = [x for x in subset if x["forward_horizons"][str(h)]["complete"]]
            item["horizons"][str(h)] = {
                "complete_count": len(complete),
                "severe_20pct_drawdown_count": sum(x["forward_horizons"][str(h)]["severe_20pct_drawdown"] for x in complete),
                "mean_return_pct": round(mean([x["forward_horizons"][str(h)]["return_pct"] for x in complete]), 2) if complete else None,
                "trigger_counts": {
                    name: sum(x["forward_horizons"][str(h)]["triggered"].get(name, False) for x in complete)
                    for name in [f"ma40_below_{n}w" for n in ma40_streak_windows] +
                                ["strict_ma40_downtrend", "prior_13w_low_break"]
                }
            }
        item["trigger_outcome_diagnostics"] = {
            name: {
                "triggered_episode_count": sum(x["trigger_diagnostics"][name]["date"] is not None for x in subset),
                "before_20pct_drawdown_count": sum(x["trigger_diagnostics"][name]["before_20pct_drawdown"] for x in subset),
                "after_20pct_drawdown_count": sum(x["trigger_diagnostics"][name]["after_20pct_drawdown"] for x in subset),
                "no_20pct_drawdown_in_complete_52w_window_count": sum(
                    x["trigger_diagnostics"][name]["date"] is not None and
                    x["trigger_diagnostics"][name]["no_20pct_drawdown_in_complete_52w_window"] for x in subset),
                "incomplete_52w_without_20pct_drawdown_yet_count": sum(
                    x["trigger_diagnostics"][name]["date"] is not None and
                    x["trigger_diagnostics"][name]["52w_outcome_complete"] is False and
                    x["trigger_diagnostics"][name]["no_20pct_drawdown_in_observed_window"] for x in subset),
                "recovered_ma40_within_8w_count": sum(x["trigger_diagnostics"][name]["recovered_ma40_within_8w"] is True for x in subset)
            } for name in [f"ma40_below_{n}w" for n in ma40_streak_windows] +
                          ["strict_ma40_downtrend", "prior_13w_low_break"]
        }
        by_regime[regime] = item
    return {
        "method": "纳入全部连续trend_reversal_watch观察episode，不要求最终完成前高突破/回踩确认；信号周背景分类只用当周及此前数据。比较连续2/3/4周低于MA40、MA40下行且连续失守、跌破信号前13周最低收盘。20%从信号周收盘计算的未来回撤仅作为独立事后严重恶化标签，不参与触发；同时报告触发先后、8周内收复MA40和13/26/52周前瞻结果。",
        "episode_count": len(events), "events": events, "by_regime": by_regime,
        "parameters": {"horizons_weeks": list(horizons),
                       "ma40_below_streak_weeks": list(ma40_streak_windows),
                       "recovery_window_weeks": recovery_window,
                       "severe_drawdown_from_signal_close_pct": severe_drawdown_pct,
                       "prior_low_lookback_weeks": 13},
        "research_only": True, "causal_at_signal": True,
        "limitations": [
            "20%未来回撤是事后结果标签，不是实时信号，也不是唯一正确的熊市定义。",
            "8周内收复MA40是预警持续性诊断，不自动等于误报。",
            "事件来自同一历史市场的重叠行情，episode不是独立样本，分组计数不能解释为概率或准确率。",
            "未完成前瞻窗口不外推；不同背景标签可能存在边界误分。",
            "该队列扩大覆盖，但只纳入趋势修复观察episode，不能代表所有市场周或所有牛熊周期。"
        ]
    }


def trend_reversal_dedup_sensitivity_audit(cohort, dedup_windows=(13, 26, 39),
                                            drawdown_thresholds=(15, 20, 25)):
    """以信号日期聚类去重，检查结论对窗口和代表事件选择的敏感性。"""
    events = sorted(cohort.get("events", []), key=lambda x: x["signal_date"])
    if any(w < 1 for w in dedup_windows) or any(not 0 < x < 100 for x in drawdown_thresholds):
        raise ValueError("invalid deduplication or drawdown sensitivity parameters")
    def week_distance(a, b):
        return (date.fromisoformat(b) - date.fromisoformat(a)).days / 7.0
    def severity(event):
        h = event.get("forward_horizons", {}).get("52", {})
        if h.get("complete"):
            return h.get("close_mae_pct", 0.0)
        observed = event.get("first_severe_drawdown_dates", {})
        return -max((int(k) for k, v in observed.items() if v), default=0)
    output = {}
    for window in dedup_windows:
        clusters = []
        for event in events:
            if not clusters or week_distance(clusters[-1][0]["signal_date"], event["signal_date"]) > window:
                clusters.append([event])
            else:
                clusters[-1].append(event)
        representatives = {
            "earliest_signal": [c[0] for c in clusters],
            "most_severe_52w_path": [min(c, key=severity) for c in clusters],
            "longest_watch_episode": [max(c, key=lambda x: (x["episode_weeks"], x["signal_date"])) for c in clusters]
        }
        rule_results = {}
        for rule, selected in representatives.items():
            threshold_results = {}
            for threshold in drawdown_thresholds:
                key = str(int(threshold))
                complete = [e for e in selected if e.get("forward_horizons", {}).get("52", {}).get("complete")]
                hits = [e for e in complete if e.get("forward_horizons", {}).get("52", {}).get("severe_drawdown_by_threshold", {}).get(key)]
                trigger_results = {}
                trigger_names = sorted({name for e in selected for name in e.get("trigger_diagnostics", {})})
                for name in trigger_names:
                    before = sum(
                        e.get("trigger_diagnostics", {}).get(name, {}).get("relative_to_severe_thresholds", {}).get(key, {}).get("trigger_before_drawdown", False)
                        for e in selected
                    )
                    after = sum(
                        e.get("trigger_diagnostics", {}).get(name, {}).get("relative_to_severe_thresholds", {}).get(key, {}).get("trigger_after_drawdown", False)
                        for e in selected
                    )
                    triggered = sum(e.get("trigger_diagnostics", {}).get(name, {}).get("date") is not None for e in selected)
                    trigger_results[name] = {"triggered_events": triggered, "before_drawdown": before, "after_drawdown": after}
                threshold_results[key] = {
                    "complete_52w_count": len(complete),
                    "drawdown_hit_count": len(hits),
                    "drawdown_not_hit_count": len(complete) - len(hits),
                    "trigger_timing": trigger_results
                }
            rule_results[rule] = {
                "deduplicated_event_count": len(selected),
                "cluster_sizes": [len(c) for c in clusters],
                "selected_signal_dates": [e["signal_date"] for e in selected],
                "drawdown_thresholds": threshold_results
            }
        output[str(window)] = {
            "window_weeks": window,
            "cluster_count": len(clusters),
            "raw_event_count": len(events),
            "rules": rule_results
        }
    regime_sensitivity = {}
    all_regimes = sorted({e.get("regime_at_signal", "unresolved_transition") for e in events})
    for window in dedup_windows:
        regime_sensitivity[str(window)] = {}
        for regime in all_regimes:
            subset = [e for e in events if e.get("regime_at_signal", "unresolved_transition") == regime]
            clusters = []
            for event in subset:
                if not clusters or week_distance(clusters[-1][0]["signal_date"], event["signal_date"]) > window:
                    clusters.append([event])
                else:
                    clusters[-1].append(event)
            selected = [c[0] for c in clusters]
            threshold_stats = {}
            for threshold in drawdown_thresholds:
                key = str(int(threshold))
                complete = [e for e in selected if e.get("forward_horizons", {}).get("52", {}).get("complete")]
                hits = [e for e in complete if e.get("forward_horizons", {}).get("52", {}).get("severe_drawdown_by_threshold", {}).get(key)]
                trigger_stats = {}
                names = sorted({name for e in selected for name in e.get("trigger_diagnostics", {})})
                for name in names:
                    trigger_stats[name] = {
                        "triggered": sum(e.get("trigger_diagnostics", {}).get(name, {}).get("date") is not None for e in selected),
                        "before_drawdown": sum(e.get("trigger_diagnostics", {}).get(name, {}).get("relative_to_severe_thresholds", {}).get(key, {}).get("trigger_before_drawdown", False) for e in selected),
                        "after_drawdown": sum(e.get("trigger_diagnostics", {}).get(name, {}).get("relative_to_severe_thresholds", {}).get(key, {}).get("trigger_after_drawdown", False) for e in selected),
                        "recovered_ma40_within_8w": sum(e.get("trigger_diagnostics", {}).get(name, {}).get("recovered_ma40_within_8w") is True for e in selected)
                    }
                threshold_stats[key] = {
                    "complete_52w_count": len(complete),
                    "drawdown_hit_count": len(hits),
                    "drawdown_not_hit_count": len(complete) - len(hits),
                    "trigger_timing": trigger_stats
                }
            regime_sensitivity[str(window)][regime] = {
                "raw_episode_count": len(subset),
                "deduplicated_count": len(selected),
                "cluster_sizes": [len(c) for c in clusters],
                "drawdown_thresholds": threshold_stats
            }
    return {
        "method": "按信号日期与每簇最早信号的周数差进行贪心聚类；13/26/39周窗口分别去重。代表事件比较最早信号、52周路径最严重事件、最长观察episode。严重回撤阈值按信号周收盘价的未来15/20/25%下跌定义，仅为事后结果标签。",
        "raw_event_count": len(events),
        "dedup_windows_weeks": list(dedup_windows),
        "drawdown_thresholds_pct": list(drawdown_thresholds),
        "by_window": output,
        "by_regime": regime_sensitivity,
        "limitations": [
            "去重聚类是研究口径，不代表客观独立牛熊周期；簇内代表事件规则会改变样本构成。",
            "52周未完成的事件不计入52周回撤命中/未命中分母。",
            "15/20/25%为相对信号周收盘价的未来下跌标签，不是实时触发条件或正式熊市定义。",
            "事件样本来自同一指数历史，仍有跨簇相关性，不能解释为独立样本概率或准确率。"
        ]
    }


def full_cycle_phase_signal_audit(label_audit, bear_audit, realtime_audit, weekly_states=None,
                                  transition_weeks=13, as_of_date=None):
    """将因果周线候选/确认episode映射到完整历史牛熊区间，检验内部调整与熊市趋势信号的区分度。"""
    if transition_weeks < 0:
        raise ValueError("transition_weeks must be non-negative")
    bull_cycles = sorted(
        [x for x in label_audit.get("cycles", []) if x.get("cycle_type") == "major_bull_candidate"],
        key=lambda x: x["start_trough_date"]
    )
    bear_phases = sorted(
        [x for x in bear_audit.get("regimes", [])
         if x.get("status") in ("historical_bear_phase_candidate", "open_bear_phase_trough_unconfirmed")],
        key=lambda x: x["start_peak_date"]
    )
    quality = realtime_audit.get("signal_quality_audit", {})
    episodes = []
    for stage, key in (("candidate", "candidate_episodes"), ("confirmed", "confirmation_episodes")):
        for ep in quality.get(key, []):
            signal_date = ep.get("first_trigger_date")
            if signal_date:
                episodes.append({
                    "stage": stage, "direction": ep["direction"],
                    "signal_date": signal_date,
                    "episode_start": ep["start_date"], "episode_end": ep["end_date"]
                })
    episodes.sort(key=lambda x: (x["signal_date"], x["stage"], x["direction"]))
    buffer_days = transition_weeks * 7
    weekly_states = weekly_states or []
    weekly_dates = [date.fromisoformat(x["date"]) for x in weekly_states]
    weekly_closes = [float(x["close"]) for x in weekly_states]
    weekly_index = {x["date"]: i for i, x in enumerate(weekly_states)}

    def risk_triggers(start_d, end_d):
        names = ("prior_13w_low_break", "ma40_below_2w", "ma40_below_3w",
                 "ma40_below_4w", "strict_ma40_downtrend")
        found = {name: None for name in names}
        interior_start = start_d + timedelta(days=buffer_days)
        interior_found = {name: None for name in names}
        streak = 0
        previous_strict_active = False
        for i, row in enumerate(weekly_states):
            d = weekly_dates[i]
            if d > end_d:
                break
            ma40 = row.get("ma40")
            below = ma40 is not None and float(row["close"]) < float(ma40)
            streak = streak + 1 if below else 0
            strict_active = False
            if i >= 5:
                prev = weekly_states[i-1]
                ma40_four_weeks_ago = weekly_states[i-4].get("ma40")
                ma40_four_weeks_before_prev = weekly_states[i-5].get("ma40")
                ma40_prev = prev.get("ma40")
                two_below = (ma40_prev is not None and ma40 is not None
                             and float(prev["close"]) < float(ma40_prev)
                             and float(row["close"]) < float(ma40))
                slopes_down = (ma40_four_weeks_ago is not None
                               and ma40_four_weeks_before_prev is not None
                               and float(ma40) <= float(ma40_four_weeks_ago)
                               and float(ma40_prev) <= float(ma40_four_weeks_before_prev))
                strict_active = bool(two_below and slopes_down)
            if d >= start_d:
                candidates = {}
                for n in (2, 3, 4):
                    key = f"ma40_below_{n}w"
                    if streak == n:
                        candidates[key] = d.isoformat()
                if i >= 13 and weekly_closes[i] < min(weekly_closes[i-13:i]):
                    candidates["prior_13w_low_break"] = d.isoformat()
                if strict_active and not previous_strict_active:
                    candidates["strict_ma40_downtrend"] = d.isoformat()
                for name, signal_date in candidates.items():
                    if found[name] is None:
                        found[name] = signal_date
                    if d >= interior_start and interior_found[name] is None:
                        interior_found[name] = signal_date
            previous_strict_active = strict_active
        def order_dates(values, base):
            return sorted(
                ({"name": name, "date": dt,
                  "weeks_after_phase_start": round((date.fromisoformat(dt)-base).days/7, 2)}
                 for name, dt in values.items() if dt),
                key=lambda x: (x["date"], x["name"])
            )
        return found, order_dates(found, start_d), interior_found, order_dates(interior_found, start_d)
    def summarize_interval(kind, start, end, status, identity):
        start_d = date.fromisoformat(start)
        end_d = date.fromisoformat(end) if end else date.fromisoformat(as_of_date or realtime_audit.get("latest_week"))
        if end_d < start_d:
            return None
        expected = "bull" if kind == "major_bull" else "bear"
        interior_start = start_d + timedelta(days=buffer_days)
        interior_end = end_d - timedelta(days=buffer_days)
        rows = []
        for ep in episodes:
            d = date.fromisoformat(ep["signal_date"])
            if not start_d <= d <= end_d:
                continue
            if d < interior_start or d > interior_end:
                location = "turning_transition_window"
            else:
                location = "phase_interior"
            rows.append({
                **ep, "location": location,
                "directional_alignment": "with_phase" if ep["direction"] == expected else "against_phase",
                "weeks_from_phase_start": round((d-start_d).days/7, 2),
                "weeks_to_phase_end": round((end_d-d).days/7, 2) if end else None
            })
        interior = [x for x in rows if x["location"] == "phase_interior"]
        transition = [x for x in rows if x["location"] == "turning_transition_window"]
        aligned = [x for x in interior if x["directional_alignment"] == "with_phase"]
        opposed = [x for x in interior if x["directional_alignment"] == "against_phase"]
        first_aligned = min(aligned, key=lambda x: x["signal_date"]) if aligned else None
        counts = {}
        for location_name, group in (("phase_interior", interior), ("turning_transition_window", transition)):
            counts[location_name] = {
                "total": len(group),
                "candidate_with_phase": sum(x["stage"] == "candidate" and x["directional_alignment"] == "with_phase" for x in group),
                "candidate_against_phase": sum(x["stage"] == "candidate" and x["directional_alignment"] == "against_phase" for x in group),
                "confirmed_with_phase": sum(x["stage"] == "confirmed" and x["directional_alignment"] == "with_phase" for x in group),
                "confirmed_against_phase": sum(x["stage"] == "confirmed" and x["directional_alignment"] == "against_phase" for x in group)
            }
        risk_dates, risk_order, risk_interior_dates, risk_interior_order = risk_triggers(start_d, end_d)
        return {
            "phase_type": kind, "identity": identity, "start_date": start,
            "end_date": end, "as_of_date": end_d.isoformat() if end is None else None,
            "status": status, "duration_weeks": round((end_d-start_d).days/7, 2),
            "transition_buffer_weeks_each_side": transition_weeks,
            "structural_risk_trigger_dates": risk_dates,
            "structural_risk_trigger_order": risk_order,
            "structural_risk_trigger_dates_after_transition_buffer": risk_interior_dates,
            "structural_risk_trigger_order_after_transition_buffer": risk_interior_order,
            "signal_counts": counts,
            "first_with_phase_signal": first_aligned,
            "first_with_phase_signal_delay_weeks": first_aligned["weeks_from_phase_start"] if first_aligned else None,
            "interior_counter_direction_signals": len(opposed),
            "signals": rows
        }

    phases = []
    for cycle in bull_cycles:
        phase = summarize_interval("major_bull", cycle["start_trough_date"], cycle["peak_date"],
                                   "retrospective_cycle_candidate",
                                   f'{cycle["start_trough_date"]}__{cycle["peak_date"]}')
        if phase:
            phases.append(phase)
    for bear in bear_phases:
        end = bear.get("end_trough_date")
        phase = summarize_interval("bear_market", bear["start_peak_date"], end,
                                   bear.get("status", "unknown"),
                                   f'{bear["start_peak_date"]}__{end or "open"}')
        if phase:
            phases.append(phase)
    phases.sort(key=lambda x: (x["start_date"], x["phase_type"]))
    summary = {}
    for kind in ("major_bull", "bear_market"):
        subset = [x for x in phases if x["phase_type"] == kind]
        summary[kind] = {
            "phase_count": len(subset),
            "completed_phase_count": sum(x["end_date"] is not None for x in subset),
            "open_phase_count": sum(x["end_date"] is None for x in subset),
            "interior_signals": {
                key: sum(x["signal_counts"]["phase_interior"][key] for x in subset)
                for key in ("total", "candidate_with_phase", "candidate_against_phase",
                            "confirmed_with_phase", "confirmed_against_phase")
            },
            "transition_signals": {
                key: sum(x["signal_counts"]["turning_transition_window"][key] for x in subset)
                for key in ("total", "candidate_with_phase", "candidate_against_phase",
                            "confirmed_with_phase", "confirmed_against_phase")
            },
            "phases_with_no_aligned_interior_signal": sum(x["first_with_phase_signal"] is None for x in subset),
            "phase_details": [x["identity"] for x in subset]
        }
    return {
        "method": "使用多数阈值支持的历史大级别上涨候选（谷底至顶部）及相邻候选之间的熊市区间作为事后阶段参照；将每周仅用当周及此前数据生成的候选/确认episode映射到区间。每个阶段首尾各排除指定周数作为转换观察带，分别统计阶段内部同向/反向信号与转换带信号。",
        "transition_buffer_weeks_each_side": transition_weeks,
        "structural_risk_trigger_comparison": {
            "method": "对每个完整牛熊阶段，从阶段起点起比较前13周低点跌破、连续2/3/4周收盘低于MA40、MA40下行且连续两周失守的首次触发日期；所有条件只使用触发周及此前周线。",
            "phase_order": [{
                "phase_type": p["phase_type"], "identity": p["identity"],
                "trigger_order": p["structural_risk_trigger_order"],
                "trigger_order_after_transition_buffer": p["structural_risk_trigger_order_after_transition_buffer"]
            } for p in phases],
            "limitations": ["历史阶段起点是事后锚点；触发顺序只用于回看结构，不证明实时可提前知道周期边界。",
                            "前13周低点破坏和MA40触发是结构预警，不直接等同熊市确认。"]
        },
        "bull_phase_count": len(bull_cycles), "bear_phase_count": len(bear_phases),
        "signal_episode_count": len(episodes),
        "summary": summary, "phases": phases,
        "limitations": [
            "阶段边界来自事后历史周期重建，只用于归因，不是当时可知的实时标签。",
            "候选与确认episode分别统计；同一行情可出现多个相关episode，不是独立样本。",
            "首尾转换带宽度是研究分层参数；不同宽度会改变内部与转换信号的分配。",
            "没有同向信号不代表漏报；反向信号也不自动等于误报，需结合周期结构判断。",
            "最新开放熊市段没有确认底部，不能视为完整熊市周期。"
        ],
        "research_only": True, "causal_signal_generation": True,
        "retrospective_phase_labels": True
    }



def rolling_walk_forward_full_cycle_audit(weekly, label_audit, bear_audit, transition_windows=(8, 13, 20), consecutive_weeks=3, start_date=START_DATE):
    """逐周截断历史数据计算信号；事后标签只用于归因。"""
    if consecutive_weeks < 1:
        raise ValueError("consecutive_weeks must be positive")
    windows = tuple(int(x) for x in transition_windows)
    if not windows or any(x < 0 for x in windows) or len(set(windows)) != len(windows):
        raise ValueError("transition_windows must be unique non-negative integers")
    closes = [float(x[1]) for x in weekly]
    keys = ("bull_candidate", "bear_candidate", "bull_confirmed", "bear_confirmed")
    raw = {k: [] for k in keys}
    states = []
    for i, (d, close) in enumerate(weekly):
        if d < start_date:
            continue
        hist = closes[:i+1]
        m20, m40, m60 = sma(hist,20), sma(hist,40), sma(hist,60)
        p20 = sma(hist[:-4],20) if len(hist)>=24 else None
        p40 = sma(hist[:-4],40) if len(hist)>=44 else None
        ready = all(x is not None for x in (m20,m40,m60,p20,p40))
        flags = {
            "bull_candidate": bool(ready and close>m20 and m20>p20),
            "bear_candidate": bool(ready and close<m20 and m20<p20),
            "bull_confirmed": bool(ready and close>m20>m40>m60 and m20>p20 and m40>p40),
            "bear_confirmed": bool(ready and close<m20<m40 and m20<p20 and m40<p40)
        }
        row={"date":d.isoformat(),"close":round(close,3),"ready":ready}
        for k in keys:
            raw[k].append(flags[k])
            run=0
            for v in reversed(raw[k]):
                if not v: break
                run+=1
            row[k]=run>=consecutive_weeks
            row[k+"_run"]=run
        active=[k for k in keys if row[k]]
        row["active_states"]=active
        row["primary_state"]=next((k for k in ("bull_confirmed","bear_confirmed","bull_candidate","bear_candidate") if k in active),"neutral_transition")
        states.append(row)
    episodes=[]; transitions=[]
    for k in keys:
        current=None
        for row in states:
            if row[k] and current is None:
                current={"signal":k,"direction":k.split("_")[0],"stage":"confirmed" if k.endswith("confirmed") else "candidate","start_date":row["date"],"trigger_date":row["date"],"end_date":row["date"],"weeks":0}
                transitions.append({"date":row["date"],"signal":k,"transition":"activated"})
            if row[k] and current is not None:
                current["end_date"]=row["date"]; current["weeks"]+=1
            elif not row[k] and current is not None:
                current["status"]="revoked"; current["revoked_date"]=row["date"]
                episodes.append(current); transitions.append({"date":row["date"],"signal":k,"transition":"revoked"}); current=None
        if current is not None:
            current["status"]="open_at_as_of"; episodes.append(current)
    candidate_eps=[e for e in episodes if e["stage"]=="candidate"]
    confirmed_eps=[e for e in episodes if e["stage"]=="confirmed"]
    for candidate in candidate_eps:
        c0=date.fromisoformat(candidate["start_date"])
        c1=date.fromisoformat(candidate["end_date"])
        linked=[e for e in confirmed_eps if e["direction"]==candidate["direction"]
                and date.fromisoformat(e["start_date"])<=c1+timedelta(weeks=2)
                and date.fromisoformat(e["end_date"])>=c0]
        candidate["linked_confirmation_start"]=linked[0]["start_date"] if linked else None
        if linked:
            candidate["status"]="advanced_to_confirmation"
        elif candidate["status"]=="revoked":
            candidate["status"]="revoked_without_confirmation"
    phases=[]
    bull=[{"type":"major_bull","start":x["start_trough_date"],"end":x["peak_date"],"status":"retrospective_completed_bull_reference"} for x in label_audit.get("cycles",[]) if x.get("cycle_type")=="major_bull_candidate"]
    bear=[{"type":"bear_market","start":x["start_peak_date"],"end":x.get("end_trough_date"),"status":x.get("status","unknown")} for x in bear_audit.get("regimes",[]) if x.get("status") in ("historical_bear_phase_candidate","open_bear_phase_trough_unconfirmed")]
    latest=states[-1]["date"] if states else None
    for phase in sorted(bull+bear,key=lambda x:(x["start"],x["type"])):
        a=date.fromisoformat(phase["start"]); b=date.fromisoformat(phase["end"]) if phase["end"] else date.fromisoformat(latest)
        expected="bull" if phase["type"]=="major_bull" else "bear"
        eps=[]
        for ep in episodes:
            sd=date.fromisoformat(ep["trigger_date"])
            if a<=sd<=b:
                eps.append({**ep,"alignment":"with_phase" if ep["direction"]==expected else "against_phase","weeks_from_start":round((sd-a).days/7,2)})
        aligned=sorted([e for e in eps if e["alignment"]=="with_phase"],key=lambda e:e["trigger_date"])
        opposing=[e for e in eps if e["alignment"]=="against_phase"]
        first_c=next((e for e in aligned if e["stage"]=="candidate"),None)
        first_f=next((e for e in aligned if e["stage"]=="confirmed"),None)
        sensitivity={}
        for w in windows:
            lo,hi=a+timedelta(weeks=w),b-timedelta(weeks=w)
            inside=[e for e in eps if lo<=date.fromisoformat(e["trigger_date"])<=hi]
            edge=[e for e in eps if e not in inside]
            sensitivity[str(w)]={"transition_buffer_weeks_each_side":w,"interior_episode_count":len(inside),"interior_aligned_candidate":sum(e["alignment"]=="with_phase" and e["stage"]=="candidate" for e in inside),"interior_aligned_confirmed":sum(e["alignment"]=="with_phase" and e["stage"]=="confirmed" for e in inside),"interior_opposing_candidate":sum(e["alignment"]=="against_phase" and e["stage"]=="candidate" for e in inside),"interior_opposing_confirmed":sum(e["alignment"]=="against_phase" and e["stage"]=="confirmed" for e in inside),"transition_episode_count":len(edge)}
        phases.append({**phase,"as_of_date":latest if phase["end"] is None else None,"complete":phase["end"] is not None,"duration_observed_weeks":round((b-a).days/7,2),"first_aligned_candidate":first_c,"first_aligned_confirmed":first_f,"candidate_delay_weeks":first_c["weeks_from_start"] if first_c else None,"confirmed_delay_weeks":first_f["weeks_from_start"] if first_f else None,"opposing_episode_count":len(opposing),"opposing_candidate_count":sum(e["stage"]=="candidate" for e in opposing),"opposing_confirmed_count":sum(e["stage"]=="confirmed" for e in opposing),"aligned_episode_count":len(aligned),"episodes":eps,"transition_window_sensitivity":sensitivity,"recognition_status":"recognized" if aligned else "no_aligned_signal_observed"})
    summary={}
    for kind in ("major_bull","bear_market"):
        group=[x for x in phases if x["type"]==kind]
        summary[kind]={"phase_count":len(group),"completed_phase_count":sum(x["complete"] for x in group),"open_phase_count":sum(not x["complete"] for x in group),"phases_without_aligned_candidate":sum(x["first_aligned_candidate"] is None for x in group),"phases_without_aligned_confirmation":sum(x["first_aligned_confirmed"] is None for x in group),"opposing_candidate_episodes":sum(x["opposing_candidate_count"] for x in group),"opposing_confirmed_episodes":sum(x["opposing_confirmed_count"] for x in group)}
    return {"method":"每周仅使用当周及此前数据重算MA20/40/60和四周斜率；连续达到门槛后才触发，条件失效则撤销。历史标签仅用于归因。","as_of_date":latest,"weekly_state_count":len(states),"consecutive_weeks_required":consecutive_weeks,"transition_windows_weeks_each_side":list(windows),"causal_signal_generation":True,"retrospective_labels_used_for_signal_generation":False,"weekly_states":states,"state_counts":{k:sum(r[k] for r in states) for k in keys},"episode_counts":{k:sum(e["signal"]==k for e in episodes) for k in keys},"revoked_episode_counts":{k:sum(e["signal"]==k and e["status"] in ("revoked","revoked_without_confirmation") for e in episodes) for k in keys},"open_episode_counts":{k:sum(e["signal"]==k and e["status"]=="open_at_as_of" for e in episodes) for k in keys},"state_transition_count":len(transitions),"state_transitions":transitions,"episodes":episodes,"summary":summary,"phases":phases,"limitations":["历史牛熊边界是事后参照，只用于分段验收。","候选/确认episode不是独立样本准确率或概率。","撤销表示信号条件失效，不等于交易失败。","开放熊市没有后续底部，未完成窗口不外推。","8/13/20周仅用于边界敏感性，13周为主口径。"],"research_only":True}




def bear_risk_rule_comparison_audit(weekly, rolling_audit, transition_windows=(8, 13, 20)):
    """比较熊市预警结构组合；逐周因果计算，历史阶段仅用于归因。"""
    windows = tuple(int(x) for x in transition_windows)
    if not windows or any(x < 0 for x in windows) or len(set(windows)) != len(windows):
        raise ValueError("transition_windows must be unique non-negative integers")
    closes = [float(c) for _, c in weekly]
    dates = [d for d, _ in weekly]
    raw = {k: [] for k in ("ma20_bear_candidate", "ma40_below_2w",
                            "prior_13w_low_break", "strict_ma40_bear")}
    states = []
    streak40 = 0
    for i, (d, close) in enumerate(weekly):
        if d < START_DATE:
            continue
        hist = closes[:i+1]
        ma20, ma40, ma60 = sma(hist, 20), sma(hist, 40), sma(hist, 60)
        prev20 = sma(hist[:-4], 20) if len(hist) >= 24 else None
        prev40 = sma(hist[:-4], 40) if len(hist) >= 44 else None
        below40 = ma40 is not None and close < ma40
        streak40 = streak40 + 1 if below40 else 0
        base = bool(ma20 is not None and prev20 is not None and close < ma20 and ma20 < prev20)
        low_break = bool(i >= 13 and close < min(closes[i-13:i]))
        strict = bool(ma20 is not None and ma40 is not None and prev20 is not None
                      and prev40 is not None and close < ma20 < ma40
                      and ma20 < prev20 and ma40 < prev40)
        flags = {
            "ma20_bear_candidate": base and len(raw["ma20_bear_candidate"]) >= 2
                and raw["ma20_bear_candidate"][-1] and raw["ma20_bear_candidate"][-2],
            "ma40_below_2w": streak40 >= 2,
            "prior_13w_low_break": low_break,
            "strict_ma40_bear": strict
        }
        for k, v in (("ma20_bear_candidate", base), ("ma40_below_2w", streak40 >= 2),
                     ("prior_13w_low_break", low_break), ("strict_ma40_bear", strict)):
            raw[k].append(v)
        # Baseline MA20 candidate requires three consecutive weekly closes below MA20 while MA20 slopes down.
        base_run = 0
        for v in reversed(raw["ma20_bear_candidate"]):
            if not v: break
            base_run += 1
        flags["ma20_bear_candidate"] = base_run >= 3
        flags["ma40_below_2w"] = streak40 >= 2
        flags["prior_13w_low_break"] = low_break
        flags["strict_ma40_bear"] = strict
        flags["fast_or"] = flags["ma40_below_2w"] or low_break
        flags["selective_and"] = flags["ma40_below_2w"] and low_break
        flags["base_plus_structure"] = flags["ma20_bear_candidate"] and (flags["ma40_below_2w"] or low_break)
        flags["base_and_low_break"] = flags["ma20_bear_candidate"] and low_break
        flags["base_and_ma40"] = flags["ma20_bear_candidate"] and flags["ma40_below_2w"]
        flags["base_and_both"] = flags["ma20_bear_candidate"] and flags["ma40_below_2w"] and low_break
        flags["low_break_plus_strict"] = low_break and strict
        states.append({"date": d.isoformat(), "close": round(close, 3), **flags})
    rules = ("ma20_bear_candidate", "ma40_below_2w", "prior_13w_low_break",
             "strict_ma40_bear", "fast_or", "selective_and",
             "base_plus_structure", "base_and_low_break", "base_and_ma40",
             "base_and_both", "low_break_plus_strict")
    phases = rolling_audit.get("phases", [])
    phase_results = []
    for phase in phases:
        start = date.fromisoformat(phase["start"])
        end = date.fromisoformat(phase["end"]) if phase.get("end") else date.fromisoformat(rolling_audit["as_of_date"])
        kind = phase["type"]
        per_rule = {}
        for rule in rules:
            active_runs = []
            current = None
            prior_rows = [row for row in states if date.fromisoformat(row["date"]) < start]
            if prior_rows and bool(prior_rows[-1][rule]):
                current = {"start_date": prior_rows[-1]["date"], "end_date": prior_rows[-1]["date"],
                           "weeks": 0, "preexisting_at_phase_start": True}
            for row in states:
                d = date.fromisoformat(row["date"])
                if d < start or d > end:
                    continue
                active = bool(row[rule])
                if active and current is None:
                    current = {"start_date": row["date"], "end_date": row["date"], "weeks": 1,
                               "preexisting_at_phase_start": False}
                elif active and current is not None:
                    current["end_date"] = row["date"]; current["weeks"] += 1
                elif not active and current is not None:
                    if not current.get("preexisting_at_phase_start"):
                        active_runs.append(current)
                    current = None
            if current is not None and not current.get("preexisting_at_phase_start"):
                active_runs.append(current)
            all_first = active_runs[0]["start_date"] if active_runs else None
            by_window = {}
            for w in windows:
                lo, hi = start + timedelta(weeks=w), end - timedelta(weeks=w)
                inside = [e for e in active_runs if lo <= date.fromisoformat(e["start_date"]) <= hi]
                by_window[str(w)] = {
                    "transition_buffer_weeks_each_side": w,
                    "first_interior_trigger_date": inside[0]["start_date"] if inside else None,
                    "interior_trigger_episode_count": len(inside),
                    "interior_trigger_weeks": sum(e["weeks"] for e in inside)
                }
            per_rule[rule] = {
                "first_trigger_date": all_first,
                "delay_weeks_from_phase_start": round((date.fromisoformat(all_first)-start).days/7, 2) if all_first else None,
                "trigger_episode_count": len(active_runs),
                "active_weeks": sum(e["weeks"] for e in active_runs),
                "episodes": active_runs,
                "by_transition_window": by_window
            }
        phase_results.append({"phase_type": kind, "start_date": phase["start"], "end_date": phase.get("end"),
                              "complete": phase["complete"], "rules": per_rule})
    summary = {}
    for rule in rules:
        bulls = [p for p in phase_results if p["phase_type"] == "major_bull"]
        bears = [p for p in phase_results if p["phase_type"] == "bear_market"]
        summary[rule] = {
            "bull_phases_with_any_trigger": sum(p["rules"][rule]["trigger_episode_count"] > 0 for p in bulls),
            "bull_phase_trigger_episodes": sum(p["rules"][rule]["trigger_episode_count"] for p in bulls),
            "bear_phases_with_any_trigger": sum(p["rules"][rule]["trigger_episode_count"] > 0 for p in bears),
            "bear_phase_trigger_episodes": sum(p["rules"][rule]["trigger_episode_count"] for p in bears),
            "completed_bear_phases_detected": sum(p["complete"] and p["rules"][rule]["first_trigger_date"] is not None for p in bears),
            "open_bear_phase_detected": any(not p["complete"] and p["rules"][rule]["first_trigger_date"] is not None for p in bears)
        }
    return {
        "method": "MA20候选、MA40连续两周失守、前13周最低收盘突破、严格MA40熊市结构及其OR/AND组合；所有条件仅用当周及此前周线数据。触发按连续激活episode计数，历史牛熊区间只用于归因。",
        "as_of_date": states[-1]["date"] if states else None,
        "transition_windows_weeks_each_side": list(windows),
        "rule_definitions": {
            "ma20_bear_candidate": "连续3周收盘低于MA20且MA20低于4周前MA20",
            "ma40_below_2w": "连续至少2周收盘低于MA40",
            "prior_13w_low_break": "本周收盘低于此前13周最低收盘",
            "strict_ma40_bear": "收盘低于MA20低于MA40，且MA20/MA40均低于4周前对应均线",
            "fast_or": "MA40连续2周失守 或 前13周低点破坏",
            "selective_and": "MA40连续2周失守 且 前13周低点破坏",
            "base_plus_structure": "MA20熊市候选 且（MA40连续2周失守 或 前13周低点破坏）",
            "base_and_low_break": "MA20熊市候选 且 前13周低点破坏",
            "base_and_ma40": "MA20熊市候选 且 MA40连续2周失守",
            "base_and_both": "MA20熊市候选 且 MA40连续2周失守 且 前13周低点破坏",
            "low_break_plus_strict": "前13周低点破坏 且 严格MA40熊市结构"
        },
        "summary": summary, "phases": phase_results, "weekly_states": states,
        "limitations": ["历史标签为事后分段，只能用于验收归因。","历史周期数量有限，不可称准确率或概率。",
                        "MA40两周失守可能出现在牛市调整中。","开放熊市不计算最终底部识别滞后。",
                        "本研究不修改策略A、正式六阶段或仓位规则。"],
        "research_only": True
    }




def full_cycle_state_machine_audit(weekly, rolling_audit, bear_rule_audit, revoke_grace_weeks=3):
    """研究型状态机：仅使用每周当时可见数据，带候选撤销宽限期。"""
    if revoke_grace_weeks < 1:
        raise ValueError("revoke_grace_weeks must be positive")
    base_by_date = {x["date"]: x for x in rolling_audit.get("weekly_states", [])}
    bear_by_date = {x["date"]: x for x in bear_rule_audit.get("weekly_states", [])}
    closes = [float(c) for _, c in weekly]
    rows = []
    current = "neutral"
    pending = None
    pending_start = None
    inactive_run = 0
    episodes = []
    transitions = []
    active_episode = None
    for i, (d, close) in enumerate(weekly):
        key = d.isoformat()
        base = base_by_date.get(key)
        risk = bear_by_date.get(key)
        if base is None or risk is None:
            continue
        low_break = bool(risk.get("prior_13w_low_break"))
        bear_candidate = bool(base.get("bear_candidate") or low_break)
        bear_confirmed = bool(base.get("bear_confirmed") and low_break)
        bull_candidate = bool(base.get("bull_candidate"))
        bull_confirmed = bool(base.get("bull_confirmed"))
        # 优先级：结构确认 > 反向恢复观察 > 单边候选。
        desired = current
        if bear_confirmed:
            desired = "bear_confirmed"
        elif bull_confirmed:
            desired = "bull_confirmed"
        elif current in ("bear_watch", "bear_confirmed", "recovery_watch"):
            if bull_candidate:
                desired = "recovery_watch"
            elif bear_candidate:
                desired = "bear_watch" if current != "bear_confirmed" else "bear_confirmed"
            else:
                desired = current
        elif current in ("bull_watch", "bull_confirmed"):
            if bear_candidate:
                desired = "bear_watch"
            elif bull_candidate:
                desired = "bull_watch" if current != "bull_confirmed" else "bull_confirmed"
        else:
            if bear_candidate:
                desired = "bear_watch"
            elif bull_candidate:
                desired = "bull_watch"
        # 候选态采用宽限撤销；确认态不因单周候选消失立即撤销。
        candidate_states = ("bear_watch", "bull_watch", "recovery_watch")
        active_condition = {
            "bear_watch": bear_candidate,
            "bull_watch": bull_candidate,
            "recovery_watch": bull_candidate
        }
        if desired in candidate_states and desired == current:
            inactive_run = 0 if active_condition[desired] else inactive_run + 1
            if inactive_run >= revoke_grace_weeks:
                desired = "neutral" if desired != "recovery_watch" else "bear_watch"
                inactive_run = 0
        else:
            inactive_run = 0
        if desired != current:
            if active_episode is not None:
                active_episode["end_date"] = key
                active_episode["end_state"] = desired
                active_episode["status"] = "transitioned"
                episodes.append(active_episode)
                active_episode = None
            transitions.append({"date": key, "from": current, "to": desired,
                                "reason": "bear_confirmation" if desired == "bear_confirmed" else
                                          "bull_confirmation" if desired == "bull_confirmed" else
                                          "bear_candidate_or_low_break" if desired == "bear_watch" else
                                          "bull_candidate_after_bear" if desired == "recovery_watch" else
                                          "bull_candidate" if desired == "bull_watch" else "candidate_revoked"})
            current = desired
            active_episode = {"state": current, "start_date": key, "end_date": key, "duration_weeks": 0}
        elif active_episode is None:
            active_episode = {"state": current, "start_date": key, "end_date": key, "duration_weeks": 0}
        if active_episode is not None:
            active_episode["end_date"] = key
            active_episode["duration_weeks"] += 1
        rows.append({"date": key, "close": round(close, 3), "state": current,
                     "bear_candidate": bear_candidate, "bear_confirmed": bear_confirmed,
                     "bull_candidate": bull_candidate, "bull_confirmed": bull_confirmed,
                     "prior_13w_low_break": low_break})
    if active_episode is not None:
        active_episode["status"] = "open_at_as_of"
        episodes.append(active_episode)
    counts = {}
    for state in ("neutral", "bear_watch", "bear_confirmed", "recovery_watch", "bull_watch", "bull_confirmed"):
        counts[state] = sum(x["state"] == state for x in rows)
    transition_counts = {}
    for x in transitions:
        k = x["from"] + "->" + x["to"]
        transition_counts[k] = transition_counts.get(k, 0) + 1
    phase_attribution = []
    for phase in rolling_audit.get("phases", []):
        start = date.fromisoformat(phase["start"])
        end = date.fromisoformat(phase["end"]) if phase.get("end") else date.fromisoformat(rows[-1]["date"] if rows else rolling_audit["as_of_date"])
        expected = "bull" if phase["type"] == "major_bull" else "bear"
        expected_states = ("bull_watch", "bull_confirmed") if expected == "bull" else ("bear_watch", "bear_confirmed")
        opposing_states = ("bear_watch", "bear_confirmed") if expected == "bull" else ("bull_watch", "bull_confirmed", "recovery_watch")
        within = [x for x in rows if start <= date.fromisoformat(x["date"]) <= end]
        aligned = [x for x in within if x["state"] in expected_states]
        opposing = [x for x in within if x["state"] in opposing_states]
        phase_attribution.append({
            "phase_type": phase["type"], "start_date": phase["start"], "end_date": phase.get("end"),
            "complete": phase.get("end") is not None,
            "expected_direction": expected,
            "first_aligned_state_date": aligned[0]["date"] if aligned else None,
            "aligned_delay_weeks": round((date.fromisoformat(aligned[0]["date"])-start).days/7, 2) if aligned else None,
            "aligned_weeks": len(aligned), "opposing_weeks": len(opposing),
            "neutral_weeks": sum(x["state"] == "neutral" for x in within),
            "observed_weeks": len(within),
            "recognized": bool(aligned)
        })
    return {
        "method": "每周基于因果周线候选/确认信号和前13周低点破坏运行状态机；候选失去触发条件后保留宽限周数，随后撤销。无历史牛熊标签参与信号生成。",
        "as_of_date": rows[-1]["date"] if rows else None,
        "revoke_grace_weeks": revoke_grace_weeks,
        "causal_signal_generation": True,
        "retrospective_labels_used_for_signal_generation": False,
        "state_counts": counts,
        "transition_counts": transition_counts,
        "transition_count": len(transitions),
        "phase_attribution": phase_attribution,
        "transitions": transitions,
        "episodes": episodes,
        "weekly_states": rows,
        "latest_state": rows[-1]["state"] if rows else None,
        "limitations": ["状态机为研究假设，不是正式周期引擎。","熊市确认采用既有周线确认且前13周低点破坏的组合，需更多独立周期验收。",
                        "候选撤销宽限期为实验参数，不代表交易止损。","开放熊市未确认底部，不计算完整周期成功率。",
                        "本模块不修改策略A、正式六阶段、仓位阈值或cron。"],
        "research_only": True
    }





def bull_unlock_forward_path_audit(bull_persistence_sensitivity, weekly, daily_ohlc, horizons=(13, 26)):
    """Compare 1/2/3-week bull unlock entries at common forward endpoints.
    Uses only observed daily OHLC after each causal signal; historical phase labels are not inputs.
    """
    if not daily_ohlc:
        return {"available": False, "reason": "daily OHLC data unavailable",
                "horizons": list(horizons), "events": []}
    daily = {d.isoformat(): (float(close), float(high), float(low))
             for d, close, high, low in daily_ohlc}
    weekly_index = {d.isoformat(): i for i, (d, _) in enumerate(weekly)}
    scenarios = {
        int(x["bull_strict_condition_consecutive_weeks"]): [
            t for t in x.get("transitions", [])
            if t.get("from") == "bear" and t.get("to") == "bull"
        ] for x in bull_persistence_sensitivity
    }
    required = (1, 2, 3)
    event_count = min((len(scenarios.get(n, [])) for n in required), default=0)
    events = []
    for event_i in range(event_count):
        first = scenarios[1][event_i]
        first_date = first["date"]
        first_idx = weekly_index.get(first_date)
        if first_idx is None:
            continue
        for horizon in horizons:
            target_idx = first_idx + int(horizon)
            if target_idx >= len(weekly):
                events.append({
                    "event_index": event_i + 1, "first_signal_date": first_date,
                    "horizon_weeks": int(horizon), "complete": False,
                    "reason": "forward horizon not yet mature", "entries": []
                })
                continue
            target_date, target_close = weekly[target_idx]
            target_close = float(target_close)
            entries = []
            for n in required:
                signal = scenarios[n][event_i]
                entry_date = signal["date"]
                entry = daily.get(entry_date)
                if entry is None or entry_date >= target_date.isoformat():
                    continue
                entry_close = entry[0]
                path = [(d, vals) for d, vals in daily.items()
                        if entry_date < d <= target_date.isoformat()]
                if not path:
                    continue
                max_high = max(vals[1] for _, vals in path)
                min_low = min(vals[2] for _, vals in path)
                entries.append({
                    "bull_condition_consecutive_weeks": n,
                    "signal_date": entry_date,
                    "delay_weeks_from_first_signal": round(
                        (date.fromisoformat(entry_date) - date.fromisoformat(first_date)).days / 7, 2),
                    "entry_close": round(entry_close, 3),
                    "target_date": target_date.isoformat(),
                    "target_close": round(target_close, 3),
                    "return_pct": round((target_close / entry_close - 1) * 100, 2),
                    "mfe_pct": round((max_high / entry_close - 1) * 100, 2),
                    "mae_pct": round((min_low / entry_close - 1) * 100, 2)
                })
            baseline = next((x for x in entries
                             if x["bull_condition_consecutive_weeks"] == 1), None)
            for item in entries:
                item["return_delta_vs_1_week_pp"] = round(
                    item["return_pct"] - baseline["return_pct"], 2) if baseline else None
                item["mae_delta_vs_1_week_pp"] = round(
                    item["mae_pct"] - baseline["mae_pct"], 2) if baseline else None
            events.append({
                "event_index": event_i + 1, "first_signal_date": first_date,
                "horizon_weeks": int(horizon), "target_date": target_date.isoformat(),
                "complete": len(entries) == 3, "entries": entries
            })
    return {
        "available": True,
        "method": "Common endpoint anchored to the one-week signal; each entry is measured from its own causal signal close to the same endpoint. MFE/MAE use daily highs/lows after entry.",
        "sample_event_count": event_count,
        "horizons": list(horizons),
        "events": events,
        "limitations": [
            "Only two historical bear-to-bull unlock episodes are currently mature; results are descriptive, not probabilities.",
            "MFE/MAE are path excursions, not executable trade returns or stop-loss simulations.",
            "No fees, slippage, position sizing, or ETF tracking differences are included."
        ]
    }


def direction_locked_confirmation_ablation_audit(weekly, rolling_audit, bear_rule_audit, baseline_state_machine, daily_ohlc=None):
    """独立对照：牛市沿用既有三周确认，熊市采用前13周低点破坏+严格MA40熊结构，方向确认后锁定。"""
    bull_by_date = {x["date"]: x for x in rolling_audit.get("weekly_states", [])}
    bear_by_date = {x["date"]: x for x in bear_rule_audit.get("weekly_states", [])}
    direction = None
    transitions = []
    conflicts = []
    rows = []
    for d, close in weekly:
        key = d.isoformat()
        bull_row = bull_by_date.get(key)
        bear_row = bear_by_date.get(key)
        if bull_row is None or bear_row is None:
            continue
        bull_signal = bool(bull_row.get("bull_confirmed"))
        bear_signal = bool(bear_row.get("low_break_plus_strict"))
        if bull_signal and bear_signal:
            conflicts.append({"date": key, "close": round(float(close), 3),
                              "signals": ["bull_confirmed", "low_break_plus_strict"],
                              "action": "no_direction_change"})
        elif bull_signal and direction != "bull":
            transitions.append({"date": key, "from": direction, "to": "bull",
                                "signal": "existing_3_week_bull_confirmation",
                                "close": round(float(close), 3)})
            direction = "bull"
        elif bear_signal and direction != "bear":
            transitions.append({"date": key, "from": direction, "to": "bear",
                                "signal": "prior_13w_low_break_plus_strict_MA40_bear",
                                "close": round(float(close), 3)})
            direction = "bear"
        rows.append({"date": key, "close": round(float(close), 3),
                     "bull_confirmation": bull_signal, "bear_confirmation_candidate": bear_signal,
                     "direction": direction})
    phase_attribution = []
    for phase in rolling_audit.get("phases", []):
        start = date.fromisoformat(phase["start"])
        end = date.fromisoformat(phase["end"]) if phase.get("end") else date.fromisoformat(
            rows[-1]["date"] if rows else rolling_audit["as_of_date"])
        expected = "bull" if phase["type"] == "major_bull" else "bear"
        within = [x for x in transitions if start <= date.fromisoformat(x["date"]) <= end]
        aligned = [x for x in within if x["to"] == expected]
        opposing = [x for x in within if x["to"] != expected]
        phase_attribution.append({
            "phase_type": phase["type"], "start_date": phase["start"], "end_date": phase.get("end"),
            "complete": phase.get("end") is not None, "expected_direction": expected,
            "first_aligned_confirmation_date": aligned[0]["date"] if aligned else None,
            "aligned_delay_weeks": round((date.fromisoformat(aligned[0]["date"]) - start).days / 7, 2)
                if aligned else None,
            "aligned_confirmation_count": len(aligned),
            "opposing_direction_changes": len(opposing),
            "transitions": within
        })
    persistence_sensitivity = []
    for required_weeks in (1, 2, 3):
        locked_direction = None
        bear_run = 0
        sensitivity_transitions = []
        for d, close in weekly:
            key = d.isoformat()
            bull_row = bull_by_date.get(key)
            bear_row = bear_by_date.get(key)
            if bull_row is None or bear_row is None:
                continue
            bull_signal = bool(bull_row.get("bull_confirmed"))
            bear_signal = bool(bear_row.get("low_break_plus_strict"))
            bear_run = bear_run + 1 if bear_signal else 0
            if bull_signal and bear_run >= required_weeks:
                continue
            if bear_run >= required_weeks and locked_direction != "bear":
                sensitivity_transitions.append({"date": key, "from": locked_direction, "to": "bear"})
                locked_direction = "bear"
            elif bull_signal and locked_direction != "bull":
                sensitivity_transitions.append({"date": key, "from": locked_direction, "to": "bull"})
                locked_direction = "bull"
        persistence_sensitivity.append({
            "bear_condition_consecutive_weeks": required_weeks,
            "direction_change_count": len(sensitivity_transitions),
            "latest_direction": locked_direction,
            "transitions": sensitivity_transitions
        })
    # Independent sensitivity: keep the selected one-week bear trigger fixed and
    # vary only the consecutive-week requirement for the strict bull structure.
    bull_persistence_sensitivity = []
    for required_weeks in (1, 2, 3):
        locked_direction = None
        sensitivity_transitions = []
        for d, close in weekly:
            key = d.isoformat()
            bull_row = bull_by_date.get(key)
            bear_row = bear_by_date.get(key)
            if bull_row is None or bear_row is None:
                continue
            strict_bull_run = int(bull_row.get(
                "bull_confirmed_run", 1 if bull_row.get("bull_confirmed") else 0))
            bull_signal = strict_bull_run >= required_weeks
            bear_signal = bool(bear_row.get("low_break_plus_strict"))
            if bull_signal and bear_signal:
                continue
            if bear_signal and locked_direction != "bear":
                sensitivity_transitions.append({
                    "date": key, "from": locked_direction, "to": "bear",
                    "close": round(float(close), 3)})
                locked_direction = "bear"
            elif bull_signal and locked_direction != "bull":
                sensitivity_transitions.append({
                    "date": key, "from": locked_direction, "to": "bull",
                    "close": round(float(close), 3)})
                locked_direction = "bull"
        phase_rows = []
        for phase in rolling_audit.get("phases", []):
            start = date.fromisoformat(phase["start"])
            end = date.fromisoformat(phase["end"]) if phase.get("end") else date.fromisoformat(
                weekly[-1][0].isoformat() if weekly else rolling_audit["as_of_date"])
            expected = "bull" if phase["type"] == "major_bull" else "bear"
            within = [x for x in sensitivity_transitions
                      if start <= date.fromisoformat(x["date"]) <= end]
            aligned = [x for x in within if x["to"] == expected]
            opposing = [x for x in within if x["to"] != expected]
            phase_rows.append({
                "phase_type": phase["type"], "start_date": phase["start"],
                "end_date": phase.get("end"),
                "first_aligned_confirmation_date": aligned[0]["date"] if aligned else None,
                "aligned_delay_weeks": round(
                    (date.fromisoformat(aligned[0]["date"]) - start).days / 7, 2)
                    if aligned else None,
                "opposing_direction_changes": len(opposing)
            })
        bull_persistence_sensitivity.append({
            "bull_strict_condition_consecutive_weeks": required_weeks,
            "direction_change_count": len(sensitivity_transitions),
            "latest_direction": locked_direction,
            "transitions": sensitivity_transitions,
            "phase_attribution": phase_rows
        })
    bull_unlock_forward_path = bull_unlock_forward_path_audit(
        bull_persistence_sensitivity, weekly, daily_ohlc or [], horizons=(13, 26))
    baseline = [
        {"date": x["date"], "to": "bull" if x["to"] == "bull_confirmed" else "bear"}
        for x in baseline_state_machine.get("transitions", [])
        if x.get("to") in ("bull_confirmed", "bear_confirmed")
    ]
    baseline_by_direction = {
        side: [x["date"] for x in baseline if x["to"] == side] for side in ("bull", "bear")
    }
    alternative_by_direction = {
        side: [x["date"] for x in transitions if x["to"] == side] for side in ("bull", "bear")
    }
    return {
        "method": ("逐周只使用当周及此前数据。牛市方向沿用既有连续3周严格多头确认；"
                   "熊市方向采用既有前13周低点破坏与严格MA40熊结构的同周交集；"
                   "方向确认后不因候选消失而解除，只有相反方向确认才切换。"),
        "bear_confirmation_definition": "prior_13w_low_break AND strict_ma40_bear；不额外增加连续周数门槛。",
        "bull_confirmation_definition": "rolling_walk_forward_full_cycle_audit中的既有bull_confirmed（连续3周）。",
        "causal_signal_generation": True,
        "retrospective_labels_used_for_signal_generation": False,
        "baseline_confirmation_dates": baseline_by_direction,
        "alternative_confirmation_dates": alternative_by_direction,
        "baseline_direction_confirmation_count": len(baseline),
        "alternative_direction_change_count": len(transitions),
        "transition_count_difference": len(transitions) - len(baseline),
        "conflicting_signal_weeks": conflicts,
        "bear_persistence_sensitivity": persistence_sensitivity,
        "bull_persistence_sensitivity": bull_persistence_sensitivity,
        "bull_unlock_forward_path_audit": bull_unlock_forward_path,
        "transitions": transitions,
        "phase_attribution": phase_attribution,
        "weekly_states": rows,
        "latest_direction": direction,
        "limitations": [
            "该组合在2015-2016熊市中的首次触发仅为单周事件，持续性和实时稳定性仍需审计。",
            "历史牛熊阶段只用于事后归因，不参与逐周信号生成。",
            "完整周期样本数量有限；方向切换次数不等于准确率或成功率。",
            "本实验不替换正式周期引擎，不修改策略A、正式六阶段、仓位阈值或cron。"
        ],
        "research_only": True
    }



def bear_single_week_episode_stability_audit(weekly, bear_rule_audit, phases):
    """核对低点破坏+严格MA40组合的连续触发段；仅作历史归因，不参与信号生成。"""
    signal_by_date = {x["date"]: bool(x.get("low_break_plus_strict"))
                      for x in bear_rule_audit.get("weekly_states", [])}
    closes = [float(c) for _, c in weekly]
    episodes = []
    current = []
    for i, (d, close) in enumerate(weekly):
        key = d.isoformat()
        if key < START_DATE.isoformat():
            continue
        if signal_by_date.get(key, False):
            current.append(i)
        elif current:
            episodes.append(current)
            current = []
    if current:
        episodes.append(current)

    def phase_for(day):
        for phase in phases:
            start = date.fromisoformat(phase["start"])
            end = date.fromisoformat(phase["end"]) if phase.get("end") else weekly[-1][0]
            if start <= day <= end:
                return phase
        return None

    records = []
    for indices in episodes:
        first_i, last_i = indices[0], indices[-1]
        d, close = weekly[first_i]
        hist = closes[:first_i + 1]
        ma20, ma40 = sma(hist, 20), sma(hist, 40)
        prev20 = sma(hist[:-4], 20) if len(hist) >= 24 else None
        prev40 = sma(hist[:-4], 40) if len(hist) >= 44 else None
        prior_low = min(closes[first_i - 13:first_i]) if first_i >= 13 else None
        phase = phase_for(d)
        records.append({
            "start_date": d.isoformat(), "end_date": weekly[last_i][0].isoformat(),
            "duration_weeks": len(indices),
            "phase_type": phase["type"] if phase else "unclassified",
            "phase_start": phase["start"] if phase else None,
            "phase_end": phase.get("end") if phase else None,
            "first_trigger": {
                "close": round(float(close), 3),
                "prior_13w_low": round(prior_low, 3) if prior_low is not None else None,
                "low_break_pct": round((close / prior_low - 1) * 100, 2) if prior_low else None,
                "ma20": round(ma20, 3) if ma20 is not None else None,
                "ma40": round(ma40, 3) if ma40 is not None else None,
                "ma20_4w_change_pct": round((ma20 / prev20 - 1) * 100, 2)
                    if ma20 is not None and prev20 else None,
                "ma40_4w_change_pct": round((ma40 / prev40 - 1) * 100, 2)
                    if ma40 is not None and prev40 else None
            }
        })
    by_phase = {}
    for phase_type in ("major_bull", "bear_market", "unclassified"):
        subset = [x for x in records if x["phase_type"] == phase_type]
        by_phase[phase_type] = {
            "episode_count": len(subset),
            "single_week_episode_count": sum(x["duration_weeks"] == 1 for x in subset),
            "active_week_count": sum(x["duration_weeks"] for x in subset)
        }
    single_week = [x for x in records if x["duration_weeks"] == 1]
    return {
        "method": "按连续周聚合 low_break_plus_strict 触发；触发生成仅使用当周及此前周线。历史阶段仅用于事后归因。",
        "episode_count": len(records),
        "single_week_episode_count": len(single_week),
        "multi_week_episode_count": len(records) - len(single_week),
        "by_historical_phase": by_phase,
        "single_week_episodes": single_week,
        "all_episodes": records,
        "causal_signal_generation": True,
        "retrospective_labels_used_for_signal_generation": False,
        "limitations": [
            "单周episode表示条件组合仅在该周同时成立，不等于信号反转或市场进入牛市。",
            "滚动13周低点会随时间更新；原低点进入窗口后，突破条件可自然消失，即使均线结构仍偏空。",
            "历史阶段归因不能证明未来不会在牛市内部触发；完整独立周期样本有限。",
            "该审计不增加阈值，不改变策略A、正式六阶段、仓位阈值或cron。"
        ],
        "research_only": True
    }



def bear_trigger_forward_performance_audit(weekly, daily_ohlc, episode_audit, horizons=(4, 13, 26)):
    """测量熊市候选触发后固定周数收益及日线高低点路径；仅作事件研究。"""
    weekly_index = {d.isoformat(): i for i, (d, _) in enumerate(weekly)}
    daily = sorted(daily_ohlc or [], key=lambda x: x[0])
    episodes = episode_audit.get("all_episodes", [])

    def summarize(items):
        if not items:
            return {"sample_count": 0, "mean_return_pct": None, "median_return_pct": None,
                    "positive_return_pct": None, "median_mfe_pct": None, "median_mae_pct": None}
        returns = sorted(x["forward_return_pct"] for x in items)
        mfes = sorted(x["max_favorable_excursion_pct"] for x in items)
        maes = sorted(x["max_adverse_excursion_pct"] for x in items)

        def median(values):
            n = len(values)
            return values[n // 2] if n % 2 else (values[n // 2 - 1] + values[n // 2]) / 2

        return {
            "sample_count": len(items),
            "mean_return_pct": round(sum(returns) / len(returns), 2),
            "median_return_pct": round(median(returns), 2),
            "positive_return_pct": round(sum(x > 0 for x in returns) / len(returns) * 100, 1),
            "median_mfe_pct": round(median(mfes), 2),
            "median_mae_pct": round(median(maes), 2)
        }

    event_rows = []
    by_horizon = []
    for horizon in horizons:
        cohort = []
        incomplete = 0
        for episode in episodes:
            trigger_date = episode["start_date"]
            trigger_day = date.fromisoformat(trigger_date)
            i = weekly_index.get(trigger_date)
            if i is None or i + horizon >= len(weekly):
                incomplete += 1
                continue
            base_close = float(weekly[i][1])
            end_date, end_close = weekly[i + horizon]
            path = [x for x in daily if trigger_day < x[0] <= end_date]
            if path:
                highs = [float(x[2]) for x in path]
                lows = [float(x[3]) for x in path]
            else:
                fallback = [(d, c, c, c) for d, c in weekly[i + 1:i + horizon + 1]]
                highs = [x[2] for x in fallback]
                lows = [x[3] for x in fallback]
            item = {
                "trigger_date": trigger_date,
                "episode_duration_weeks": int(episode["duration_weeks"]),
                "horizon_weeks": int(horizon),
                "end_date": end_date.isoformat(),
                "forward_return_pct": round((float(end_close) / base_close - 1) * 100, 2),
                "max_favorable_excursion_pct": round((max(highs) / base_close - 1) * 100, 2),
                "max_adverse_excursion_pct": round((min(lows) / base_close - 1) * 100, 2)
            }
            cohort.append(item)
            event_rows.append(item)
        single = [x for x in cohort if x["episode_duration_weeks"] == 1]
        multi = [x for x in cohort if x["episode_duration_weeks"] > 1]
        by_horizon.append({
            "horizon_weeks": int(horizon),
            "mature_sample_count": len(cohort),
            "incomplete_sample_count": incomplete,
            "all": summarize(cohort),
            "single_week_episode": summarize(single),
            "multi_week_episode": summarize(multi)
        })
    return {
        "method": "触发周收盘价为基准；未来4/13/26个完整周的周收盘收益；MFE/MAE使用触发后至目标周的日线最高/最低价。",
        "horizons": by_horizon,
        "event_rows": event_rows,
        "episodes_are_not_independent": True,
        "overlapping_windows_possible": True,
        "causal_trigger_dates": True,
        "retrospective_labels_used_for_signal_generation": False,
        "research_only": True,
        "limitations": [
            "这是触发事件后的条件路径统计，不是交易策略回测；未计入交易成本、滑点或仓位。",
            "同一熊市阶段可能出现多个触发段，事件样本并非独立，不能将正收益比例解释为概率。",
            "MFE/MAE是触发后窗口内极值，不代表实际可成交收益或止损结果。",
            "末端事件尚未走完目标窗口时列为未成熟样本，不纳入对应统计。",
            "历史阶段标签不参与触发日期生成；不改变策略A、正式六阶段、仓位阈值或cron。"
        ]
    }



def bear_trigger_feature_association_audit(episode_audit, forward_audit, horizons=(13, 26)):
    """描述触发周既有特征与未来收益的秩相关；不拟合阈值或生成信号。"""
    episodes = {x["start_date"]: x for x in episode_audit.get("all_episodes", [])}
    event_rows = forward_audit.get("event_rows", [])

    def rank(values):
        order = sorted(range(len(values)), key=lambda i: values[i])
        ranks = [0.0] * len(values)
        pos = 0
        while pos < len(order):
            end = pos + 1
            while end < len(order) and values[order[end]] == values[order[pos]]:
                end += 1
            avg = (pos + 1 + end) / 2
            for k in range(pos, end):
                ranks[order[k]] = avg
            pos = end
        return ranks

    def spearman(xs, ys):
        if len(xs) < 3:
            return None
        rx, ry = rank(xs), rank(ys)
        mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
        cov = sum((x - mx) * (y - my) for x, y in zip(rx, ry))
        vx = sum((x - mx) ** 2 for x in rx)
        vy = sum((y - my) ** 2 for y in ry)
        if not vx or not vy:
            return None
        return round(cov / (vx * vy) ** 0.5, 3)

    feature_fields = {
        "low_break_pct": "13周低点跌破幅度",
        "ma20_4w_change_pct": "MA20四周斜率",
        "ma40_4w_change_pct": "MA40四周斜率"
    }
    correlations = []
    detailed_rows = []
    for horizon in horizons:
        joined = []
        for event in event_rows:
            if event["horizon_weeks"] != horizon:
                continue
            episode = episodes.get(event["trigger_date"])
            if not episode:
                continue
            trigger = episode.get("first_trigger", {})
            row = {
                "trigger_date": event["trigger_date"],
                "episode_duration_weeks": event["episode_duration_weeks"],
                "horizon_weeks": horizon,
                "forward_return_pct": event["forward_return_pct"],
                **{key: trigger.get(key) for key in feature_fields}
            }
            if all(row.get(k) is not None for k in feature_fields):
                joined.append(row)
        for key, label in feature_fields.items():
            usable = [x for x in joined if x.get(key) is not None]
            correlations.append({
                "horizon_weeks": horizon,
                "feature": key,
                "feature_label": label,
                "sample_count": len(usable),
                "spearman_rho": spearman(
                    [float(x[key]) for x in usable],
                    [float(x["forward_return_pct"]) for x in usable])
            })
        detailed_rows.extend(joined)
    return {
        "method": "只使用触发周已知的13周低点跌破幅度、MA20/MA40四周斜率；与未来13/26周收益计算Spearman秩相关。不划分最优区间、不搜索阈值。",
        "correlations": correlations,
        "event_rows": detailed_rows,
        "sample_is_small_and_dependent": True,
        "no_threshold_optimization": True,
        "causal_features_only": True,
        "research_only": True,
        "limitations": [
            "相关性不代表因果关系；样本来自少数大周期，事件间可能重叠且不独立。",
            "所有触发本身已要求MA20、MA40斜率为负，斜率范围受条件筛选限制，相关性可能被压缩。",
            "样本量不足以据此制定分档阈值、概率或正式过滤条件。",
            "仅用于判断已有变量是否值得继续观察，不改变策略A、正式六阶段、仓位阈值或cron。"
        ]
    }




def bear_trigger_cross_cycle_validation_audit(episode_audit, forward_audit, horizons=(13, 26)):
    """按历史熊市周期分组并留一周期检验MA40斜率关联；不训练阈值。"""
    episodes = {x["start_date"]: x for x in episode_audit.get("all_episodes", [])}
    cycle_meta = {}
    for episode in episode_audit.get("all_episodes", []):
        cycle_id = episode.get("phase_start") or "unclassified"
        cycle_meta[cycle_id] = {
            "cycle_start": cycle_id,
            "cycle_end": episode.get("phase_end"),
            "is_current_or_unfinished": episode.get("phase_end") is None
        }

    def rank(values):
        order = sorted(range(len(values)), key=lambda i: values[i])
        ranks = [0.0] * len(values)
        pos = 0
        while pos < len(order):
            end = pos + 1
            while end < len(order) and values[order[end]] == values[order[pos]]:
                end += 1
            avg = (pos + 1 + end) / 2
            for k in range(pos, end):
                ranks[order[k]] = avg
            pos = end
        return ranks

    def rho(xs, ys):
        if len(xs) < 3:
            return None
        rx, ry = rank(xs), rank(ys)
        mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
        cov = sum((x - mx) * (y - my) for x, y in zip(rx, ry))
        vx = sum((x - mx) ** 2 for x in rx)
        vy = sum((y - my) ** 2 for y in ry)
        return round(cov / (vx * vy) ** 0.5, 3) if vx and vy else None

    feature_fields = {
        "ma40_4w_change_pct": "MA40四周斜率",
        "ma20_4w_change_pct": "MA20四周斜率",
        "low_break_pct": "13周低点跌破幅度"
    }
    joined = []
    for event in forward_audit.get("event_rows", []):
        episode = episodes.get(event.get("trigger_date"))
        if not episode:
            continue
        trigger = episode.get("first_trigger", {})
        cycle_id = episode.get("phase_start") or "unclassified"
        row = {
            "trigger_date": event["trigger_date"],
            "cycle_start": cycle_id,
            "cycle_end": episode.get("phase_end"),
            "episode_duration_weeks": event.get("episode_duration_weeks"),
            "horizon_weeks": event.get("horizon_weeks"),
            "forward_return_pct": event.get("forward_return_pct")
        }
        row.update({key: trigger.get(key) for key in feature_fields})
        joined.append(row)

    horizon_results = []
    for horizon in horizons:
        rows = [x for x in joined if x["horizon_weeks"] == horizon]
        cycle_ids = sorted(set(cycle_meta) | {x["cycle_start"] for x in rows})
        cycle_summaries = []
        for cycle_id in cycle_ids:
            subset = [x for x in rows if x["cycle_start"] == cycle_id]
            meta = cycle_meta.get(cycle_id, {"cycle_start": cycle_id, "cycle_end": None,
                                             "is_current_or_unfinished": True})
            feature_corr = {}
            for key, label in feature_fields.items():
                usable = [x for x in subset if x.get(key) is not None and x.get("forward_return_pct") is not None]
                feature_corr[key] = {
                    "label": label,
                    "sample_count": len(usable),
                    "spearman_rho": rho([float(x[key]) for x in usable],
                                        [float(x["forward_return_pct"]) for x in usable])
                }
            cycle_summaries.append({
                **meta,
                "mature_event_count": len(subset),
                "feature_correlations": feature_corr
            })

        folds = []
        eligible = [x for x in cycle_summaries if x["mature_event_count"] >= 3]
        for held_out in eligible:
            train = [x for x in rows if x["cycle_start"] != held_out["cycle_start"]]
            test = [x for x in rows if x["cycle_start"] == held_out["cycle_start"]]
            train_usable = [x for x in train if x.get("ma40_4w_change_pct") is not None]
            test_usable = [x for x in test if x.get("ma40_4w_change_pct") is not None]
            train_rho = rho([float(x["ma40_4w_change_pct"]) for x in train_usable],
                            [float(x["forward_return_pct"]) for x in train_usable])
            test_rho = rho([float(x["ma40_4w_change_pct"]) for x in test_usable],
                           [float(x["forward_return_pct"]) for x in test_usable])
            folds.append({
                "held_out_cycle_start": held_out["cycle_start"],
                "training_cycle_count": len(set(x["cycle_start"] for x in train_usable)),
                "training_sample_count": len(train_usable),
                "training_ma40_spearman_rho": train_rho,
                "held_out_sample_count": len(test_usable),
                "held_out_ma40_spearman_rho": test_rho,
                "negative_direction_reproduced": train_rho is not None and test_rho is not None
                    and train_rho < 0 and test_rho < 0
            })
        horizon_results.append({
            "horizon_weeks": int(horizon),
            "cycle_summaries": cycle_summaries,
            "leave_one_cycle_out_folds": folds,
            "eligible_completed_cycles": len(eligible),
            "negative_direction_reproduced_folds": sum(x["negative_direction_reproduced"] for x in folds)
        })

    return {
        "method": "按历史熊市周期起点分组；每轮留出一个完整周期，仅在其余周期估计MA40斜率与未来收益的Spearman方向，再检查留出周期方向。无模型拟合、无阈值搜索。",
        "horizons": horizon_results,
        "completed_cycle_count_with_mature_samples": max(
            (x["eligible_completed_cycles"] for x in horizon_results), default=0),
        "unfinished_cycles_excluded_from_validation": True,
        "no_threshold_optimization": True,
        "research_only": True,
        "limitations": [
            "目前只有两个完整熊市周期具备13/26周成熟事件，留一周期时训练集实际上只剩另一个周期，不能视为充分的样本外验证。",
            "2026周期尚未形成13/26周成熟结果，只列为未成熟观察，不参与相关性或验证。",
            "同一周期内多个触发事件可能重叠且不独立；秩相关仅描述排序关系，不是因果关系、胜率或预测概率。",
            "触发条件已要求MA20与MA40向下，斜率取值受到筛选；不据此设定阈值或修改策略A、正式六阶段、仓位阈值及cron。"
        ]
    }



def build_report(rows, thresholds=(0.20, 0.30, 0.35, 0.40, 0.45), daily_ohlc=None, daily_ohlcv=None):
    weekly = weekly_bars(rows)
    research = {}
    for threshold in thresholds:
        pivots = retrospective_pivots(weekly, threshold)
        research[f"{int(threshold*100)}pct"] = {
            "confirmed_pivots": pivots,
            "cycles": pair_cycles(pivots),
            "duration_diagnostics": cycle_duration_diagnostics(pair_cycles(pivots)),
            "peak_regime_diagnostics": peak_regime_diagnostics(weekly, pivots)
        }
    label_audit = historical_cycle_label_audit(research)
    bear_audit = bear_phase_audit(weekly, research, label_audit)
    wf = walk_forward(weekly)
    realtime = realtime_cycle_experiment(weekly, label_audit)
    transition_audit = cycle_transition_quality_audit(label_audit, realtime, rows[-1][0].isoformat())
    forward_event_study = bull_signal_forward_event_study(daily_ohlc if daily_ohlc is not None else [(d, close, close, close) for d, close in rows], transition_audit)
    trough_proximity_audit = bear_bull_signal_trough_proximity_audit(
        daily_ohlc if daily_ohlc is not None else [(d, close, close, close) for d, close in rows],
        bear_audit, forward_event_study)
    bottom_formation = bottom_formation_experiment(weekly, START_DATE)
    second_retest = second_retest_structure_audit(bottom_formation["weekly_states"])
    regime_context = regime_context_audit(bottom_formation["weekly_states"])
    stage_transitions = stage_transition_sequence_audit(bottom_formation["weekly_states"], regime_context["weekly_regime_states"])
    stage_robustness = stage_transition_robustness_audit(bottom_formation["weekly_states"], regime_context["weekly_regime_states"])
    major_bull_sequence = major_bull_confirmation_sequence_audit(bottom_formation["weekly_states"], regime_context["weekly_regime_states"])
    major_bull_persistence = major_bull_persistence_ablation(bottom_formation["weekly_states"], major_bull_sequence)
    major_bull_post_confirmation = major_bull_post_confirmation_structure_audit(bottom_formation["weekly_states"], major_bull_sequence)
    major_bull_breakdown_sensitivity = major_bull_breakdown_sensitivity_audit(bottom_formation["weekly_states"], major_bull_sequence)
    trend_reversal_risk_cohort = trend_reversal_episode_risk_cohort_audit(
        bottom_formation["weekly_states"], regime_context["weekly_regime_states"])
    trend_reversal_dedup = trend_reversal_dedup_sensitivity_audit(trend_reversal_risk_cohort)
    full_cycle_phase_signals = full_cycle_phase_signal_audit(
        label_audit, bear_audit, realtime, weekly_states=bottom_formation["weekly_states"],
        transition_weeks=13, as_of_date=rows[-1][0].isoformat())
    rolling_full_cycle = rolling_walk_forward_full_cycle_audit(
        weekly, label_audit, bear_audit, transition_windows=(8, 13, 20),
        consecutive_weeks=3, start_date=START_DATE)
    bear_risk_rule_comparison = bear_risk_rule_comparison_audit(
        weekly, rolling_full_cycle, transition_windows=(8, 13, 20))
    full_cycle_state_machine = full_cycle_state_machine_audit(
        weekly, rolling_full_cycle, bear_risk_rule_comparison, revoke_grace_weeks=3)
    direction_locked_confirmation_ablation = direction_locked_confirmation_ablation_audit(
        weekly, rolling_full_cycle, bear_risk_rule_comparison, full_cycle_state_machine,
        daily_ohlc=daily_ohlc)
    bear_single_week_episode_stability = bear_single_week_episode_stability_audit(
        weekly, bear_risk_rule_comparison, rolling_full_cycle.get("phases", []))
    bear_trigger_forward_performance = bear_trigger_forward_performance_audit(
        weekly, daily_ohlc or [], bear_single_week_episode_stability)
    bear_trigger_feature_association = bear_trigger_feature_association_audit(
        bear_single_week_episode_stability, bear_trigger_forward_performance)
    bear_trigger_cross_cycle_validation = bear_trigger_cross_cycle_validation_audit(
        bear_single_week_episode_stability, bear_trigger_forward_performance)
    lifecycle_audit = full_cycle_lifecycle_audit(
        full_cycle_state_machine, full_cycle_phase_signals, label_audit,
        bear_audit, as_of_date=rows[-1][0].isoformat(), daily_ohlc=daily_ohlc)
    monthly_ema_fan = monthly_ema_fan_audit(
        rows, label_audit, as_of_date=rows[-1][0].isoformat())
    monthly_fan_gate = monthly_fan_weekly_gate_audit(
        rows, lifecycle_audit, label_audit)
    monthly_fan_walk_forward = monthly_fan_walk_forward_audit(
        monthly_fan_gate.get("signal_records", []), monthly_ema_fan.get("monthly_states", []))
    monthly_fan_three_path = monthly_fan_three_path_audit(
        rows, lifecycle_audit, label_audit)
    event_level_recovery = event_level_recovery_audit(
        weekly, monthly_fan_three_path.get("weekly_signal_path_audit", []),
        monthly_fan_three_path.get("strict_weekly_confirmation_path_audit", []))
    bottom_candidate_precondition = bottom_candidate_precondition_audit(
        weekly, monthly_fan_three_path.get("monthly_path_states", []),
        monthly_fan_three_path.get("weekly_signal_path_audit", []),
        monthly_fan_three_path.get("strict_weekly_confirmation_path_audit", []),
        label_audit, lookback_months=(6, 12, 18), dedup_days=91, horizons=(13, 26, 52))
    bottom_candidate_lifecycle = bottom_candidate_lifecycle_audit(
        monthly_fan_three_path.get("monthly_path_states", []),
        monthly_fan_three_path.get("weekly_signal_path_audit", []),
        dedup_days=91, expiry_months=(3, 6, 9, 12, 18),
        as_of_date=rows[-1][0].isoformat())
    bottom_candidate_exit_classification = bottom_candidate_exit_classification_audit(
        monthly_fan_three_path.get("monthly_path_states", []), horizons=(3, 6, 12))
    bottom_candidate_exit_robustness = bottom_candidate_exit_robustness_audit(
        monthly_fan_three_path.get("monthly_path_states", []), analysis_start=START_DATE.isoformat())
    bottom_reversal_state_machine = bottom_reversal_state_machine_audit(
        bottom_formation["weekly_states"], regime_context["weekly_regime_states"],
        rebound_pct=0.08, pullback_pct=0.05, anchor_tolerance_pct=0.02,
        min_rebound_weeks=3, max_retest_weeks=26, candidate_grace_weeks=3)
    causal_dual_path = causal_dual_path_replay(
        bottom_formation["weekly_states"], bottom_reversal_state_machine)
    confirmation_quality = confirmation_quality_audit(
        bottom_formation["weekly_states"], horizons=(13, 26, 52), dedup_windows=(13, 26, 39))
    dual_path_cycle = dual_path_cycle_audit(
        bottom_formation["weekly_states"], bottom_reversal_state_machine,
        regime_context["weekly_regime_states"], merge_windows=(13, 26, 39), horizons=(13, 26, 52))
    weekly_monthly_cross_layer = weekly_monthly_cross_layer_audit(
        bottom_formation["weekly_states"], monthly_fan_three_path.get("monthly_path_states", []),
        monthly_fan_three_path.get("strict_weekly_confirmation_path_audit", []),
        confirmation_quality, horizons=(13, 26, 52), dedup_windows=(13, 26, 39),
        analysis_start=START_DATE.isoformat())
    monthly_candidate_direction_lock = monthly_candidate_direction_lock_replay(
        weekly, rolling_full_cycle, bear_risk_rule_comparison,
        monthly_fan_three_path.get("monthly_path_states", []),
        direction_locked_confirmation_ablation)
    four_scheme_ablation = four_scheme_incremental_ablation(
        weekly, rolling_full_cycle, bear_risk_rule_comparison,
        monthly_fan_three_path.get("monthly_path_states", []),
        direction_locked_confirmation_ablation, monthly_candidate_direction_lock)
    direction_lock_start_sensitivity_audit = direction_lock_start_date_sensitivity(
        weekly, rolling_full_cycle, bear_risk_rule_comparison,
        warmup_windows=tuple(range(13, 41)) + (52, 78, 104))
    direction_lock_persistence_audit = historical_checkpoint_audit(
        weekly, rolling_full_cycle, bear_risk_rule_comparison)
    cross_layer_oos = chronological_cross_layer_validation(weekly_monthly_cross_layer, confirmation_quality)
    leave_one_cycle_out = leave_one_cycle_out_validation(cross_layer_oos, label_audit)
    targeted_confirmation_contrast_audit = targeted_confirmation_contrast(confirmation_quality, weekly_monthly_cross_layer)
    trend_momentum_maturity_audit_result = trend_momentum_maturity_audit(confirmation_quality, weekly_monthly_cross_layer, label_audit)
    trend_momentum_divergence_audit_result = trend_momentum_divergence_audit(trend_momentum_maturity_audit_result)
    dual_recovery_path_audit_result = dual_recovery_path_audit(trend_momentum_maturity_audit_result, weekly_monthly_cross_layer)
    midcycle_reacceleration_audit_result = midcycle_reacceleration_audit(monthly_ema_fan.get("monthly_states", []), monthly_fan_three_path.get("monthly_path_states", []), label_audit, analysis_start=START_DATE.isoformat())
    top_bear_transition_audit_result = top_bear_transition_audit(monthly_ema_fan.get("monthly_states", []), label_audit)
    top_risk_causal_replay_result = causal_top_risk_replay(monthly_ema_fan.get("monthly_states", []), label_audit)
    top_auxiliary_factors_result = causal_auxiliary_top_risk_audit(daily_ohlcv or [], label_audit)
    top_data_quality_audit_result = volume_data_audit(daily_ohlcv or [])
    trough_coverage = historical_trough_coverage_audit(bottom_formation["weekly_states"], daily_ohlc if daily_ohlc is not None else [(d, close, close, close) for d, close in rows], bear_audit)
    return {
        "model": "创业板完整大周期研究版",
        "version": "1.7.0",
        "data_start": rows[0][0].isoformat(),
        "analysis_start": START_DATE.isoformat(),
        "data_end": rows[-1][0].isoformat(),
        "daily_observations": len(rows), "weekly_observations": len(weekly),
        "weekly_method": "ISO周内最后一个实际交易日收盘价",
        "retrospective_threshold_sensitivity": research,
        "historical_cycle_label_audit": label_audit,
        "bear_phase_audit": bear_audit,
        "pivot_confirmation_delay_audit": pivot_confirmation_delay_audit(research),
        "pivot_forward_structure_diagnostics": pivot_forward_structure_diagnostics(weekly, research),
        "realtime_cycle_experiment": realtime,
        "cycle_transition_quality_audit": transition_audit,
        "bull_signal_forward_event_study": forward_event_study,
        "bear_bull_signal_trough_proximity_audit": trough_proximity_audit,
        "bottom_formation_experiment": bottom_formation,
        "second_retest_structure_audit": second_retest,
        "regime_context_audit": regime_context,
        "stage_transition_sequence_audit": stage_transitions,
        "stage_transition_robustness_audit": stage_robustness,
        "major_bull_sequence_audit": major_bull_sequence,
        "major_bull_persistence_ablation": major_bull_persistence,
        "major_bull_post_confirmation_structure_audit": major_bull_post_confirmation,
        "major_bull_breakdown_sensitivity_audit": major_bull_breakdown_sensitivity,
        "trend_reversal_episode_risk_cohort_audit": trend_reversal_risk_cohort,
        "trend_reversal_dedup_sensitivity_audit": trend_reversal_dedup,
        "full_cycle_phase_signal_audit": full_cycle_phase_signals,
        "rolling_walk_forward_full_cycle_audit": rolling_full_cycle,
        "bear_risk_rule_comparison_audit": bear_risk_rule_comparison,
        "full_cycle_state_machine_audit": full_cycle_state_machine,
        "direction_locked_confirmation_ablation_audit": direction_locked_confirmation_ablation,
        "monthly_candidate_direction_lock_replay": monthly_candidate_direction_lock,
        "four_scheme_incremental_ablation": four_scheme_ablation,
        "direction_lock_start_date_sensitivity": direction_lock_start_sensitivity_audit,
        "direction_lock_persistence_audit": direction_lock_persistence_audit,
        "bear_single_week_episode_stability_audit": bear_single_week_episode_stability,
        "bear_trigger_forward_performance_audit": bear_trigger_forward_performance,
        "bear_trigger_feature_association_audit": bear_trigger_feature_association,
        "bear_trigger_cross_cycle_validation_audit": bear_trigger_cross_cycle_validation,
        "full_cycle_lifecycle_audit": lifecycle_audit,
        "monthly_ema_fan_audit": monthly_ema_fan,
        "monthly_fan_weekly_gate_audit": monthly_fan_gate,
        "monthly_fan_walk_forward_audit": monthly_fan_walk_forward,
        "monthly_fan_three_path_audit": monthly_fan_three_path,
        "event_level_recovery_audit": event_level_recovery,
        "bottom_candidate_precondition_audit": bottom_candidate_precondition,
        "bottom_candidate_lifecycle_audit": bottom_candidate_lifecycle,
        "bottom_candidate_exit_classification_audit": bottom_candidate_exit_classification,
        "bottom_candidate_exit_robustness_audit": bottom_candidate_exit_robustness,
        "bottom_reversal_state_machine_audit": bottom_reversal_state_machine,
        "dual_path_cycle_audit": dual_path_cycle,
        "causal_dual_path_replay": causal_dual_path,
        "confirmation_quality_audit": confirmation_quality,
        "weekly_monthly_cross_layer_audit": weekly_monthly_cross_layer,
        "cross_layer_chronological_oos_audit": cross_layer_oos,
        "cross_layer_leave_one_cycle_out_audit": leave_one_cycle_out,
        "targeted_confirmation_contrast_audit": targeted_confirmation_contrast_audit,
        "trend_momentum_maturity_audit": trend_momentum_maturity_audit_result,
        "trend_momentum_divergence_audit": trend_momentum_divergence_audit_result,
        "dual_recovery_path_audit": dual_recovery_path_audit_result,
        "midcycle_reacceleration_audit": midcycle_reacceleration_audit_result,
        "top_bear_transition_audit": top_bear_transition_audit_result,
        "top_risk_causal_replay": top_risk_causal_replay_result,
        "top_auxiliary_factors": top_auxiliary_factors_result,
        "top_data_quality_audit": top_data_quality_audit_result,
        "historical_trough_coverage_audit": trough_coverage,
        "walk_forward": {
            "method": "周MA20/40/60结构、MA20/40四周斜率；熊市预警需连续3周收盘低于MA20且MA20下行；牛市确认需连续3周收盘>MA20>MA40>MA60且MA20/40均上行。",
            "first_bear_warning_date": wf["first_bear_warning_date"],
            "first_bull_confirmation_date": wf["first_bull_confirmation_date"],
            "weekly_states": wf["weekly_states"]
        },
        "limitations": [
            "ZigZag阈值只用于事后拐点敏感性分析，不能作为实时信号。",
            "峰值长期均线结构诊断仅用于候选峰值事后筛查，不修改ZigZag拐点，也不是实时确认规则。",
            "谷底至顶部持续时间诊断仅用于事后比较26/39/52周敏感性；不能直接作为实时牛市确认条件。",
            "跨阈值历史周期标签审计仅为候选分类，不是实时信号，不接入正式策略或仪表盘。",
            "周线均线规则为研究假设，尚未冻结、尚未完成误判/延迟验收。",
            "历史起点为2013-01-01，计算均线时允许使用2013年前前置行情。",
            "本研究脚本不导入、不修改策略A、正式周期引擎、六阶段或定时任务。",
            "方向锁定状态机预热窗口长度敏感性测试仅比较13/26/40/52/78/104周在16个历史起点上的状态恢复，不构成正式预热标准；正式运行应优先持久化状态。",
            "V1.4.6周线×月线跨层审计为研究对照，不改变任何正式状态、仓位或定时规则。",
            "月线候选生命周期×周线方向锁定联合回放仅在熊转牛新周期解锁时要求有效月线候选；既有牛市延续与熊市确认保持原样，仅为研究对照。",
            "V1.4.7时间顺序样本外审计只使用确认日前已成熟的历史52周结果形成比较线；过度延伸阈值仅为研究探针。",
            "V1.4.8留一周期验证按事后大周期锚点整组留出；周期标签仅用于分组，不作为实时特征或正式规则。",
            "V1.4.9针对2020-11与2021-05周线确认事件作同周期特征对照；只读取确认日及此前特征，不拟合阈值或分类器。",
            "V1.5.0中期趋势成熟度与短期动量研究只读取确认时周线特征；全样本秩相关仅作描述，时间顺序比较只使用已成熟历史结果，不形成实时规则。",
            "V1.5.1中期MA40斜率改善与短期动量降温仅作预先定义的研究假设；按13/26/39周去重并进行严格时间顺序整周期留出，不接入正式规则。"
        ]
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    rows = load_daily(args.csv)
    report = build_report(rows, daily_ohlc=load_daily_ohlc(args.csv), daily_ohlcv=load_daily_ohlcv(args.csv))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "data_start": report["data_start"], "data_end": report["data_end"],
        "daily_observations": report["daily_observations"],
        "weekly_observations": report["weekly_observations"],
        "threshold_cycle_counts": {k: len(v["cycles"]) for k,v in report["retrospective_threshold_sensitivity"].items()},
        "first_bear_warning_date": report["walk_forward"]["first_bear_warning_date"],
        "first_bull_confirmation_date": report["walk_forward"]["first_bull_confirmation_date"],
        "bottom_formation_latest_stage": (report["bottom_formation_experiment"]["latest_state"] or {}).get("research_stage"),
        "bottom_formation_stage_counts": report["bottom_formation_experiment"]["stage_week_counts"],
        "output": str(args.output),
        "trough_coverage_count": report["historical_trough_coverage_audit"]["bear_trough_count"]
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
