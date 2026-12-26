"""Point-in-time constituent source and event audit for ChiNext 399006."""
from __future__ import annotations

INDEX_CODE = "399006"

RULE_HISTORY = [
    {
        "start_date": "2010-06-01", "end_date": "2019-02-28",
        "frequency": "quarterly",
        "implementation": "January/April/July/October first trading day",
        "evidence": "Original index methodology; initial 78 constituents; when count reached 100 on 2010-08-20, count locked at 100 and quarterly rebalancing began.",
        "url": "https://www.szse.cn/disclosure/notice/general/t20100531_500454.html",
        "source_detail_url": "https://www.cnindex.com.cn/zh_information/notices_news/2010/201207/P020191213351726460465.pdf"
    },
    {
        "start_date": "2019-03-01", "end_date": None,
        "frequency": "semiannual",
        "implementation": "June/December; second Friday's next trading day",
        "evidence": "SZSE/CNI amendment explicitly changed ChiNext Index from quarterly to semiannual, effective 2019-03-01.",
        "url": "https://www.szse.cn/disclosure/notice/general/t20190201_564618.html"
    }
]

# Official event notices located and event dates verified from their text.
# Counts are left null when the public notice summary does not expose the
# complete ChiNext additions/removals. A notice is not considered a complete
# constituent ledger row until the actual securities are extracted.
VERIFIED_ADJUSTMENT_EVENTS = [
    {"notice_date":"2010-12-13","effective_date":None,"adds_count":8,"removes_count":8,"row_extraction":"names_only","url":"https://www.cnindex.com.cn/zh_information/notices_news/2010/201207/P020191213351775959318.pdf","note":"First periodic replacement; 8 additions and 8 removals; January 2011 first trading day."},
    {"notice_date":"2012-03-12","effective_date":None,"adds_count":8,"removes_count":8,"row_extraction":"codes_not_yet_structured","url":"https://www.cnindex.com.cn/zh_information/notices_news/2012/201207/P020191213350577096258.pdf","note":"Sixth adjustment; first trading day of April 2012."},
    {"notice_date":"2013-03-18","effective_date":None,"adds_count":7,"removes_count":7,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20130318_501084.html","note":"April 2013 first trading day."},
    {"notice_date":"2013-06-17","effective_date":None,"adds_count":8,"removes_count":8,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20130617_501105.html","note":"July 2013 first trading day."},
    {"notice_date":"2013-09-16","effective_date":None,"adds_count":9,"removes_count":9,"row_extraction":"names_only","url":"https://www.cnindex.com.cn/zh_information/notices_news/2013/201309/P020191213350287404678.pdf","note":"October 2013 first trading day."},
    {"notice_date":"2014-06-16","effective_date":None,"adds_count":6,"removes_count":6,"row_extraction":"names_only","url":"https://www.cnindex.com.cn/zh_information/notices_news/2014/201406/P020191213350058632525.pdf","note":"July 2014 first trading day."},
    {"notice_date":"2014-09-15","effective_date":"2014-10-08","adds_count":6,"removes_count":6,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20140915_501282.html","note":"Exact effective date and six additions/removals."},
    {"notice_date":"2014-12-15","effective_date":None,"adds_count":5,"removes_count":5,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20141215_501336.html","note":"January 2015 first trading day."},
    {"notice_date":"2015-03-09","effective_date":None,"adds_count":6,"removes_count":6,"row_extraction":"names_only","url":"https://www.szse.cn/aboutus/trends/news/t20150309_518577.html","note":"April 2015 first trading day."},
    {"notice_date":"2015-06-08","effective_date":None,"adds_count":7,"removes_count":7,"row_extraction":"names_only","url":"https://www.szse.cn/aboutus/trends/news/t20150608_518616.html","note":"July 2015 first trading day."},
    {"notice_date":"2015-09-14","effective_date":None,"adds_count":8,"removes_count":8,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20150914_501547.html","note":"October 2015 first trading day."},
    {"notice_date":"2016-06-20","effective_date":None,"adds_count":7,"removes_count":7,"row_extraction":"names_only","url":"https://www.szse.cn/aboutus/trends/news/t20160620_518745.html","note":"July 2016 first trading day."},
    {"notice_date":"2017-03-13","effective_date":None,"adds_count":6,"removes_count":6,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/t20170313_501964.html","note":"April 2017 first trading day."},
    {"notice_date":"2017-09-11","effective_date":None,"adds_count":5,"removes_count":5,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20170911_502151.html","note":"October 2017 first trading day."},
    {"notice_date":"2018-06-11","effective_date":None,"adds_count":5,"removes_count":5,"row_extraction":"names_only","url":"https://www.szse.cn/aboutus/trends/news/t20180611_539240.html","note":"July 2018 first trading day."},
    {"notice_date":"2018-12-10","effective_date":None,"adds_count":5,"removes_count":5,"row_extraction":"names_only","url":"https://www.szse.cn/aboutus/trends/news/t20181210_563456.html","note":"January 2019 first trading day, under old schedule."},
    {"notice_date":"2019-06-03","effective_date":"2019-06-17","adds_count":8,"removes_count":8,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20190603_567561.html","note":"First half-year schedule under revised methodology."},
    {"notice_date":"2019-12-02","effective_date":"2019-12-16","adds_count":10,"removes_count":10,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20191202_572315.html","note":"Half-yearly rebalance."},
    {"notice_date":"2020-06-02","effective_date":"2020-06-15","adds_count":None,"removes_count":None,"row_extraction":"full_list_not_yet_extracted","url":"https://www.szse.cn/disclosure/notice/t20200602_578019.html","note":"Official effective date confirmed."},
    {"notice_date":"2020-12-01","effective_date":"2020-12-14","adds_count":6,"removes_count":6,"row_extraction":"names_only","url":"https://www.szse.cn/aboutus/trends/news/t20201201_583554.html","note":"Official release states six ChiNext additions and removals."},
    {"notice_date":"2021-06-01","effective_date":"2021-06-15","adds_count":10,"removes_count":10,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/t20210601_586215.html","note":"Official half-yearly rebalance."},
    {"notice_date":"2021-11-29","effective_date":"2021-12-13","adds_count":10,"removes_count":10,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20211129_589914.html","note":"Official half-yearly rebalance."},
    {"notice_date":"2022-05-30","effective_date":"2022-06-13","adds_count":10,"removes_count":10,"row_extraction":"full_list_not_yet_extracted","url":"https://www.szse.cn/marketServices/message/index/dynamic/t20220530_593483.html","note":"Official effective date confirmed."},
    {"notice_date":"2022-11-28","effective_date":"2022-12-12","adds_count":None,"removes_count":None,"row_extraction":"full_list_not_yet_extracted","url":"https://www.szse.cn/disclosure/notice/t20221128_597558.html","note":"Official effective date confirmed."},
    {"notice_date":"2023-05-29","effective_date":"2023-06-12","adds_count":10,"removes_count":10,"row_extraction":"full_list_not_yet_extracted","url":"https://www.szse.cn/marketServices/message/index/dynamic/t20230529_600689.html","note":"Official effective date confirmed."},
    {"notice_date":"2024-08-05","effective_date":"2024-08-12","adds_count":1,"removes_count":1,"row_extraction":"codes_visible_in_source","url":"https://www.cnindex.com.cn/zh_information/notices_news/2024y/202408/P020240805528066886656.pdf","note":"Temporary ST removal and replacement; not a scheduled rebalance."},
    {"notice_date":"2025-06-03","effective_date":None,"adds_count":None,"removes_count":None,"row_extraction":"full_list_not_yet_extracted","url":"https://investor.szse.cn/disclosure/notice/general/t20250603_613877.html","note":"Official notice located; effective date to verify."},
    {"notice_date":"2025-11-28","effective_date":"2025-12-15","adds_count":None,"removes_count":None,"row_extraction":"full_list_not_yet_extracted","url":"https://investor.szse.cn/marketServices/message/index/dynamic/t20251128_617545.html","note":"Official effective date confirmed."},
    {"notice_date":"2026-05-29","effective_date":"2026-06-15","adds_count":None,"removes_count":None,"row_extraction":"full_list_not_yet_extracted","url":"https://www.szse.cn/disclosure/notice/t20260529_620819.html","note":"Official effective date confirmed."},
    {"notice_date":"2026-11-27","effective_date":"2026-12-14","adds_count":None,"removes_count":None,"row_extraction":"full_list_not_yet_extracted","url":"https://www.szse.cn/www/disclosure/notice/t20261127_624123.html","note":"Official effective date confirmed."}
]

# The 2010-06-01 baseline contained 78 names. The complete 78-code roster
# has not yet been acquired and cross-checked; do not infer it from survivors.
INITIAL_COMPOSITION = {
    "effective_date": "2010-06-01",
    "constituent_count": 78,
    "codes_extracted": 0,
    "source": "SZSE original index methodology / investor education archive",
    "url": "https://www.szse.cn/disclosure/notice/general/t20100531_500454.html",
    "secondary_url": "https://investor.szse.cn/institute/bookshelf/assembly/P020180615712859378325.pdf",
    "note": "All eligible ChiNext shares included in SZSE Composite on launch date; 78 stocks. Full security-code roster still needs a point-in-time archival source."
}

CURRENT_CONSTITUENT_SOURCE = {
    "source": "Sina current constituent list with inclusion dates",
    "url": "https://vip.stock.finance.sina.com.cn/corp/go.php/vII_NewestComponent/indexid/399006.phtml",
    "limitation": "Survivors only; inclusion dates do not supply historical exit dates or delisted constituents."
}


def build_constituent_membership_audit():
    events = sorted(VERIFIED_ADJUSTMENT_EVENTS, key=lambda x: x["notice_date"])
    dated_events = [x for x in events if x["effective_date"]]
    complete_event_rows = [x for x in events if x["row_extraction"] == "codes_visible_in_source"]
    return {
        "version": "1.6.6",
        "status": "rule_history_verified_event_register_partial_initial_roster_missing",
        "index_code": INDEX_CODE,
        "initial_composition": INITIAL_COMPOSITION,
        "rule_history": RULE_HISTORY,
        "rule_frequency_transition_date": "2019-03-01",
        "adjustment_event_count": len(events),
        "events_with_verified_effective_date": len(dated_events),
        "events_with_code_lists_visible_in_source": len(complete_event_rows),
        "events_with_partial_or_unextracted_rows": len(events) - len(complete_event_rows),
        "adjustment_events": events,
        "membership_interval_count": 0,
        "point_in_time_membership_coverage": "not_established",
        "breadth_observations": 0,
        "current_constituent_source": CURRENT_CONSTITUENT_SOURCE,
        "blocking_gaps": [
            "The complete 78-stock launch roster is not yet acquired as a verified security-code list.",
            "The event register is materially improved but still not a complete census of every quarterly event before 2019 and every half-year event after 2019.",
            "Several event notices have names/counts only; their exact security codes still need structured extraction and double-checking.",
            "Some 2023-2026 scheduled adjustment events remain missing or have incomplete rows.",
            "Historical daily adjusted prices for all included and removed constituents, including delisted securities, are not yet assembled.",
            "No daily breadth values are calculated; current constituents must not be backfilled into earlier periods."
        ],
        "next_required_steps": [
            "Acquire and verify the 78-code launch roster.",
            "Fill the missing quarterly event windows through 2018 and semiannual windows from 2023 onward.",
            "Extract additions/removals as six-digit security codes and reconcile all event counts.",
            "Replay the roster through each effective date and check count transitions, including temporary ST replacements.",
            "Only after the membership ledger is complete, acquire delisted-inclusive daily price history and calculate point-in-time breadth."
        ],
        "research_only": True,
        "formal_rules_changed": False
    }
