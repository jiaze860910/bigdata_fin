"""V1.6.5 point-in-time constituent source audit for ChiNext (399006).

This module deliberately does NOT synthesize membership intervals from an
incomplete notice set. It inventories verifiable adjustment evidence and
reports the exact blockers before any historical breadth calculation.
"""
from __future__ import annotations

INDEX_CODE = "399006"

# Dates are copied only where the source explicitly states them. Where an
# announcement says "first trading day" without naming the calendar date, the
# effective date remains null until independently resolved against the exchange
# trading calendar.
ADJUSTMENT_SOURCES = [
    {"notice_date": "2010-05-31", "effective_date": "2010-06-01", "frequency": "launch",
     "source": "SZSE launch announcement and original methodology",
     "url": "https://www.szse.cn/disclosure/notice/general/t20100531_500454.html",
     "evidence": "Initial constituents were all eligible ChiNext shares included in SZSE Composite; quarterly adjustment after sample count reached 100."},
    {"notice_date": "2010-12-13", "effective_date": None, "frequency": "quarterly",
     "source": "CNI first adjustment notice",
     "url": "https://www.cnindex.com.cn/zh_information/notices_news/2010/201207/P020191213351775959318.pdf",
     "evidence": "First periodic replacement: 8 additions and 8 removals; sample had reached 100 in 2010-08."},
    {"notice_date": "2011-03-14", "effective_date": "2011-04-01", "frequency": "quarterly",
     "source": "Shanghai Securities News reproduction of SZSE notice",
     "url": "https://finance.sina.com.cn/stock/t/20110314/01229522062.shtml",
     "evidence": "Explicit effective date and 10 additions/removals."},
    {"notice_date": "2012-03-12", "effective_date": None, "frequency": "quarterly",
     "source": "CNI sixth adjustment notice",
     "url": "https://www.cnindex.com.cn/zh_information/notices_news/2012/201207/P020191213350577096258.pdf",
     "evidence": "8 additions and 8 removals; announced implementation on first trading day of April."},
    {"notice_date": "2013-03-18", "effective_date": None, "frequency": "quarterly",
     "source": "SZSE periodic adjustment notice",
     "url": "https://www.szse.cn/disclosure/notice/general/t20130318_501084.html",
     "evidence": "7 additions and 7 removals; implementation on first trading day of April."},
    {"notice_date": "2013-09-16", "effective_date": None, "frequency": "quarterly",
     "source": "CNI fourth adjustment news",
     "url": "https://www.cnindex.com.cn/zh_information/notices_news/2013/201309/P020191213350287404678.pdf",
     "evidence": "Nine constituents replaced; index followed quarterly adjustment at that time."},
    {"notice_date": "2014-12-15", "effective_date": None, "frequency": "historical_rule_to_verify",
     "source": "SZSE adjustment announcement",
     "url": "https://www.szse.cn/disclosure/notice/general/t20141215_501336.html",
     "evidence": "399006 adjustment list referenced via CNI; first trading day of January 2015."},
    {"notice_date": "2015-03-09", "effective_date": None, "frequency": "historical_rule_to_verify",
     "source": "SZSE second adjustment of 2015",
     "url": "https://www.szse.cn/aboutus/trends/news/t20150309_518577.html",
     "evidence": "Six additions and removals; implementation on first trading day of April."},
    {"notice_date": "2015-09-14", "effective_date": None, "frequency": "historical_rule_to_verify",
     "source": "SZSE adjustment announcement",
     "url": "https://www.szse.cn/disclosure/notice/general/t20150914_501547.html",
     "evidence": "399006 additions/removals published; implementation on first trading day of October."},
    {"notice_date": "2015-06-01", "effective_date": None, "frequency": "source_record_located",
     "source": "CNI official 2015 adjustment PDF",
     "url": "https://www.cnindex.com.cn/zh_information/notices_news/2015/201506/P020191213391374825104.pdf",
     "evidence": "Official adjustment list located; detailed effective date and row-level extraction still require validation."},
    {"notice_date": "2016-06-20", "effective_date": None, "frequency": "historical_rule_to_verify",
     "source": "SZSE adjustment announcement",
     "url": "https://www.szse.cn/aboutus/trends/news/t20160620_518745.html",
     "evidence": "Seven additions/removals; implementation on first trading day of July."},
    {"notice_date": "2016-06-01", "effective_date": None, "frequency": "source_record_located",
     "source": "CNI official 2016 adjustment PDF",
     "url": "https://www.cnindex.com.cn/zh_information/notices_news/2016/201606/P020191213349483925332.pdf",
     "evidence": "Official adjustment list located; detailed effective date and row-level extraction still require validation."},
    {"notice_date": "2017-09-11", "effective_date": None, "frequency": "historical_rule_to_verify",
     "source": "SZSE adjustment announcement",
     "url": "https://www.szse.cn/disclosure/notice/general/t20170911_502151.html",
     "evidence": "Five additions/removals; implementation on first trading day of October."},
    {"notice_date": "2018-09-10", "effective_date": None, "frequency": "historical_rule_to_verify",
     "source": "SZSE adjustment announcement",
     "url": "https://www.szse.cn/disclosure/notice/general/t20180910_554739.html",
     "evidence": "Seven additions/removals; implementation on first trading day of October."},
    {"notice_date": "2018-09-01", "effective_date": None, "frequency": "source_record_located",
     "source": "CNI official 2018 adjustment PDF",
     "url": "https://www.cnindex.com.cn/zh_information/notices_news/2018/201809/P020191213349081446659.pdf",
     "evidence": "Official adjustment list located; detailed effective date and row-level extraction still require validation."},
    {"notice_date": "2019-06-01", "effective_date": None, "frequency": "source_record_located",
     "source": "CNI official 2019 adjustment record",
     "url": "https://www.cnindex.com.cn/zh_information/notices_news/2019/201906/P020191213348892434278.pdf",
     "evidence": "Official adjustment record located; exact event coverage and row-level extraction still require validation."},
    {"notice_date": "2020-01-01", "effective_date": None, "frequency": "source_record_located",
     "source": "CNI official 2020 adjustment records",
     "url": "https://www.cnindex.com.cn/",
     "evidence": "2020 adjustment records identified in CNI notices archive; exact event pages and row-level extraction pending."},
    {"notice_date": "2021-06-01", "effective_date": None, "frequency": "source_record_located",
     "source": "SZSE/CNI 2021 adjustment records",
     "url": "https://www.szse.cn/",
     "evidence": "2021 notices located; exact 399006 event pages and row-level extraction pending."},
    {"notice_date": "2022-05-30", "effective_date": None, "frequency": "source_record_located",
     "source": "CNI official 2022 adjustment announcement",
     "url": "https://www.cnindex.com.cn/zh_information/notices_news/2022/202201/t20220118_17966.html",
     "evidence": "Official 399006 adjustment record; exact effective date and full list extraction pending."},
    {"notice_date": "2023-05-29", "effective_date": "2023-06-12", "frequency": "half_yearly_current_transition_to_verify",
     "source": "SZSE adjustment announcement",
     "url": "https://www.szse.cn/marketServices/message/index/dynamic/t20230529_600689.html",
     "evidence": "Explicit 2023-06-12 effective date and 10 additions/removals."},
    {"notice_date": "2024-06-01", "effective_date": None, "frequency": "source_record_located",
     "source": "CNI official 2024 adjustment PDF",
     "url": "https://www.cnindex.com.cn/zh_information/notices_news/2024y/202406/P020240603626815189334.pdf",
     "evidence": "Official adjustment list located; row-level extraction and effective date verification pending."},
    {"notice_date": "2025-06-03", "effective_date": None, "frequency": "half_yearly_current_transition_to_verify",
     "source": "SZSE adjustment announcement",
     "url": "https://investor.szse.cn/disclosure/notice/general/t20250603_613877.html",
     "evidence": "399006 additions/removals published; effective date to be reconciled with official trading calendar."},
    {"notice_date": "2025-11-28", "effective_date": "2025-12-15", "frequency": "half_yearly_current",
     "source": "SZSE adjustment announcement",
     "url": "https://investor.szse.cn/marketServices/message/index/dynamic/t20251128_617545.html",
     "evidence": "Official adjustment list and explicit effective date."},
    {"notice_date": "2026-11-27", "effective_date": "2026-12-14", "frequency": "half_yearly_current",
     "source": "SZSE adjustment announcement",
     "url": "https://www.szse.cn/www/disclosure/notice/t20261127_624123.html",
     "evidence": "Official adjustment list and explicit effective date."},
]

