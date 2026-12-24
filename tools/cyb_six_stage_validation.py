#!/usr/bin/env python3
"""创业板六阶段严格逐日历史验证；每个截面仅使用当日及以前数据。"""
from __future__ import annotations
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from cyb_cycle_monitor import load_rows, run
from cyb_six_stage import identify_six_stage, _sma, _weekly_closes


def _stage_entries(observations, stage_no):
    return [i for i, x in enumerate(observations)
            if x["stage"] == stage_no and (i == 0 or observations[i-1]["stage"] != stage_no)]


def _forward_stage3(rows, observations, indices):
    records = []
    for i in indices:
        row = observations[i]
        if row["trough_close"] is None or not row["trough_date"]:
            continue
        future = rows[252+i:]
        rec = {"signal_date": row["date"], "trough_date": row["trough_date"],
               "trough_close": row["trough_close"]}
        for h in (20, 40, 60):
            window = future[:h]
            rec[f"new_low_within_{h}d"] = (
                any(float(c) < float(row["trough_close"]) for _, c in window)
                if len(window) == h else None)
        records.append(rec)
    return records


def _forward_stage6(rows, observations, indices):
    records = []
    for i in indices:
        row = observations[i]
        future = rows[252+i:]
        rec = {"signal_date": row["date"], "signal_close": row["close"]}
        for h in (20, 40, 60):
            window = future[:h]
            if len(window) == h:
                changes = [(float(c) / row["close"] - 1) * 100 for _, c in window]
                rec[f"return_{h}d_pct"] = round(changes[-1], 2)
                rec[f"max_adverse_excursion_{h}d_pct"] = round(min(changes), 2)
            else:
                rec[f"return_{h}d_pct"] = None
                rec[f"max_adverse_excursion_{h}d_pct"] = None
        records.append(rec)
    return records


def _summarize(records, fields):
    out = {}
    for field in fields:
        vals = [r[field] for r in records if r.get(field) is not None]
        out[field] = {
            "n": len(vals),
            "positive_or_true": sum(bool(v) for v in vals) if field.startswith("new_low") else None,
            "rate_pct": round(sum(bool(v) for v in vals) / len(vals) * 100, 2)
                        if vals and field.startswith("new_low") else None,
            "mean": round(statistics.mean(vals), 2) if vals and not field.startswith("new_low") else None,
            "median": round(statistics.median(vals), 2) if vals and not field.startswith("new_low") else None,
        }
    return out



