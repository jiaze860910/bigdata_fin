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
    {"notice_date":"2010-12-13","effective_date":"2011-01-04","adds_count":8,"removes_count":8,"row_extraction":"names_only","url":"https://www.cnindex.com.cn/zh_information/notices_news/2010/201207/P020191213351775959318.pdf","note":"First periodic replacement; 8 additions and 8 removals; January 2011 first trading day."},
    {"notice_date":"2012-03-12","effective_date":"2012-04-05","adds_count":8,"removes_count":8,"row_extraction":"codes_not_yet_structured","url":"https://www.cnindex.com.cn/zh_information/notices_news/2012/201207/P020191213350577096258.pdf","note":"Sixth adjustment; first trading day of April 2012."},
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
    {"notice_date":"2026-05-29","effective_date":"2026-06-15","adds_count":None,"removes_count":None,"row_extraction":"full_list_not_yet_extracted","url":"https://www.szse.cn/disclosure/notice/t20260529_620819.html","note":"Official effective date confirmed."},
    {"notice_date":"2011-03-14","effective_date":"2011-04-01","adds_count":10,"removes_count":10,"row_extraction":"codes_visible_in_source","url":"https://finance.sina.com.cn/stock/t/20110314/01229522062.shtml","note":"2011 Q1 scheduled rebalance; code pairs reproduced from the exchange notice carried by Shanghai Securities News."},
    {"notice_date":"2011-06-20","effective_date":"2011-07-01","adds_count":9,"removes_count":9,"row_extraction":"codes_visible_in_source","url":"https://www.cnindex.com.cn/zh_information/notices_news/2011/201206/P020191213351058248121.pdf","note":"Official CNI PDF page 2 contains all nine additions and removals."},
    {"notice_date":"2011-09-19","effective_date":"2011-10-10","adds_count":5,"removes_count":5,"row_extraction":"codes_visible_in_source","url":"https://www.cnindex.com.cn/zh_information/notices_news/2011/201206/P020191213351100139293.pdf","note":"Official CNI PDF contains five additions and five removals."},
    {"notice_date":"2011-12-13","effective_date":"2012-01-04","adds_count":2,"removes_count":2,"row_extraction":"codes_visible_in_source","url":"https://www.cnindex.com.cn/zh_information/notices_news/2011/201206/P020191213351108151171.pdf","note":"Official CNI PDF page 2 contains 300224/300244 additions and 300011/300047 removals."},
    {"notice_date":"2012-06-15","effective_date":"2012-07-02","adds_count":3,"removes_count":3,"row_extraction":"codes_visible_in_source","url":"https://news.cntv.cn/20120615/103931.shtml","note":"2012 Q2 scheduled rebalance; three additions and removals with codes published in contemporaneous report."},
    {"notice_date":"2012-09-10","effective_date":"2012-10-08","adds_count":5,"removes_count":5,"row_extraction":"codes_visible_in_source","url":"https://www.nbd.com.cn/articles/2012-09-10/680543.html","note":"2012 Q3 scheduled rebalance; code pairs reported by Securities Times."}
]


# V1.6.7: structured security-code lists transcribed from SZSE/CNI notices.
# These are event deltas, not a complete historical membership ledger.
VERIFIED_ADJUSTMENT_EVENTS.extend([
    {"notice_date":"2023-11-27","effective_date":"2023-12-11","adds_count":6,"removes_count":6,"row_extraction":"codes_structured_verified","url":"https://www.szse.cn/disclosure/notice/general/t20231127_604734.html","note":"Official 2023 year-end rebalance; codes transcribed from the ChiNext table."},
    {"notice_date":"2024-06-03","effective_date":"2024-06-17","adds_count":7,"removes_count":7,"row_extraction":"codes_structured_verified","url":"https://www.szse.cn/disclosure/notice/general/t20240531_607513.html","note":"Official 2024 mid-year rebalance; notice dated 2024-05-31."},
    {"notice_date":"2024-12-02","effective_date":"2024-12-16","adds_count":7,"removes_count":7,"row_extraction":"codes_structured_verified","url":"https://www.szse.cn/marketServices/message/index/dynamic/t20241202_610741.html","note":"Official 2024 year-end rebalance."},
    {"notice_date":"2025-11-28","effective_date":"2025-12-15","adds_count":8,"removes_count":8,"row_extraction":"codes_structured_verified","url":"https://www.szse.cn/marketServices/message/index/dynamic/t20251128_617545.html","note":"Official 2025 year-end rebalance."},
    {"notice_date":"2026-11-27","effective_date":"2026-12-14","adds_count":7,"removes_count":7,"row_extraction":"codes_structured_verified","url":"https://www.szse.cn/www/disclosure/notice/t20261127_624123.html","note":"Official 2026 year-end rebalance."}
])
VERIFIED_ADJUSTMENT_EVENTS.sort(key=lambda x: x["notice_date"])