CURRENT_CONSTITUENT_SOURCE = {
    "source": "Sina current constituent list with inclusion dates",
    "url": "https://vip.stock.finance.sina.com.cn/corp/go.php/vII_NewestComponent/indexid/399006.phtml",
    "limitation": "Survivors only; inclusion dates do not supply historical exit dates or delisted constituents."
}


def build_constituent_membership_audit():
    records = sorted(ADJUSTMENT_SOURCES, key=lambda x: (x["notice_date"], x["source"]))
    dated = sum(bool(x["effective_date"]) for x in records)
    official_exchange_or_index_records = sum(
        "SZSE" in x["source"] or "CNI" in x["source"] for x in records
    )
    return {
        "version": "1.6.5",
        "status": "source_inventory_in_progress_membership_intervals_not_yet_reconstructed",
        "index_code": INDEX_CODE,
        "source_record_count": len(records),
        "records_with_verified_effective_date": dated,
        "records_without_verified_effective_date": len(records) - dated,
        "official_or_index_source_record_count": official_exchange_or_index_records,
        "adjustment_sources": records,
        "current_constituent_source": CURRENT_CONSTITUENT_SOURCE,
        "membership_interval_count": 0,
        "point_in_time_membership_coverage": "not_established",
        "breadth_observations": 0,
        "frequency_regime": {
            "initial_methodology": "quarterly after the index sample reached 100; original methodology specified Jan/Apr/Jul/Oct first trading day.",
            "current_methodology": "current CNI index factsheet states semiannual adjustment.",
            "transition_date": None,
            "decision": "Do not assume a single adjustment frequency across 2010-2026; establish the rule-change date and collect every effective event before building intervals."
        },
        "blocking_gaps": [
            "The adjustment source register is not yet a complete event-by-event census for every quarter/half-year from 2010 through 2026.",
            "Some located announcements do not yet have independently verified effective dates or extracted additions/removals.",
            "The initial 100-stock baseline and all subsequent in/out rows have not yet been reconciled into a point-in-time membership ledger.",
            "Historical daily adjusted prices for all included and removed constituents, including delisted securities, are not yet assembled.",
            "No daily breadth values are calculated; today's surviving constituents must not be backfilled into earlier periods."
        ],
        "next_required_steps": [
            "Resolve historical rule-change dates and enumerate every expected rebalance event.",
            "Extract and double-check all additions/removals from official notices and construct effective-date intervals.",
            "Reconcile every interval to exactly 100 constituents after the initial index composition.",
            "Acquire adjusted daily prices with delisted-stock coverage and audit missingness.",
            "Only then calculate point-in-time above-MA20/50/120/200 and advances/declines."
        ],
        "research_only": True,
        "formal_rules_changed": False
    }