def _matched_control_audit(rows, observations, events, all_event_indices, controls_per_event=1, lookback_trading_days=500):
    """严格时间方向匹配：对照日在信号前，且对照未来120日窗口在信号前结束。"""
    closes = [float(x[1]) for x in rows]
    base = 252
    def features(idx):
        pos = base + idx
        if pos < 60: return None
        c = closes[pos]
        r20 = (c / closes[pos-20] - 1) * 100
        r60 = (c / closes[pos-60] - 1) * 100
        daily = [(closes[k] / closes[k-1] - 1) * 100 for k in range(pos-59, pos+1)]
        return (r20, r60, statistics.pstdev(daily))
    def outcome(idx, horizon):
        pos = base + idx
        if pos + horizon >= len(closes): return None
        path = [(closes[k] / closes[pos] - 1) * 100 for k in range(pos+1, pos+horizon+1)]
        return {"return_pct": round(path[-1], 2), "max_adverse_pct": round(min(path), 2)}
    event_set = set(all_event_indices)
    used_controls = []
    results = []
    overlap_pairs = sum(1 for i, a in enumerate(sorted(all_event_indices))
                        for b in sorted(all_event_indices)[i+1:] if b-a < 120)
    for event in sorted(events, key=lambda x: x["date"]):
        idx = next((i for i, x in enumerate(observations) if x["date"] == event["date"]), None)
        if idx is None: continue
        target = features(idx)
        if target is None: continue
        candidates = []
        # 只从指定历史窗口找对照；对照的120日结果必须在信号日前完成。
        for j in range(max(60, idx-lookback_trading_days), idx-120):
            if any(abs(j-e) < 120 for e in event_set): continue
            if any(abs(j-u) < 120 for u in used_controls): continue
            fv = features(j)
            if fv is None: continue
            dist = (((fv[0]-target[0])/8.0)**2 +
                    ((fv[1]-target[1])/15.0)**2 +
                    ((fv[2]-target[2])/1.5)**2) ** 0.5
            candidates.append((dist, j, fv))
        candidates.sort(key=lambda x: x[0])
        chosen = candidates[:controls_per_event]
        rec = {"signal_date": event["date"], "signal_features": {
            "return_20d_pct": round(target[0], 2), "return_60d_pct": round(target[1], 2),
            "daily_volatility_60d_pct": round(target[2], 3)}, "controls": []}
        for dist, j, fv in chosen:
            used_controls.append(j)
            ctrl = {"date": observations[j]["date"], "distance": round(dist, 3),
                    "features": {"return_20d_pct": round(fv[0], 2), "return_60d_pct": round(fv[1], 2),
                                 "daily_volatility_60d_pct": round(fv[2], 3)}}
            for h in (20, 60, 120): ctrl[f"forward_{h}d"] = outcome(j, h)
            rec["controls"].append(ctrl)
        for h in (20, 60, 120): rec[f"signal_forward_{h}d"] = outcome(idx, h)
        results.append(rec)
    summary = {}
    for h in (20, 60, 120):
        dr, dm = [], []
        for rec in results:
            sig = rec.get(f"signal_forward_{h}d")
            ctrls = [c.get(f"forward_{h}d") for c in rec["controls"]]
            ctrls = [c for c in ctrls if c is not None]
            if sig and ctrls:
                dr.append(sig["return_pct"] - statistics.mean(c["return_pct"] for c in ctrls))
                dm.append(sig["max_adverse_pct"] - statistics.mean(c["max_adverse_pct"] for c in ctrls))
        summary[str(h)] = {"paired_cases": len(dr),
            "mean_return_difference_pct_points": round(statistics.mean(dr), 2) if dr else None,
            "median_return_difference_pct_points": round(statistics.median(dr), 2) if dr else None,
            "mean_max_adverse_difference_pct_points": round(statistics.mean(dm), 2) if dm else None}
    return {"matching_method": f"仅从信号日前最多{lookback_trading_days}个交易日选取；对照日未来120交易日窗口必须在信号日前结束；此前20日收益、60日收益及60日波动率按固定尺度最近邻匹配；每个对照日期全局唯一，任意两个对照日期至少间隔120个交易日；排除距任一同类信号120日以内的对照日。",
        "lookback_trading_days": lookback_trading_days,
        "controls_per_event": controls_per_event, "event_count": len(results),
        "matched_event_count": sum(1 for x in results if x["controls"]),
        "unique_control_count": len(used_controls), "control_dates_unique": len(used_controls) == len(set(used_controls)),
        "control_windows_non_overlapping": all(abs(a-b) >= 120 for i,a in enumerate(used_controls) for b in used_controls[i+1:]),
        "event_pairs_with_overlapping_120d_windows": overlap_pairs,
        "summary_signal_minus_control": summary, "cases": results,
        "caveat": "严格时间方向的探索性匹配；控制日期和其120日结果均早于信号日，控制样本全局去重且窗口不重叠。事件自身可能密集并共享未来窗口，因此事件组统计仍非独立样本，不能作因果推断。"}


def _non_overlapping_events(events, date_to_index, min_gap=120):
    """按日期顺序贪心保留事件；相邻保留信号至少间隔min_gap个交易日。"""
    ordered = sorted(events, key=lambda x: x["date"])
    selected = []
    selected_indices = []
    last_idx = None
    for event in ordered:
        idx = date_to_index.get(event["date"])
        if idx is None:
            continue
        if last_idx is None or idx - last_idx >= min_gap:
            selected.append(event)
            selected_indices.append(idx)
            last_idx = idx
    return {
        "method": f"按日期从早到晚贪心保留；相邻信号至少间隔{min_gap}个交易日。该方法确定性、非随机，不按收益挑选。",
        "original_event_count": len(events),
        "selected_event_count": len(selected),
        "dropped_overlapping_event_count": len(events) - len(selected),
        "selected_events": selected,
        "selected_indices": selected_indices,
    }

