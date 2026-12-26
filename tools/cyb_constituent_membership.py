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
    {"notice_date":"2013-03-18","effective_date":"2013-04-01","adds_count":7,"removes_count":7,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20130318_501084.html","note":"April 2013 first trading day."},
    {"notice_date":"2013-06-17","effective_date":"2013-07-01","adds_count":8,"removes_count":8,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20130617_501105.html","note":"July 2013 first trading day."},
    {"notice_date":"2013-12-09","effective_date":"2014-01-02","adds_count":7,"removes_count":7,"row_extraction":"codes_visible_in_source","url":"https://www.cnindex.com.cn/zh_information/notices_news/2013/201312/P020191213350266428651.pdf","note":"Official CNI PDF page 2 lists all seven additions and removals; January 2014 first trading day."},
    {"notice_date":"2013-09-16","effective_date":"2013-10-08","adds_count":9,"removes_count":9,"row_extraction":"names_only","url":"https://www.cnindex.com.cn/zh_information/notices_news/2013/201309/P020191213350287404678.pdf","note":"October 2013 first trading day."},
    {"notice_date":"2014-06-16","effective_date":"2014-07-01","adds_count":6,"removes_count":6,"row_extraction":"names_only","url":"https://www.cnindex.com.cn/zh_information/notices_news/2014/201406/P020191213350058632525.pdf","note":"July 2014 first trading day."},
    {"notice_date":"2014-09-15","effective_date":"2014-10-08","adds_count":6,"removes_count":6,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20140915_501282.html","note":"Exact effective date and six additions/removals."},
    {"notice_date":"2014-12-15","effective_date":"2015-01-05","adds_count":5,"removes_count":5,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20141215_501336.html","note":"January 2015 first trading day."},
    {"notice_date":"2015-03-09","effective_date":"2015-04-01","adds_count":6,"removes_count":6,"row_extraction":"names_only","url":"https://www.szse.cn/aboutus/trends/news/t20150309_518577.html","note":"April 2015 first trading day."},
    {"notice_date":"2015-06-08","effective_date":"2015-07-01","adds_count":7,"removes_count":7,"row_extraction":"names_only","url":"https://www.szse.cn/aboutus/trends/news/t20150608_518616.html","note":"July 2015 first trading day."},
    {"notice_date":"2015-09-14","effective_date":"2015-10-08","adds_count":8,"removes_count":8,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20150914_501547.html","note":"October 2015 first trading day."},
    {"notice_date":"2016-06-20","effective_date":"2016-07-01","adds_count":7,"removes_count":7,"row_extraction":"codes_visible_in_source","url":"https://www.cnindex.com.cn/zh_information/notices_news/2016/201606/P020191213349483925332.pdf","note":"Official CNI PDF page 4 contains the full ChiNext additions and removals table."},

    {"notice_date":"2017-03-13","effective_date":"2017-04-05","adds_count":6,"removes_count":6,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/t20170313_501964.html","note":"April 2017 first trading day."},
    {"notice_date":"2017-09-11","effective_date":"2017-10-09","adds_count":5,"removes_count":5,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20170911_502151.html","note":"October 2017 first trading day."},
    {"notice_date":"2018-06-11","effective_date":"2018-07-02","adds_count":5,"removes_count":5,"row_extraction":"names_only","url":"https://www.szse.cn/aboutus/trends/news/t20180611_539240.html","note":"July 2018 first trading day."},
    {"notice_date":"2018-09-10","effective_date":"2018-10-08","adds_count":7,"removes_count":7,"row_extraction":"codes_visible_in_source","url":"https://www.szse.cn/disclosure/notice/general/t20180910_554739.html","note":"October 2018 first trading day; seven additions and removals from official table."},
    {"notice_date":"2018-12-10","effective_date":"2019-01-02","adds_count":5,"removes_count":5,"row_extraction":"names_only","url":"https://www.szse.cn/aboutus/trends/news/t20181210_563456.html","note":"January 2019 first trading day, under old schedule."},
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
    {"notice_date":"2025-06-03","effective_date":"2025-06-16","adds_count":None,"removes_count":None,"row_extraction":"full_list_not_yet_extracted","url":"https://investor.szse.cn/disclosure/notice/general/t20250603_613877.html","note":"Official notice located; effective date to verify."},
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
    },
    "2013-03-18": {"adds": ["300128","300181","300189","300212","300238","300239","300355"], "removes": ["300007","300008","300010","300029","300050","300134","300150"], "source_url": "https://www.szse.cn/disclosure/notice/general/t20130318_501084.html"},
    "2013-06-17": {"adds": ["300016","300044","300045","300103","300110","300175","300198","300291"], "removes": ["300036","300043","300053","300087","300093","300129","300148","300195"], "source_url": "https://www.szse.cn/disclosure/notice/general/t20130617_501105.html"},
    "2013-12-09": {
        "adds": ["300056","300075","300148","300205","300244","300253","300336"],
        "removes": ["300021","300102","300103","300136","300175","300181","300267"],
        "source_url": "https://www.cnindex.com.cn/zh_information/notices_news/2013/201312/P020191213350266428651.pdf",
        "source_note": "Official CNI PDF page 2 displays the complete seven-in/seven-out ChiNext table."
    },
    "2015-03-09": {
        "adds": ["300010","300033","300085","300178","300271","300386"],
        "removes": ["300128","300187","300215","300245","300303","300307"],
        "mapping_note": "Codes cross-referenced from the official six-in/six-out notice names against contemporaneous securities records; the exchange news page itself gives names and counts, not the full code table.",
        "source_url": "https://www.szse.cn/aboutus/trends/news/t20150309_518577.html"
    },
    "2015-06-08": {
        "adds": ["300009","300045","300065","300129","300181","300298","300336"],
        "removes": ["300032","300156","300166","300324","300367","300408","300433"],
        "mapping_note": "Codes cross-referenced from the official seven-in/seven-out notice and contemporaneous rebalance name lists; exchange news confirms event and count.",
        "source_url": "https://www.szse.cn/aboutus/trends/news/t20150608_518616.html"
    },
    "2016-06-20": {
        "adds": ["300009","300014","300098","300152","300205","300364","300496"],
        "removes": ["300004","300012","300039","300266","300359","300276","300413"],
        "source_url": "https://www.cnindex.com.cn/zh_information/notices_news/2016/201606/P020191213349483925332.pdf",
        "source_note": "Official CNI PDF page 4 contains the complete ChiNext additions and removals table."
    },
    "2014-06-16": {
        "adds": ["300181","300203","300223","300267","300297","300307"],
        "removes": ["300048","300110","300119","300135","300172","300229"],
        "source_url": "https://www.cnindex.com.cn/zh_information/notices_news/2014/201406/P020191213350007763444.pdf",
        "source_note": "Official CNI PDF page 2 contains the complete six-in/six-out ChiNext table."
    },
    "2014-09-15": {"adds": ["300047","300065","300129","300245","300352","300363"], "removes": ["300057","300105","300152","300185","300204","300262"], "source_url": "https://www.szse.cn/disclosure/notice/general/t20140915_501282.html"},
    "2014-12-15": {"adds": ["300011","300134","300216","300287","300288"], "removes": ["300032","300044","300083","300223","300297"], "source_url": "https://www.szse.cn/disclosure/notice/general/t20141215_501336.html"},
    "2015-09-14": {"adds": ["300053","300111","300136","300152","300229","300369","300413","300431"], "removes": ["300037","300047","300056","300071","300118","300148","300197","300355"], "source_url": "https://www.szse.cn/disclosure/notice/general/t20150914_501547.html"},
    "2017-03-13": {"adds": ["300145","300197","300317","300376","300450","300459"], "removes": ["300032","300036","300131","300178","300188","300228"], "source_url": "https://www.szse.cn/disclosure/notice/t20170313_501964.html"},
    "2017-09-11": {"adds": ["300075","300284","300316","300323","300463"], "removes": ["300267","300292","300359","300369","300376"], "source_url": "https://www.szse.cn/disclosure/notice/general/t20170911_502151.html"},
    "2018-06-11": {
        "adds": ["300101","300188","300226","300373","300601"],
        "removes": ["300077","300118","300148","300257","300284"],
        "source_url": "https://www.cnindex.com.cn/zh_information/notices_news/2018/201806/P020191213349076967262.pdf",
        "source_note": "Official CNI PDF contains the complete five-in/five-out ChiNext table."
    },
    "2018-09-10": {"adds": ["300036","300476","300616","300634","300666","300741","300750"], "removes": ["300020","300090","300116","300310","300317","300458","300679"], "source_url": "https://www.szse.cn/disclosure/notice/general/t20180910_554739.html"},
    "2018-12-10": {"adds": ["300012","300454","300529","300747","300760"], "removes": ["300083","300085","300134","300364","300431"], "source_url": "https://www.szse.cn/disclosure/notice/t20181210_563449.html"},
}

# Reconstructed launch roster: the 78 shares already in the SZSE Composite
# on 2010-06-01. Code 300060's IPO approval was revoked before listing.
INITIAL_CODES = (
    [f"300{i:03d}" for i in range(1, 60)]
    + [f"300{i:03d}" for i in range(61, 80)]
)
INITIAL_COMPOSITION = {
    "effective_date": "2010-06-01",
    "constituent_count": 78,
    "codes_extracted": len(INITIAL_CODES),
    "codes": INITIAL_CODES,
    "roster_status": "reconstructed_crosschecked_not_original_exchange_attachment",
    "source": "SZSE/CNI index methodology and SZSE 2010 Fact Book listing register",
    "url": "https://www.szse.cn/disclosure/notice/general/t20100531_500454.html",
    "methodology_detail_url": "https://download.hlzq.com/upload/20120326/201203261332730811811.pdf",
    "listing_register_url": "https://docs.static.szse.cn/www/market/periodical/year/W020250610540370958293.pdf",
    "cancelled_ipo_url": "https://www.csrc.gov.cn/csrc/c105890/c1015093/content.shtml",
    "note": "78-code roster reconstructed as 300001-300059 plus 300061-300079. 300060 (Suzhou Goldengreen) had its IPO approval revoked before listing. 300081-300088 had listed shortly before launch but had not yet reached the 11th trading day for inclusion in the SZSE Composite; they are therefore recorded as post-launch automatic additions, not launch constituents."
}

# Automatic additions before the 100-stock cap. Dates are the 11th A-share
# trading day counting the listing day as day 1; the 2010-08-20 cohort closes
# the count at 100. Listing dates are supported by the SZSE Fact Book,
# issuer listing notices, or the SZSE 2010 chronology.
AUTO_INCLUSION_GROUPS = [
    {"listing_date":"2010-05-20","effective_date":"2010-06-03","codes":["300081","300082","300083","300084"],"count_after_inclusion":82,"source_url":"https://docs.static.szse.cn/www/market/periodical/year/W020250610540370958293.pdf"},
    {"listing_date":"2010-05-26","effective_date":"2010-06-09","codes":["300085","300086","300087","300088"],"count_after_inclusion":86,"source_url":"https://docs.static.szse.cn/www/market/periodical/year/W020250610540370958293.pdf"},
    {"listing_date":"2010-06-25","effective_date":"2010-07-09","codes":["300080","300089","300090","300091"],"count_after_inclusion":90,"source_url":"https://docs.static.szse.cn/www/market/periodical/year/W020250610540370958293.pdf"},
    {"listing_date":"2010-07-08","effective_date":"2010-07-22","codes":["300092","300093","300094"],"count_after_inclusion":93,"source_url":"https://docs.static.szse.cn/www/market/periodical/year/W020250610540370958293.pdf"},
    {"listing_date":"2010-07-28","effective_date":"2010-08-11","codes":["300095","300096","300097","300098"],"count_after_inclusion":97,"source_url":"https://static.cninfo.com.cn/finalpage/2010-07-27/58220955.PDF"},
    {"listing_date":"2010-08-06","effective_date":"2010-08-20","codes":["300099","300100","300101"],"count_after_inclusion":100,"source_url":"https://www.szse.cn/aboutus/sse/events/t20110119_497844.html"}
]

AUTO_ADDITION_NAMES = {
    "300080":"新大新材","300081":"恒信移动","300082":"奥克股份","300083":"劲胜股份",
    "300084":"海默科技","300085":"银之杰","300086":"康芝药业","300087":"荃银高科",
    "300088":"长信科技","300089":"长城集团","300090":"盛运股份","300091":"金通灵",
    "300092":"科新机电","300093":"金刚玻璃","300094":"国联水产","300095":"华伍股份",
    "300096":"易联众","300097":"智云股份","300098":"高新兴","300099":"尤洛卡",
    "300100":"双林股份","300101":"国腾电子"
}
AUTO_ADDITIONS = [
    {
        "code": code,
        "name": AUTO_ADDITION_NAMES[code],
        "listing_date": group["listing_date"],
        "effective_date": group["effective_date"],
        "trading_day_number": 11,
        "source_url": group["source_url"]
    }
    for group in AUTO_INCLUSION_GROUPS
    for code in group["codes"]
]

EFFECTIVE_DATE_BASIS = {
    "2013-03-18": "official_first_trading_day_plus_exchange_calendar",
    "2013-06-17": "official_first_trading_day_plus_exchange_calendar",
    "2013-09-16": "official_first_trading_day_plus_exchange_calendar",
    "2014-06-16": "official_first_trading_day_plus_exchange_calendar",
    "2014-12-15": "official_first_trading_day_plus_exchange_calendar",
    "2015-03-09": "official_first_trading_day_plus_exchange_calendar",
    "2015-06-08": "official_first_trading_day_plus_exchange_calendar",
    "2015-09-14": "official_first_trading_day_plus_exchange_calendar",
    "2016-06-20": "official_first_trading_day_plus_exchange_calendar",
    "2017-03-13": "official_first_trading_day_plus_exchange_calendar",
    "2017-09-11": "official_first_trading_day_plus_exchange_calendar",
    "2018-06-11": "official_first_trading_day_plus_exchange_calendar",
    "2018-12-10": "official_first_trading_day_plus_exchange_calendar",
    "2025-06-03": "semiannual_schedule_plus_exchange_calendar"
}


CURRENT_CONSTITUENT_SOURCE = {
    "source": "Sina current constituent list with inclusion dates",
    "url": "https://vip.stock.finance.sina.com.cn/corp/go.php/vII_NewestComponent/indexid/399006.phtml",
    "limitation": "Survivors only; inclusion dates do not supply historical exit dates or delisted constituents."
}


def _build_partial_membership_intervals(events):
    """Replay the fully structured launch and quarterly events through 2012-10-07."""
    active = set(INITIAL_CODES)
    starts = {code: "2010-06-01" for code in INITIAL_CODES}
    for item in sorted(AUTO_ADDITIONS, key=lambda x: (x["effective_date"], x["code"])):
        code = item["code"]
        if code in active:
            raise ValueError(f"automatic addition already active: {code}")
        active.add(code)
        starts[code] = item["effective_date"]
    if len(active) != 100:
        raise ValueError(f"launch-to-cap reconciliation failed: {len(active)}")

    intervals = []
    replayed = []
    coverage_end_exclusive = "2012-10-08"
    replay_end = "2012-07-02"
    for event in sorted(events, key=lambda x: (x["effective_date"] or "9999-99-99", x["notice_date"])):
        effective = event["effective_date"]
        if not effective or effective > replay_end:
            continue
        code_list = STRUCTURED_CODE_LISTS.get(event["notice_date"])
        if not code_list:
            raise ValueError(f"missing structured code list for {event['notice_date']}")
        for code in code_list["removes"]:
            if code not in active:
                raise ValueError(f"removal not active at {effective}: {code}")
            intervals.append({
                "code": code,
                "start_date": starts.pop(code),
                "end_date_exclusive": effective
            })
            active.remove(code)
        for code in code_list["adds"]:
            if code in active:
                raise ValueError(f"addition already active at {effective}: {code}")
            active.add(code)
            starts[code] = effective
        if len(active) != 100:
            raise ValueError(f"100-stock cap broken after {effective}: {len(active)}")
        replayed.append({
            "notice_date": event["notice_date"],
            "effective_date": effective,
            "adds_count": len(code_list["adds"]),
            "removes_count": len(code_list["removes"]),
            "active_count_after": len(active)
        })

    for code in sorted(active):
        intervals.append({
            "code": code,
            "start_date": starts[code],
            "end_date_exclusive": coverage_end_exclusive
        })
    return intervals, replayed


def build_constituent_membership_audit():
    events = sorted(VERIFIED_ADJUSTMENT_EVENTS, key=lambda x: x["notice_date"])
    for event in events:
        code_list = STRUCTURED_CODE_LISTS.get(event["notice_date"])
        if code_list:
            event["adds_codes"] = list(code_list["adds"])
            event["code_list_source_url"] = code_list.get("source_url", event["url"])
            event["removes_codes"] = list(code_list["removes"])
            event["row_extraction"] = "codes_structured_crossreferenced" if code_list.get("mapping_note") else "codes_structured_verified"
            event["adds_count"] = len(code_list["adds"])
            event["removes_count"] = len(code_list["removes"])
    for event in events:
        if event["notice_date"] in EFFECTIVE_DATE_BASIS:
            event["effective_date_basis"] = EFFECTIVE_DATE_BASIS[event["notice_date"]]
        elif event["effective_date"]:
            event["effective_date_basis"] = "explicit_in_official_notice_or_verified_source"
    dated_events = [x for x in events if x["effective_date"]]
    structured_events = [x for x in events if x.get("adds_codes") and x.get("removes_codes")]
    intervals, replayed = _build_partial_membership_intervals(events)
    return {
        "version": "1.7.3",
        "event_register_expansion": {
            "newly_structured_notice_dates": ["2013-03-18","2013-06-17","2013-12-09","2014-06-16","2014-09-15","2014-12-15","2015-03-09","2015-06-08","2015-09-14","2016-06-20","2017-03-13","2017-09-11","2018-06-11","2018-09-10","2018-12-10"],
            "newly_structured_event_count": 15,
            "newly_structured_addition_codes": 95,
            "newly_structured_removal_codes": 95,
            "date_basis_note": "Some effective dates are calculated from the official first-trading-day rule and the exchange calendar; they are explicitly labelled rather than represented as dates printed verbatim in each notice."
        },
        "status": "expanded_official_code_lists_through_2018_partial_membership_coverage_unchanged",
        "index_code": INDEX_CODE,
        "initial_composition": INITIAL_COMPOSITION,
        "automatic_addition_count": len(AUTO_ADDITIONS),
        "automatic_additions": AUTO_ADDITIONS,
        "automatic_inclusion_groups": AUTO_INCLUSION_GROUPS,
        "launch_to_cap_reconciliation": {
            "initial_constituents": len(INITIAL_CODES),
            "automatic_additions": len(AUTO_ADDITIONS),
            "total_at_lock": len(INITIAL_CODES) + len(AUTO_ADDITIONS),
            "lock_date": "2010-08-20",
            "last_automatic_additions": ["300099","300100","300101"],
            "status": "reconciled_to_100"
        },
        "membership_replay": {
            "coverage_start": "2010-06-01",
            "coverage_end_inclusive": "2012-10-07",
            "coverage_end_exclusive": "2012-10-08",
            "quarterly_events_replayed": len(replayed),
            "last_replayed_effective_date": replayed[-1]["effective_date"] if replayed else None,
            "active_constituents_at_coverage_end": len(set(x["code"] for x in intervals if x["start_date"] <= "2012-10-07" < x["end_date_exclusive"])),
            "boundary_event_not_extended": "2012-10-08"
        },
        "replayed_adjustment_events": replayed,
        "membership_interval_count": len(intervals),
        "membership_intervals": intervals,
        "point_in_time_membership_coverage": "partial_verified_2010-06-01_to_2012-10-07",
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
        "breadth_observations": 0,
        "current_constituent_source": CURRENT_CONSTITUENT_SOURCE,
        "blocking_gaps": [
            "The point-in-time membership ledger remains reconstructed only through 2012-10-07; the event register has expanded, but intervening quarterly/half-yearly events remain missing, so no later continuous membership replay is valid.",
            "The event register is not yet a complete census of every quarterly event before 2019 and every half-year event after 2019.",
            "Several event notices still have names/counts only; exact security codes and effective dates need structured extraction and double-checking.",
            "Historical daily adjusted prices for all included and removed constituents, including delisted securities, are not yet assembled.",
            "No daily breadth values are calculated; current constituents must not be backfilled into earlier periods."
        ],
        "next_required_steps": [
            "Complete the missing adjustment notices and code lists from 2012-10-08 onward, then extend the interval replay.",
            "Reconcile every effective date and every 100-stock snapshot against the official index notices.",
            "Acquire delisted-inclusive historical daily prices for the verified membership intervals.",
            "Only after price and membership coverage are aligned, calculate point-in-time market breadth."
        ],
        "research_only": True,
        "formal_rules_changed": False
    }