STRUCTURED_CODE_LISTS = {
    "2010-12-13": {
        "adds": ["300102","300105","300110","300111","300113","300115","300118","300119"],
        "removes": ["300013","300023","300061","300063","300069","300084","300085","300097"],
        "mapping_note": "Original CNI notice lists company names; six-digit codes cross-referenced to issuer securities."
    },
    "2011-03-14": {
        "adds": ["300104","300122","300124","300125","300127","300129","300133","300134","300137","300142"],
        "removes": ["300038","300042","300056","300067","300071","300081","300089","300092","300095","300098"]
    },
    "2011-06-20": {
        "adds": ["300143","300144","300146","300150","300152","300154","300156","300157","300169"],
        "removes": ["300019","300031","300040","300062","300065","300066","300075","300076","300086"]
    },
    "2011-09-19": {
        "adds": ["300171","300183","300185","300195","300215"],
        "removes": ["300045","300049","300051","300100","300110"]
    },
    "2011-12-13": {
        "adds": ["300224","300244"],
        "removes": ["300011","300047"]
    },
    "2012-03-12": {
        "adds": ["300148","300172","300197","300251","300257","300267","300273","300274"],
        "removes": ["300016","300018","300025","300032","300035","300044","300083","300154"]
    },
    "2012-06-15": {
        "adds": ["300204","300136","300135"],
        "removes": ["300073","300244","300125"]
    },
    "2012-09-10": {
        "adds": ["300147","300168","300170","300298","300307"],
        "removes": ["300046","300091","300094","300099","300111"]
    },
    "2023-05-29": {
        "adds": ["300633","300666","300803","301095","301155","301207","301236","301268","301269","301308"],
        "removes": ["300035","300457","300482","300618","300725","300741","300747","300821","301047","301219"]
    },
    "2023-11-27": {
        "adds": ["300114","300394","300502","300567","301267","301358"],
        "removes": ["300088","300432","300677","300850","301155","301268"]
    },
    "2024-06-03": {
        "adds": ["300002","300017","300442","300476","300573","300765","301301"],
        "removes": ["300171","300244","300363","300438","300726","300777","301095"]
    },
    "2024-12-02": {
        "adds": ["300024","300339","300346","300627","300677","300735","300761"],
        "removes": ["300296","300357","300568","300682","300769","300861","301207"]
    },
    "2025-06-03": {
        "adds": ["300058","300115","300458","300679","300857","301165","301498","301536"],
        "removes": ["300009","300034","300118","300294","300573","300633","300775","301035"]
    },
    "2025-11-28": {
        "adds": ["300100","300255","300432","300548","300718","300972","301200","301611"],
        "removes": ["300070","300212","300390","300595","300761","300776","301029","301267"]
    },
    "2026-05-29": {
        "adds": ["300390","300475","300620","300672","300757","300953","301217","301377","301526","301550"],
        "removes": ["300100","300142","300146","300529","300558","300601","300676","300679","300735","300957"]
    },
    "2026-11-27": {
        "adds": ["300570","301396","301511","301638","301656","301666","301696"],
        "removes": ["300002","300144","300253","300718","300888","301301","301498"]
    }
}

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
    for event in events:
        code_list = STRUCTURED_CODE_LISTS.get(event["notice_date"])
        if code_list:
            event["adds_codes"] = list(code_list["adds"])
            event["removes_codes"] = list(code_list["removes"])
            event["row_extraction"] = "codes_structured_crossreferenced" if code_list.get("mapping_note") else "codes_structured_verified"
            event["adds_count"] = len(code_list["adds"])
            event["removes_count"] = len(code_list["removes"])
    dated_events = [x for x in events if x["effective_date"]]
    structured_events = [x for x in events if x.get("adds_codes") and x.get("removes_codes")]
    return {
        "version": "1.6.8",
        "status": "early_and_recent_event_deltas_structured_initial_roster_and_full_history_incomplete",
        "index_code": INDEX_CODE,
        "initial_composition": INITIAL_COMPOSITION,
        "rule_history": RULE_HISTORY,
        "rule_frequency_transition_date": "2019-03-01",
        "adjustment_event_count": len(events),
        "events_with_verified_effective_date": len(dated_events),
        "events_with_code_lists_visible_in_source": len([x for x in events if x["row_extraction"] in ("codes_visible_in_source", "codes_structured_verified", "codes_structured_crossreferenced")]),
        "events_with_structured_code_lists": len(structured_events),
        "structured_addition_code_count": sum(len(x["adds_codes"]) for x in structured_events),
        "structured_removal_code_count": sum(len(x["removes_codes"]) for x in structured_events),
        "events_with_partial_or_unextracted_rows": len(events) - len(structured_events),
        "adjustment_events": events,
        "membership_interval_count": 0,
        "point_in_time_membership_coverage": "not_established",
        "breadth_observations": 0,
        "current_constituent_source": CURRENT_CONSTITUENT_SOURCE,
        "blocking_gaps": [
            "The complete 78-stock launch roster is not yet acquired as a verified security-code list.",
            "The event register is still not a complete census of every quarterly event before 2019 and every half-year event after 2019.",
            "Several earlier event notices still have names/counts only; their exact security codes need structured extraction and double-checking.",
            "Historical daily adjusted prices for all included and removed constituents, including delisted securities, are not yet assembled.",
            "No daily breadth values are calculated; current constituents must not be backfilled into earlier periods."
        ],
        "next_required_steps": [
            "Acquire and independently verify the 78-code launch roster.",
            "Complete missing quarterly events through 2018 and semiannual events through 2026.",
            "Extract all additions/removals as six-digit codes and reconcile event counts against official notices.",
            "Replay the roster through every effective date and check the 100-stock count, including temporary ST replacements.",
            "Only after the membership ledger is complete, acquire delisted-inclusive daily prices and calculate point-in-time breadth."
        ],
        "research_only": True,
        "formal_rules_changed": False
    }