def _recent_cycle_scope(rows, cycle_count=3):
    """按正式周期引擎识别最近N个大周期；保留周期前252日仅作指标预热，不纳入统计。"""
    full = run(rows, include_history=True)
    history = full.get("daily_history", [])
    starts = []
    previous_state = None
    date_to_idx = {day.isoformat(): i for i, (day, _) in enumerate(rows)}
    for item in history:
        state = item.get("state")
        if state == "深跌跟踪" and previous_state in ("正常观察", "确认后跟踪"):
            starts.append(item["date"])
        previous_state = state
    # 防止数据起点恰好处于深跌周期时漏掉首个可观察周期。
    if history and history[0].get("state") == "深跌跟踪":
        starts.insert(0, history[0]["date"])
    selected = starts[-cycle_count:]
    if not selected:
        raise ValueError("无法从正式周期引擎识别大周期起点，不能执行最近周期验证")
    scope_start = selected[0]
    scope_idx = date_to_idx[scope_start]
    warmup_idx = max(0, scope_idx - 252)
    scoped_rows = rows[warmup_idx:]
    return scoped_rows, {
        "selection_rule": "沿用正式周期引擎：从正常观察进入深跌跟踪，或从确认后跟踪回撤20%进入新深跌周期；按最近周期起点倒序取最近3个，包含当前未完成周期。",
        "requested_cycle_count": cycle_count,
        "available_cycle_count": len(starts),
        "selected_cycle_start_dates": selected,
        "evaluation_start_date": scope_start,
        "warmup_start_date": scoped_rows[0][0].isoformat(),
        "warmup_trading_days": scope_idx - warmup_idx,
        "warmup_excluded_from_statistics": True,
        "full_data_end": rows[-1][0].isoformat(),
        "full_data_trading_days": len(rows),
        "scoped_data_trading_days_including_warmup": len(scoped_rows),
    }


