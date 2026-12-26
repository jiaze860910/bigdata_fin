"""V1.6.4 audit: reconcile provider volume units and assess breadth reconstruction."""
from __future__ import annotations
from statistics import median

VOLUME_RAW_TO_SHARES = 100
MIGRATION_DATE = "2026-04-01"

# Direct same-session provider/API observations. Values are raw provider fields.
# The CSV matched Tencent x100 on Mar 30-31, then matched raw Tencent on Apr 1 onward.
VOLUME_RECONCILIATION_SAMPLES = [
    {"date":"2026-03-30","tencent_raw_lots":172193857,"eastmoney_raw_lots":177208440,
     "csv_volume_before_migration":17219385707,"csv_vs_tencent_multiplier":100.0},
    {"date":"2026-03-31","tencent_raw_lots":178168265,"eastmoney_raw_lots":185740896,
     "csv_volume_before_migration":17816826549,"csv_vs_tencent_multiplier":100.0},
    {"date":"2026-04-01","tencent_raw_lots":180123659,"eastmoney_raw_lots":186799094,
     "csv_volume_before_migration":180123659,"csv_vs_tencent_multiplier":1.0},
    {"date":"2026-04-02","tencent_raw_lots":174675433,"eastmoney_raw_lots":180448858,
     "csv_volume_before_migration":174675433,"csv_vs_tencent_multiplier":1.0},
    {"date":"2026-04-10","tencent_raw_lots":205391067,"eastmoney_raw_lots":211593352,
     "csv_volume_before_migration":205391067,"csv_vs_tencent_multiplier":1.0},
]


