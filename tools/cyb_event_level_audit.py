"""Event-level deduplication and forward risk audit for ChiNext recovery signals.

Research-only: causal signal dates are clustered without using future prices;
forward outcomes are attached afterward for descriptive evaluation.
"""
from datetime import date


def event_level_recovery_audit(weekly_bars, weekly_signals, weekly_confirmations=None,
                               dedup_windows=(13, 26, 39), horizons=(13, 26, 52)):
    if any(int(x) < 1 for x in dedup_windows) or len(set(dedup_windows)) != len(dedup_windows):
        raise ValueError("dedup windows must be unique positive week counts")
    if any(int(x) < 1 for x in horizons) or len(set(horizons)) != len(horizons):
        raise ValueError("forward horizons must be unique positive week counts")
    bars = sorted(list(weekly_bars or []), key=lambda x: x[0])
    index = {d.isoformat(): i for i, (d, _) in enumerate(bars)}
    signals = sorted([dict(x) for x in (weekly_signals or []) if x.get("date") in index],
                     key=lambda x: x["date"])
    confirmations = sorted([dict(x) for x in (weekly_confirmations or []) if x.get("date") in index],
                           key=lambda x: x["date"])

    def forward(i):
        start = float(bars[i][1])
        out = {}
        for horizon in horizons:
            j = i + int(horizon)
            if j >= len(bars):
                out[str(horizon)] = {"status": "pending", "return_pct": None,
                                     "max_close_drawdown_pct": None}
            else:
                future = [float(x[1]) for x in bars[i + 1:j + 1]]
                out[str(horizon)] = {
                    "status": "complete",
                    "return_pct": round((float(bars[j][1]) / start - 1) * 100, 2),
                    "max_close_drawdown_pct": round((min(future) / start - 1) * 100, 2)
                    if future else 0
                }
        return out

    results = {}
    for window in dedup_windows:
        clusters, current = [], None
        for signal in signals:
            day = date.fromisoformat(signal["date"])
            if current is None or (day - date.fromisoformat(current["last"])).days > int(window) * 7:
                if current:
                    clusters.append(current)
                current = {"first": signal, "last": signal["date"], "items": [signal]}
            else:
                current["last"] = signal["date"]
                current["items"].append(signal)
        if current:
            clusters.append(current)
        events = []
        for cluster in clusters:
            first = cluster["first"]
            i = index[first["date"]]
            statuses = first.get("path_status") or {}
            phase_counts = {}
            for item in cluster["items"]:
                phase = item.get("phase", "unresolved")
                phase_counts[phase] = phase_counts.get(phase, 0) + 1
            linked = [x for x in confirmations if first["date"] <= x["date"] <= cluster["last"]]
            if not linked:
                linked = [x for x in confirmations if 0 <=
                          (date.fromisoformat(x["date"]) - date.fromisoformat(first["date"])).days <= 91]
            events.append({
                "start_date": first["date"], "end_signal_date": cluster["last"],
                "raw_signal_count": len(cluster["items"]),
                "phase_at_first_signal": first.get("phase", "unresolved"),
                "phase_counts_in_cluster": phase_counts,
                "monthly_context_date": first.get("monthly_context_date"),
                "path_status_at_first_signal": statuses,
                "bottom_path_active": any(statuses.get(k) in ("candidate", "confirmed")
                                          for k in ("v_shape_recovery", "slow_base_formation")),
                "continuation_active": statuses.get("bull_continuation") in ("watch", "candidate", "confirmed"),
                "linked_weekly_confirmation": linked[0].get("date") if linked else None,
                "forward_outcomes": forward(i)
            })
        phase_summary = {}
        for phase in ("major_bull_candidate", "bear_market_rally", "unresolved", "unclassified"):
            group = [x for x in events if x["phase_at_first_signal"] == phase]
            if group:
                phase_summary[phase] = {
                    "events": len(group),
                    "bottom_path_events": sum(x["bottom_path_active"] for x in group),
                    "continuation_events": sum(x["continuation_active"] for x in group),
                    "positive_forward_events": {
                        str(h): sum(x["forward_outcomes"][str(h)]["status"] == "complete" and
                                    x["forward_outcomes"][str(h)]["return_pct"] > 0 for x in group)
                        for h in horizons
                    }
                }
        results[str(window)] = {
            "deduplicated_event_count": len(events),
            "raw_signal_count": sum(x["raw_signal_count"] for x in events),
            "phase_summary": phase_summary, "events": events
        }

    cases = {}
    for day in ("2019-09-30", "2021-05-28", "2024-12-20"):
        item = next((x for x in signals if x["date"] == day), None)
        if item:
            i = index[day]
            cases[day] = {
                "phase": item.get("phase"),
                "monthly_context_date": item.get("monthly_context_date"),
                "path_status": item.get("path_status", {}),
                "forward_outcomes": forward(i)
            }
    return {
        "version": "1.4.1", "research_only": True,
        "raw_signal_count": len(signals),
        "dedup_windows_weeks": list(dedup_windows),
        "by_window": results, "diagnostic_cases": cases,
        "method": "周线候选/确认episode起始信号按13/26/39周间隔聚类，每簇以最早信号为代表；对照当时月线路径状态、严格周线确认链接，并统计代表信号后13/26/52周收盘收益及收盘价最大不利回撤。前瞻结果只用于事后风险评价。",
        "limitations": [
            "去重窗口是敏感性区间，不代表唯一正确窗口；簇数不等于独立市场周期数。",
            "前瞻收益和回撤只用周收盘价，不含周内极值、交易成本或可交易性。",
            "事后标签与未来结果不参与信号生成。",
            "小样本正收益计数不是准确率、成功率或概率。",
            "研究版不修改正式规则。"
        ]
    }