def validate(rows):
    rows, cycle_scope = _recent_cycle_scope(rows, cycle_count=3)
    observations = []
    stage4_rule_audit = Counter()
    stage4_context_audit = Counter()
    stage6_entry_audit = Counter()
    sequential_stage6_audit = Counter()
    sequential_stage6_seen_stage5 = False
    previous_actual_stage = None
    stage4_mismatch_cases = []
    stage6_jump_cases = []
    for end in range(252, len(rows) + 1):
        prefix = rows[:end]
        engine = run(prefix)
        stage = identify_six_stage(prefix, engine)
        stage_no = int(stage["stage_no"])
        trough = (engine.get("current", {}).get("candidate_trough") or {})
        observations.append({
            "date": prefix[-1][0].isoformat(), "close": float(prefix[-1][1]),
            "stage": int(stage["stage_no"]), "trough_date": trough.get("date"),
            "trough_close": trough.get("close"),
        })

        closes = [float(x[1]) for x in prefix]
        weekly = _weekly_closes(prefix)
        sma20, sma50 = _sma(closes, 20), _sma(closes, 50)
        prev20 = _sma(closes[:-5], 20)
        close = closes[-1]
        # 冻结定义：收盘高于20/50日均线，且20日均线上行。
        intended = bool(sma20 and sma50 and prev20 and close > sma20 and
                        close > sma50 and sma20 > prev20)
        # 当前代码的额外限制：20日均线还必须高于50日均线。
        stricter = bool(sma20 and sma50 and prev20 and close > sma20 > sma50 and
                        sma20 > prev20)
        stage4_rule_audit["intended_daily_condition_true"] += int(intended)
        stage4_rule_audit["current_stricter_condition_true"] += int(stricter)
        stage4_rule_audit["mismatch_intended_true_but_stricter_false"] += int(intended and not stricter)
        if intended and not stricter:
            stage4_mismatch_cases.append({
                "date": prefix[-1][0].isoformat(), "close": round(close, 3),
                "sma20": round(sma20, 3), "sma50": round(sma50, 3),
                "sma20_prev5": round(prev20, 3), "engine_state": engine.get("state"),
                "actual_stage": stage_no,
            })

        engine_state = engine.get("state")
        stage4_context_audit["frozen_condition_and_rebound_state"] += int(
            intended and engine_state in ("超跌反弹", "回撤修复", "确认后跟踪"))
        stage4_context_audit["frozen_condition_but_not_rebound_state"] += int(
            intended and engine_state not in ("超跌反弹", "回撤修复", "确认后跟踪"))
        stage4_context_audit["stricter_condition_and_rebound_state"] += int(
            stricter and engine_state in ("超跌反弹", "回撤修复", "确认后跟踪"))
        stage4_context_audit["frozen_condition_actual_stage4"] += int(intended and stage_no == 4)
        stage4_context_audit["frozen_condition_actual_stage5_or_6"] += int(intended and stage_no in (5, 6))
        stage4_context_audit["frozen_condition_actual_stage3_or_lower"] += int(intended and stage_no <= 3)

        # 阶段6条件与阶段5条件同时成立时，比较现行即时越级与“先观察到阶段5”影子规则。
        ev = stage.get("evidence", {})
        stage6_eligible = bool(ev.get("weekly_trend_up") and ev.get("weekly_breakout_26w"))
        stage5_eligible = bool(ev.get("weekly_trend_up") and engine_state == "确认后跟踪")
        if stage6_eligible:
            stage6_entry_audit["stage6_condition_days"] += 1
            if previous_actual_stage in (3, 4):
                stage6_jump_cases.append({
                    "date": prefix[-1][0].isoformat(), "close": round(close, 3),
                    "previous_actual_stage": previous_actual_stage, "actual_stage": stage_no,
                    "engine_state": engine_state,
                    "weekly_close": round(weekly[-1], 3),
                    "weekly_sma10": round(_sma(weekly, 10), 3),
                    "weekly_sma20": round(_sma(weekly, 20), 3),
                    "prior_26_week_high": round(max(weekly[-27:-1]), 3) if len(weekly) >= 27 else None,
                })
            if previous_actual_stage in (3, 4):
                stage6_entry_audit["eligible_after_stage3_or_4"] += 1
            if previous_actual_stage == 5:
                stage6_entry_audit["eligible_after_stage5"] += 1
            if not sequential_stage6_seen_stage5:
                sequential_stage6_audit["first_eligible_day_as_stage5"] += 1
                sequential_stage6_seen_stage5 = True
                shadow_stage = 5
            else:
                sequential_stage6_audit["stage6_after_prior_stage5"] += 1
                shadow_stage = 6
        else:
            shadow_stage = stage_no
            if not stage5_eligible:
                sequential_stage6_seen_stage5 = False
        sequential_stage6_audit[f"shadow_stage_{shadow_stage}_days"] += 1
        if stage_no == 6 and not stage6_eligible:
            stage6_entry_audit["actual_stage6_without_condition_flag"] += 1
        previous_actual_stage = stage_no

    counts = Counter(x["stage"] for x in observations)
    transitions = []
    for i, item in enumerate(observations):
        if i == 0 or item["stage"] != observations[i-1]["stage"]:
            transitions.append({"date": item["date"], "stage": item["stage"]})
    durations = []
    for i, item in enumerate(transitions):
        start_idx = next(j for j, x in enumerate(observations) if x["date"] == item["date"])
        end_idx = (next((j for j, x in enumerate(observations) if x["date"] == transitions[i+1]["date"]),
                        len(observations)) if i+1 < len(transitions) else len(observations))
        durations.append({"stage": item["stage"], "start": item["date"],
                          "end": transitions[i+1]["date"] if i+1 < len(transitions) else None,
                          "sessions": end_idx-start_idx})

    stage3_entries = _stage_entries(observations, 3)
    # 同一候选谷底只计首次阶段3进入，避免重复信号夸大样本量。
    unique_stage3 = []
    seen_troughs = set()
    for i in stage3_entries:
        td = observations[i]["trough_date"]
        if td and td not in seen_troughs:
            unique_stage3.append(i)
            seen_troughs.add(td)

    stage6_entries = _stage_entries(observations, 6)
    transition_pairs = Counter(
        f'{transitions[i]["stage"]}->{transitions[i+1]["stage"]}'
        for i in range(len(transitions)-1))
    stage6_exits = Counter(
        str(transitions[i+1]["stage"])
        for i in range(len(transitions)-1) if transitions[i]["stage"] == 6)

    raw_stage3 = _forward_stage3(rows, observations, stage3_entries)
    unique_stage3_records = _forward_stage3(rows, observations, unique_stage3)
    stage6_records = _forward_stage6(rows, observations, stage6_entries)

    duration_by_stage = defaultdict(list)
    for d in durations:
        duration_by_stage[str(d["stage"])].append(d["sessions"])

    date_to_index = {x["date"]: i for i, x in enumerate(observations)}
    def _add_forward_outcomes(items):
        enriched = []
        for item in items:
            idx = date_to_index[item["date"]]
            future = rows[252 + idx + 1:]
            record = dict(item)
            for horizon in (20, 60, 120):
                window = future[:horizon]
                if len(window) == horizon:
                    changes = [(float(close) / item["close"] - 1) * 100 for _, close in window]
                    record[f"forward_return_{horizon}d_pct"] = round(changes[-1], 2)
                    record[f"forward_max_adverse_{horizon}d_pct"] = round(min(changes), 2)
                else:
                    record[f"forward_return_{horizon}d_pct"] = None
                    record[f"forward_max_adverse_{horizon}d_pct"] = None
            enriched.append(record)
        return enriched

    def _quantile_samples(items, limit=12):
        if len(items) <= limit:
            return items
        indexes = sorted(set(round(i * (len(items) - 1) / (limit - 1)) for i in range(limit)))
        return [items[i] for i in indexes]

    return {
        "validation_version": "walk-forward-v3-recent-3-cycles",
        "cycle_scope": cycle_scope,
        "method": "逐交易日截断历史数据；每个日期仅使用当日及之前的收盘价；原周期引擎与六阶段规则按当日重算。",
        "data_start": rows[0][0].isoformat(), "data_end": rows[-1][0].isoformat(),
        "trading_days": len(rows), "evaluated_days": len(observations),
        "evaluation_start": observations[0]["date"] if observations else None,
        "stage1_scope_note": "六阶段函数要求至少252个交易日；因此最早251个交易日未被阶段分类。阶段1天数为评估区间内的观察值，不代表完整历史阶段1不存在。",
        "stage_day_counts": {str(k): counts.get(k, 0) for k in range(1, 7)},
        "stage_durations": durations,
        "stage_duration_summary": {
            str(k): {"segments": len(v), "median_sessions": round(statistics.median(v), 2),
                     "one_to_three_session_segments": sum(1 for n in v if n <= 3)}
            for k, v in sorted(duration_by_stage.items())},
        "transition_pair_counts": dict(sorted(transition_pairs.items())),
        "stage6_exit_stage_counts": dict(sorted(stage6_exits.items())),
        "stage3_signal_deduplication": {
            "raw_stage3_entries": len(stage3_entries),
            "unique_candidate_troughs": len(unique_stage3),
            "raw_forward_audit": raw_stage3,
            "unique_trough_forward_audit": unique_stage3_records,
            "unique_trough_summary": _summarize(
                unique_stage3_records, [f"new_low_within_{h}d" for h in (20, 40, 60)]),
        },
        "stage6_entry_forward_audit": stage6_records,
        "stage6_forward_summary": _summarize(
            stage6_records, [f"return_{h}d_pct" for h in (20, 40, 60)] +
                            [f"max_adverse_excursion_{h}d_pct" for h in (20, 40, 60)]),
        "matched_control_audit": {
            "stage4_mismatch": _matched_control_audit(rows, observations, stage4_mismatch_cases,
                [date_to_index[x["date"]] for x in stage4_mismatch_cases]),
            "stage6_jump": _matched_control_audit(rows, observations, stage6_jump_cases,
                [date_to_index[x["date"]] for x in stage6_jump_cases]),
        },
        "non_overlapping_event_audit": {
            "minimum_signal_gap_trading_days": 120,
            "stage4_mismatch": (lambda x: {
                "selection_method": x["method"],
                "original_event_count": x["original_event_count"],
                "selected_event_count": x["selected_event_count"],
                "dropped_overlapping_event_count": x["dropped_overlapping_event_count"],
                "strict_matched_control": _matched_control_audit(
                    rows, observations, x["selected_events"], x["selected_indices"])
            })(_non_overlapping_events(stage4_mismatch_cases, date_to_index)),
            "stage6_jump": (lambda x: {
                "selection_method": x["method"],
                "original_event_count": x["original_event_count"],
                "selected_event_count": x["selected_event_count"],
                "dropped_overlapping_event_count": x["dropped_overlapping_event_count"],
                "strict_matched_control": _matched_control_audit(
                    rows, observations, x["selected_events"], x["selected_indices"])
            })(_non_overlapping_events(stage6_jump_cases, date_to_index)),
            "caveat": "非重叠事件筛选降低信号自身窗口重叠，但会减少样本；贪心选择受最早事件顺序影响。仍属探索性匹配，不能作因果推断。"
        },
        "lookback_sensitivity_audit": {
            "lookback_windows_trading_days": [500, 1000, 1500],
            "fixed_constraints": "保持信号事件集合不变；仅改变对照历史搜索窗口。时间方向、对照未来120日窗口必须在信号日前结束、对照全局唯一、对照窗口至少间隔120日、排除距同类事件120日以内的对照日期等条件不变。",
            "stage4_mismatch": {
                str(window): _matched_control_audit(
                    rows, observations,
                    _non_overlapping_events(stage4_mismatch_cases, date_to_index)["selected_events"],
                    _non_overlapping_events(stage4_mismatch_cases, date_to_index)["selected_indices"],
                    lookback_trading_days=window)
                for window in (500, 1000, 1500)
            },
            "stage6_jump": {
                str(window): _matched_control_audit(
                    rows, observations,
                    _non_overlapping_events(stage6_jump_cases, date_to_index)["selected_events"],
                    _non_overlapping_events(stage6_jump_cases, date_to_index)["selected_indices"],
                    lookback_trading_days=window)
                for window in (500, 1000, 1500)
            },
            "caveat": "所有匹配对照候选均限制在最近3个大周期的评估区间内；周期起点之前的预热数据不参与匹配。窗口敏感性仅用于比较这3个周期内部不同历史回看长度的匹配质量。"
        },
        "representative_case_samples": {
            "selection_method": "按日期顺序对完整案例序列等距抽样，最多每类12例；非随机抽样，仅用于人工核验。",
            "stage4_frozen_true_current_stricter_false": {
                "total_cases": len(stage4_mismatch_cases),
                "samples": _add_forward_outcomes(_quantile_samples(stage4_mismatch_cases)),
            },
            "stage6_eligible_after_actual_stage3_or_4": {
                "total_cases": len(stage6_jump_cases),
                "samples": _add_forward_outcomes(_quantile_samples(stage6_jump_cases)),
            },
        },
        "stage4_context_audit": {
            "counts": dict(stage4_context_audit),
            "note": "进一步区分均线冻结条件、周期引擎状态与实际阶段结果；条件满足不代表一定应进入阶段4。"
        },
        "stage6_sequential_rule_comparison": {
            "current_rule_counts": dict(stage6_entry_audit),
            "shadow_rule_counts": dict(sequential_stage6_audit),
            "shadow_definition": "仅作对照：阶段6条件首次成立时先记为阶段5；在同一连续周线趋势确认区间内，后续再次满足阶段6条件才记为阶段6；周线趋势确认条件失效后重置。此影子规则不改变正式识别。",
            "note": "用于衡量先经过阶段5的代价与影响，不代表已批准修改正式阶段定义。"
        },
        "stage4_frozen_rule_audit": {
            "frozen_definition": "收盘价高于20日及50日均线，且20日均线上行。",
            "current_code_extra_condition": "20日均线必须高于50日均线。",
            "daily_condition_counts": dict(stage4_rule_audit),
            "note": "仅审计条件差异，不更改六阶段识别规则。"
        },
        "caveat": "历史识别稳定性审计，不是收益回测或未来预测；阶段3唯一谷底统计按候选谷底日期去重；未来窗口不完整的记录不计入统计。",
    }


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "real_data/01_指数数据/cyb_index_daily.csv"
    print(json.dumps(validate(load_rows(path)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