def volume_and_breadth_data_audit(daily_ohlcv):
    rows = sorted(daily_ohlcv or [], key=lambda x: x[0])
    if not rows:
        return {"version":"1.6.4","volume":{"status":"unavailable"},
                "market_breadth":{"status":"unavailable"}}
    volumes = [float(r[5]) for r in rows]
    breaks=[]
    for i in range(20,len(rows)):
        base=median(volumes[i-20:i])
        value=volumes[i]
        if base>0 and value>0:
            ratio=value/base
            if ratio<=0.1 or ratio>=10:
                breaks.append({"date":rows[i][0].isoformat(),"volume":round(value,2),
                    "prior_20d_median":round(base,2),"ratio_to_prior_20d_median":round(ratio,4),
                    "direction":"down" if ratio<1 else "up"})
    return {
        "version":"1.6.4",
        "as_of_date":rows[-1][0].isoformat(),
        "daily_rows":len(rows),
        "volume":{
            "status":"normalized_no_10x_break_detected" if not breaks else "break_remains_after_normalization",
            "unit":"shares",
            "provider_raw_unit":"lots_of_100_shares",
            "raw_to_canonical_multiplier":VOLUME_RAW_TO_SHARES,
            "migration_date":MIGRATION_DATE,
            "migration_rows_expected":182,
            "migration_window_end":"2026-12-25",
            "migration_rows_observed":sum(1 for r in rows if MIGRATION_DATE<=r[0].isoformat()<="2026-12-25"),
            "reconciliation_samples":VOLUME_RECONCILIATION_SAMPLES,
            "first_detected_break":breaks[0] if breaks else None,
            "break_count":len(breaks),
            "source_lineage":{
                "primary_current_update_source":"Tencent 399006 unadjusted daily K-line",
                "backup_current_update_source":"Eastmoney 399006 unadjusted daily K-line",
                "raw_unit":"lots; one lot represents 100 shares",
                "canonical_unit":"shares",
                "normalization":"Both provider raw volume fields multiplied by 100 before persistence.",
                "cross_source_volume_difference":"Same-session Tencent/Eastmoney raw volume differs by roughly 3%-4% in the sampled dates; same order of magnitude and not interchangeable without source tags.",
                "historical_row_level_source_tags":False,
                "pre_migration_historical_unit":"Immediate pre-break CSV rows on 2026-03-30/31 match Tencent raw volume multiplied by 100; older history has no per-row source/unit tags and remains less directly verifiable."
            },
            "decision":"Use shares as the canonical unit. The 2026-04-01 to latest CSV window was migrated from raw lots to shares; future Tencent/Eastmoney rows are normalized before append. Continue to flag older historical provider provenance as incomplete."
        },
        "market_breadth":{
            "status":"partial_membership_sources_found_not_yet_reconstructed",
            "required_series":[
                "complete point-in-time 399006 constituent membership and effective dates",
                "daily adjusted constituent prices for above-20/50/120/200-day breadth",
                "daily advances/declines/unchanged counts for the point-in-time constituent set"
            ],
            "available_evidence":[
                {"source":"Sina Finance current constituent list with inclusion dates",
                 "url":"https://vip.stock.finance.sina.com.cn/corp/go.php/vII_NewestComponent/indexid/399006.phtml",
                 "coverage":"Current constituents and their inclusion dates, including surviving names dating back to 2010; does not provide exit dates or complete historical membership snapshots."},
                {"source":"CNI official 2015 sample adjustment PDF",
                 "url":"https://www.cnindex.com.cn/zh_information/notices_news/2015/201506/P020191213391374825104.pdf",
                 "coverage":"Official additions/removals for the 2015 adjustment."},
                {"source":"CNI official 2016 sample adjustment PDF",
                 "url":"https://www.cnindex.com.cn/zh_information/notices_news/2016/201606/P020191213349483925332.pdf",
                 "coverage":"Official additions/removals for the 2016 adjustment."},
                {"source":"CNI official 2018 sample adjustment PDF",
                 "url":"https://www.cnindex.com.cn/zh_information/notices_news/2018/201809/P020191213349081446659.pdf",
                 "coverage":"Official additions/removals for the 2018 adjustment."},
                {"source":"CNI official 2019 and 2020 adjustment announcements",
                 "url":"https://www.cnindex.com.cn/zh_information/notices_news/2019/201906/P020191213348892434278.pdf",
                 "coverage":"Official 2019 sample adjustment; 2020 adjustment records also located in CNI notices archive."},
                {"source":"CNI official 2022 adjustment announcement",
                 "url":"https://www.cnindex.com.cn/zh_information/notices_news/2022/202201/t20220118_17966.html",
                 "coverage":"Official 2022 additions/removals for the relevant semiannual adjustment."},
                {"source":"CNI official 2024 adjustment PDF",
                 "url":"https://www.cnindex.com.cn/zh_information/notices_news/2024y/202406/P020240603626815189334.pdf",
                 "coverage":"Official 2024 sample adjustment."},
                {"source":"SZSE official 2026 adjustment announcement",
                 "url":"https://www.szse.cn/www/disclosure/notice/t20261127_624123.html",
                 "coverage":"Official 2026-12-14 effective adjustment list."}
            ],
            "coverage_start":None,
            "coverage_end":None,
            "continuous_daily_observations":0,
            "reconstruction_gaps":[
                "The current-constituent list lacks exit dates.",
                "The complete sequence of every semiannual adjustment from 2010 to 2026 has not yet been assembled and reconciled.",
                "Daily historical prices for all constituents, including delisted names, have not yet been assembled."
            ],
            "survivorship_bias":"Do not use today's constituents to backfill earlier breadth. A valid historical breadth series requires membership effective dates and historical prices for constituents that later exited or delisted.",
            "decision":"Historical membership reconstruction appears feasible from the current constituent inclusion-date list plus official adjustment notices, but completeness is not yet verified. Do not calculate breadth until every rebalance event and constituent price coverage pass audit."
        },
        "limitations":[
            "The five volume reconciliation observations establish the immediate 2026-04-01 unit break; they do not certify every older row's original provider.",
            "Tencent and Eastmoney raw volumes differ by several percent even after unit normalization; retain source identity when possible.",
            "No full point-in-time daily breadth series is yet available.",
            "Research-only audit; no top score, alert, official cycle rule, or position instruction is created."
        ]
    }
