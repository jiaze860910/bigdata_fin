"""V1.6.3 audit of volume provenance/continuity and historical breadth availability."""
from __future__ import annotations
from statistics import median


def volume_and_breadth_data_audit(daily_ohlcv):
    rows = sorted(daily_ohlcv or [], key=lambda x: x[0])
    if not rows:
        return {"version": "1.6.3", "volume": {"status": "unavailable"},
                "market_breadth": {"status": "unavailable"}}
    volumes = [float(r[5]) for r in rows]
    breaks = []
    for i in range(20, len(rows)):
        base = median(volumes[i-20:i])
        value = volumes[i]
        if base > 0 and value > 0:
            ratio = value / base
            if ratio <= 0.1 or ratio >= 10:
                breaks.append({
                    "date": rows[i][0].isoformat(),
                    "volume": round(value, 2),
                    "prior_20d_median": round(base, 2),
                    "ratio_to_prior_20d_median": round(ratio, 4),
                    "direction": "down" if ratio < 1 else "up",
                })
    first = breaks[0] if breaks else None
    volume_status = "discontinuous_source_or_unit_unverified" if breaks else "no_10x_break_detected"
    return {
        "version": "1.6.3",
        "as_of_date": rows[-1][0].isoformat(),
        "daily_rows": len(rows),
        "volume": {
            "status": volume_status,
            "first_detected_break": first,
            "break_count": len(breaks),
            "breaks": breaks[:20],
            "source_lineage": {
                "primary_current_update_source": "Tencent 399006 unadjusted daily index K-line",
                "backup_current_update_source": "Eastmoney 399006 unadjusted daily index K-line",
                "fallback_rule": "Eastmoney is selected only when Tencent is behind the current date and Eastmoney has a newer bar.",
                "historical_row_level_source_tags": False,
                "cross_source_overlap_check": "The update script compares recent overlapping closing prices only; it does not compare volume.",
                "historical_volume_provenance": "Unknown per row: the CSV has no source/provider/unit provenance fields.",
            },
            "decision": "Do not use volume-derived top factors across the break. Do not rescale or splice volume until same-date Tencent/Eastmoney raw volume fields and provider units are directly reconciled.",
        },
        "market_breadth": {
            "status": "not_sufficient_for_longitudinal_research",
            "required_series": [
                "point-in-time 399006 constituent membership",
                "daily constituent close/adjusted close for above-20/50/120/200-day breadth",
                "daily advances/declines and unchanged counts for the index constituents",
            ],
            "available_evidence": [
                {
                    "source": "China Securities Index / 国证指数网 399006 index detail",
                    "url": "https://www.cnindex.com.cn/module/index-detail.html?indexCode=399006",
                    "coverage": "Index methodology/current constituents/historical rebalancing information; not a continuous daily historical breadth series.",
                },
                {
                    "source": "Sina Finance historical components page for 399006",
                    "url": "https://vip.stock.finance.sina.com.cn/corp/go.php/vII_HistoryComponent/indexid/399006.phtml",
                    "coverage": "Page currently returns no historical component records in the publicly retrievable view.",
                },
                {
                    "source": "Daily media snapshots",
                    "url": "https://stock.stockstar.com/RB2026040100030766.shtml",
                    "coverage": "Isolated daily constituent advance/decline counts exist (e.g. 2026-04-01); not a verified continuous historical series.",
                },
            ],
            "coverage_start": None,
            "coverage_end": None,
            "continuous_daily_observations": 0,
            "survivorship_bias": "Using today's constituents to reconstruct earlier breadth would introduce survivorship and membership look-ahead bias; historical point-in-time constituents are required.",
            "decision": "Do not calculate or infer historical constituent breadth from index OHLCV or today's constituent list. Keep breadth unavailable until point-in-time membership and constituent daily prices are obtained.",
        },
        "limitations": [
            "A 10x discontinuity is a data-quality flag, not proof of a particular provider's unit change.",
            "No per-row provider tags exist in the historical CSV, so the exact provider responsible for the break cannot be identified.",
            "The index update workflow validates close-price overlap but not volume overlap.",
            "No complete, point-in-time daily constituent breadth series is currently present in the repository.",
            "Research-only audit; it does not create a top score, alert, or official rule.",
        ],
    }
