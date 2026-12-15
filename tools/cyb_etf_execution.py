#!/usr/bin/env python3
"""ETF execution reality check for frozen ChiNext cycle positions.

Uses Eastmoney forward-adjusted (qfq) ETF daily close prices. The signal engine
remains the ChiNext Composite Index 399006; ETF prices are used only for
execution returns. This is a historical simulation, not live trading advice.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

sys_path = str(Path(__file__).resolve().parent)
import sys
if sys_path not in sys.path:
    sys.path.insert(0, sys_path)

from cyb_cycle_monitor import DEFAULT_CSV, load_rows, run
from cyb_position_strategy import target_position

FUNDS = [
    {"code": "159915", "name": "易方达创业板ETF", "benchmark": "创业板指数", "management_fee_pct": 0.15, "custody_fee_pct": 0.05, "inception": "2011-09-20", "role": "主测试"},
    {"code": "159949", "name": "华安创业板50ETF", "benchmark": "创业板50指数", "management_fee_pct": 0.50, "custody_fee_pct": 0.10, "inception": "2016-06-30", "role": "风格对照"},
]
COST_BPS = (0, 5, 10, 20, 30)
CASH_YIELD_ANNUAL_PCT = (0.0, 1.0, 2.0)  # scenario assumptions, not historical deposit rates
COST_COMPONENT_SCENARIOS = (
    {"name": "低成本", "commission_bps_per_side": 2.5, "spread_bps_per_side": 1.0, "slippage_bps_per_side": 0.5},
    {"name": "中性成本", "commission_bps_per_side": 2.5, "spread_bps_per_side": 2.0, "slippage_bps_per_side": 1.0},
    {"name": "偏高成本", "commission_bps_per_side": 2.5, "spread_bps_per_side": 4.0, "slippage_bps_per_side": 2.0},
)


def fetch_etf_bars(code: str, end_date: date | None = None) -> list[dict]:
    """Fetch qfq daily ETF bars. qfq adjusts historical prices for distributions."""
    end_date = end_date or date.today()
    secid = f"0.{code}"
    params = {
        "secid": secid,
        "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
        "klt": "101",
        "fqt": "1",
        "beg": "19900101",
        "end": end_date.strftime("%Y%m%d"),
    }
    url = "https://push2his.eastmoney.com/api/qt/stock/kline/get?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; ChiNextETFExecutionAudit/1.0)",
        "Referer": "https://quote.eastmoney.com/",
        "Accept": "application/json,text/plain,*/*",
    })
    with urllib.request.urlopen(request, timeout=40) as response:
        payload = json.loads(response.read().decode("utf-8"))
    data = payload.get("data") or {}
    klines = data.get("klines") or []
    if not klines:
        raise RuntimeError(f"Eastmoney returned no qfq bars for ETF {code}")
    rows = []
    for line in klines:
        fields = line.split(",")
        if len(fields) < 6:
            continue
        rows.append({
            "date": fields[0],
            "open": float(fields[1]),
            "close": float(fields[2]),
            "high": float(fields[3]),
            "low": float(fields[4]),
            "volume": float(fields[5]),
            "amount": float(fields[6]) if len(fields) > 6 and fields[6] else None,
        })
    rows.sort(key=lambda x: x["date"])
    if len(rows) < 250:
        raise RuntimeError(f"ETF {code} history unexpectedly short: {len(rows)} rows")
    return rows


def portfolio_metrics(prices: list[float], positions: list[float], cost_bps: float, cash_yield_annual_pct: float = 0.0, cost_components: dict | None = None) -> dict:
    if len(prices) != len(positions) or len(prices) < 2:
        raise ValueError("ETF prices and positions must have equal length >= 2")
    equity = peak = 1.0
    max_dd = 0.0
    turnover = 0.0
    changes = 0
    for i in range(1, len(prices)):
        daily_return = prices[i] / prices[i - 1] - 1.0
        cash_daily_return = (1.0 + cash_yield_annual_pct / 100.0) ** (1.0 / 252.0) - 1.0
        portfolio_return = daily_return * positions[i - 1] + cash_daily_return * (1.0 - positions[i - 1])
        equity *= 1.0 + portfolio_return
        traded = abs(positions[i] - positions[i - 1])
        turnover += traded
        changes += traded > 0
        component_bps = sum(float(v) for v in (cost_components or {}).values())
        effective_bps = cost_bps + component_bps
        equity *= max(0.0, 1.0 - traded * effective_bps / 10000.0)
        peak = max(peak, equity)
        max_dd = max(max_dd, 1.0 - equity / peak)
    years = (len(prices) - 1) / 252.0
    return {
        "total_return_pct": round((equity - 1.0) * 100.0, 2),
        "cagr_pct": round((equity ** (1.0 / years) - 1.0) * 100.0, 2),
        "max_drawdown_pct": round(max_dd * 100.0, 2),
        "average_exposure_pct": round(sum(positions) / len(positions) * 100.0, 2),
        "position_change_count": int(changes),
        "one_way_turnover_pct": round(turnover * 100.0, 2),
        "ending_equity": round(equity, 5),
        "one_way_cost_bps": cost_bps,
        "cash_yield_annual_pct_assumption": cash_yield_annual_pct,
        "cost_components_bps_per_side": cost_components or {},
        "total_cost_bps_per_side": round(cost_bps + sum(float(v) for v in (cost_components or {}).values()), 3),
    }



def liquidity_metrics(bars: list[dict], positions: list[float], initial_aum_cny: float,
                     thresholds_pct: tuple[float, ...] = (0.5, 1.0, 2.0, 5.0, 10.0),
                     capacity_target_participation_pct: float = 1.0) -> dict:
    """Screen daily rebalance notional against traded value; not a market-impact model."""
    if len(bars) != len(positions) or len(bars) < 2:
        raise ValueError("Liquidity bars and positions must have equal length >= 2")
    equity = 1.0
    participations = []
    capacities = []
    missing_amount_sessions = 0
    traded_sessions = 0
    for i in range(1, len(bars)):
        previous_close = float(bars[i - 1]["close"])
        current_close = float(bars[i]["close"])
        equity *= 1.0 + (current_close / previous_close - 1.0) * positions[i - 1]
        weight_change = abs(positions[i] - positions[i - 1])
        if weight_change <= 0:
            continue
        traded_sessions += 1
        amount = bars[i].get("amount")
        if amount is None or float(amount) <= 0:
            missing_amount_sessions += 1
            continue
        notional = initial_aum_cny * equity * weight_change
        amount = float(amount)
        participation_pct = notional / amount * 100.0
        participations.append(participation_pct)
        capacities.append(amount / (equity * weight_change))
    if not participations:
        return {
            "initial_aum_cny": initial_aum_cny, "traded_sessions": traded_sessions,
            "measured_trade_sessions": 0, "missing_amount_sessions": missing_amount_sessions,
            "max_participation_pct": None, "p95_participation_pct": None,
            "sessions_over_threshold_pct": {str(x): None for x in thresholds_pct},
            "aum_capacity_target_p95_cny": None,
            "capacity_scenarios": [],
        }
    ordered = sorted(participations)
    p95_index = min(len(ordered) - 1, max(0, (95 * len(ordered) + 99) // 100 - 1))
    p95 = ordered[p95_index]
    cap_ordered = sorted(capacities)
    capacity_p05_index = min(len(cap_ordered) - 1, max(0, (5 * len(cap_ordered) + 99) // 100 - 1))
    capacity_p05 = cap_ordered[capacity_p05_index]
    return {
        "initial_aum_cny": initial_aum_cny,
        "traded_sessions": traded_sessions,
        "measured_trade_sessions": len(participations),
        "missing_amount_sessions": missing_amount_sessions,
        "max_participation_pct": round(max(participations), 4),
        "p95_participation_pct": round(p95, 4),
        "sessions_over_threshold_pct": {
            str(x): round(sum(v > x for v in participations) / len(participations) * 100.0, 2)
            for x in thresholds_pct
        },
        "aum_capacity_target_p95_cny": round(capacity_p05 * capacity_target_participation_pct / 100.0, 2),
        "capacity_scenarios": [{"max_participation_pct": p, "aum_capacity_p95_cny": round(capacity_p05 * p / 100.0, 2)} for p in (0.5, 1.0, 2.0)],
        "capacity_target_participation_pct": capacity_target_participation_pct,
        "method_note": "Daily rebalance notional divided by that session's ETF turnover amount; percentile is a historical screening statistic, not guaranteed capacity or an impact estimate.",
    }



def evaluate_fund(fund: dict, bars: list[dict], index_history: list[dict]) -> dict:
    signal_by_date = {row["date"]: row for row in index_history}
    matched = [(bar, signal_by_date[bar["date"]]) for bar in bars if bar["date"] in signal_by_date]
    if len(matched) < 250:
        raise RuntimeError(f"ETF {fund['code']} has only {len(matched)} matched index sessions")
    etf_rows = [x[0] for x in matched]
    signals = [x[1] for x in matched]
    prices = [x["close"] for x in etf_rows]
    positions = [target_position(x) for x in signals]
    costs = [portfolio_metrics(prices, positions, bps) for bps in COST_BPS]
    cash_sensitivity = [portfolio_metrics(prices, positions, 10, rate) for rate in CASH_YIELD_ANNUAL_PCT]
    liquidity_sensitivity = [liquidity_metrics(etf_rows, positions, aum) for aum in (1000000, 10000000, 50000000)]
    component_sensitivity = []
    for scenario in COST_COMPONENT_SCENARIOS:
        parts = {"commission": scenario["commission_bps_per_side"], "spread": scenario["spread_bps_per_side"], "slippage": scenario["slippage_bps_per_side"]}
        metrics = portfolio_metrics(prices, positions, 0, 0.0, parts)
        component_sensitivity.append({**scenario, **metrics})
    buy_hold = portfolio_metrics(prices, [1.0] * len(prices), 0)
    index_close = [x["close"] for x in signals]
    index_strategy = portfolio_metrics(index_close, positions, 10)
    index_buy_hold = portfolio_metrics(index_close, [1.0] * len(index_close), 0)
    latest = etf_rows[-1]
    amount_values = [x["amount"] for x in etf_rows if x["amount"] is not None]
    recent = amount_values[-20:] if amount_values else []
    return {
        **fund,
        "data_start": etf_rows[0]["date"],
        "data_end": latest["date"],
        "trading_days": len(etf_rows),
        "matched_sessions": len(matched),
        "unmatched_etf_sessions": len(bars) - len(matched),
        "latest_qfq_close": latest["close"],
        "average_amount_20_sessions_cny": round(sum(recent) / len(recent), 2) if recent else None,
        "strategy_cost_sensitivity": costs,
        "cash_yield_sensitivity_10bp": cash_sensitivity,
        "transaction_cost_component_sensitivity": component_sensitivity,
        "liquidity_sensitivity": liquidity_sensitivity,
        "buy_and_hold": buy_hold,
        "same_period_index_strategy_10bp": index_strategy,
        "same_period_index_buy_hold": index_buy_hold,
        "tracking_gap_vs_index_strategy_pct": round(costs[2]["total_return_pct"] - index_strategy["total_return_pct"], 2),
        "data_note": "ETF qfq daily close; same-day index signal is known after close and takes effect on the next ETF session. ETF trading returns include market-price premium/discount and embedded fund operating expenses reflected in price/NAV; no separate fee subtraction. Brokerage commission and spread are represented by one-way cost sensitivity.",
    }


def build_report(index_csv: Path = DEFAULT_CSV, fetcher=fetch_etf_bars) -> dict:
    index_rows = load_rows(index_csv)
    cycle = run(index_rows, include_history=True)
    history = cycle["daily_history"]
    # Convert the engine's date objects to ISO strings and keep the original close.
    history_rows = [
        {**row, "date": row["date"].isoformat() if hasattr(row["date"], "isoformat") else str(row["date"])}
        for row in history
    ]
    results = []
    errors = []
    for fund in FUNDS:
        try:
            bars = fetcher(fund["code"])
            results.append(evaluate_fund(fund, bars, history_rows))
        except Exception as exc:
            errors.append({"code": fund["code"], "name": fund["name"], "error": str(exc)})
    if not results:
        # Preserve last verified metrics during temporary upstream outages.
        cache_path = Path("docs/data/etf_execution.json")
        if not cache_path.exists():
            raise RuntimeError("No ETF execution results or cached report available: " + json.dumps(errors, ensure_ascii=False))
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        cached["refresh_status"] = "stale_upstream_unavailable"
        cached["refresh_attempt_date"] = date.today().isoformat()
        cached["last_successful_data_date"] = cached.get("generated_at")
        cached["errors"] = errors
        cached["data_warning"] = "ETF quote source unavailable; previous verified metrics retained without updating their observation date."
        return cached
    if errors:
        cache_path = Path("docs/data/etf_execution.json")
        if cache_path.exists():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            cached_by_code = {x.get("code"): x for x in cached.get("funds", [])}
            fresh_codes = {x.get("code") for x in results}
            for code, item in cached_by_code.items():
                if code not in fresh_codes and any(e.get("code") == code for e in errors):
                    results.append({**item, "data_status": "stale_cached"})
        for item in results:
            item.setdefault("data_status", "fresh")
    return {
        "version": "ChiNext ETF Execution Audit V1.0",
        "generated_at": date.today().isoformat(),
        "signal_source": "创业板指数 399006",
        "price_source": "Eastmoney daily ETF K-line, fqt=1 forward-adjusted",
        "signal_rule": "冻结现有创业板周期识别及仓位阶梯；收盘后信号次日生效",
        "cost_sensitivity_one_way_bps": list(COST_BPS),
        "cash_yield_scenarios_annual_pct": list(CASH_YIELD_ANNUAL_PCT),
        "transaction_cost_components": "Per-side bps; commission, half-spread and slippage are separate assumptions, not measured quote-level observations.",
        "liquidity_screen": "Daily rebalance notional is compared with ETF daily traded value. Capacity scenarios at 0.5%/1%/2% participation use the 5th percentile of historical per-day AUM capacity; screening only, not guaranteed execution capacity.",
        "funds": results,
        "errors": errors,
        "limitations": [
            "159915 follows the ChiNext Composite Index and is the primary execution proxy.",
            "159949 follows the ChiNext 50 Index; it is a style/constituent-concentration comparison, not a like-for-like tracker of 399006.",
            "Commission, half-spread and slippage are separate per-side assumptions; historical bid/ask and fill data are unavailable, so spread/slippage are not measured observations.",
            "Fund management and custody fees are embedded in fund NAV/market-price performance and must not be deducted again.",
            "The backtest assumes close-generated signals execute at the next session close-to-close return; opening-auction and intraday execution slippage are not separately modeled.",
            "Cash yield is shown as flat annualized 0%/1%/2% scenario sensitivity on uninvested capital, not as a reconstructed historical deposit or money-market-fund return series.",
            "Taxes, account-specific commission minimums, ETF premium/discount intraday path, and market impact are not separately modeled. Liquidity participation is a daily traded-value screen and cannot establish intraday fill capacity.",
            "The strategy's index signals are computed from the full index history, but each ETF result starts only when that ETF exists; no pre-inception ETF history is fabricated.",
        ],
    }


def main() -> None:
    report = build_report()
    output = Path("docs/data/etf_execution.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
