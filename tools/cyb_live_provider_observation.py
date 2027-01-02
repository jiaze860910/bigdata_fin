#!/usr/bin/env python3
"""Read-only, timestamped observation of Tencent and Eastmoney 399006 daily bars."""
from __future__ import annotations
import hashlib, json, random, time, urllib.parse, urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

SYMBOL="sz399006"
CHINA=ZoneInfo("Asia/Shanghai")
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

def now():
    return datetime.now(timezone.utc).isoformat()

def request(url, headers):
    last_error=None
    for attempt in range(5):
        started=now()
        req=urllib.request.Request(url,headers=headers)
        try:
            with urllib.request.urlopen(req,timeout=45) as response:
                body=response.read()
                metadata={k:response.headers.get(k) for k in ("Date","Last-Modified","ETag","Age","Cache-Control")}
                status=response.status
            received=now()
            return body,{"attempt":attempt+1,"request_started_at_utc":started,
                "response_received_at_utc":received,"http_status":status,
                "response_headers":metadata,"body_sha256":hashlib.sha256(body).hexdigest(),
                "body_bytes":len(body)}
        except Exception as exc:
            last_error=exc
            if attempt<4:
                time.sleep(min(2**attempt,16))
    host=urllib.parse.urlsplit(url).netloc
    raise RuntimeError(f"request to {host} failed after 5 attempts: {type(last_error).__name__}: {last_error}")

def tencent():
    params={"_var":"kline_day","param":f"{SYMBOL},day,2010-01-01,2027-12-31,640,day","r":str(random.random())}
    url="https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?"+urllib.parse.urlencode(params)
    body,meta=request(url,{"User-Agent":UA,"Referer":"https://gu.qq.com/"})
    raw=body.decode("utf-8")
    payload_text=raw[raw.find("={")+1:] if "={" in raw else raw
    payload=json.loads(payload_text)
    rows=payload.get("data",{}).get(SYMBOL,{}).get("day") or []
    bars={}
    for row in rows:
        if len(row)>=6:
            bars[row[0]]={"date":row[0],"open":float(row[1]),"close":float(row[2]),
                "high":float(row[3]),"low":float(row[4]),"volume_raw":float(row[5])}
    if len(bars)<250:
        raise RuntimeError("Tencent returned unexpectedly short history")
    return bars,meta

def eastmoney():
    params={"secid":"0.399006","fields1":"f1,f2,f3,f4,f5,f6",
        "fields2":"f51,f52,f53,f54,f55,f56,f57","klt":"101","fqt":"0",
        "beg":"20100101","end":"20271231","lmt":"10000"}
    url="https://push2.eastmoney.com/api/qt/stock/kline/get?"+urllib.parse.urlencode(params)
    body,meta=request(url,{"User-Agent":UA,"Referer":"https://quote.eastmoney.com/",
        "Origin":"https://quote.eastmoney.com","Accept":"application/json,text/plain,*/*",
        "Accept-Language":"zh-CN,zh;q=0.9,en;q=0.8","Accept-Encoding":"identity",
        "Connection":"close"})
    try:
        payload=json.loads(body.decode("utf-8"))
    except Exception as exc:
        sample=body[:500].decode("utf-8",errors="replace")
        raise RuntimeError("Eastmoney response is not valid JSON: "
            +json.dumps({"body_bytes":len(body),"body_sample":sample},ensure_ascii=False)) from exc
    data=payload.get("data")
    rows=(data or {}).get("klines") or []
    bars={}
    malformed_rows=0
    for row in rows:
        f=row.split(",")
        if len(f)>=6:
            try:
                bars[f[0]]={"date":f[0],"open":float(f[1]),"close":float(f[2]),
                    "high":float(f[3]),"low":float(f[4]),"volume_raw":float(f[5])}
            except (TypeError,ValueError):
                malformed_rows+=1
        else:
            malformed_rows+=1
    if len(bars)<250:
        diagnostic={
            "http_status":meta.get("http_status"),
            "response_bytes":meta.get("body_bytes"),
            "top_level_keys":sorted(payload.keys()) if isinstance(payload,dict) else None,
            "provider_rc":payload.get("rc") if isinstance(payload,dict) else None,
            "provider_msg":payload.get("msg") if isinstance(payload,dict) else None,
            "data_type":type(data).__name__ if data is not None else None,
            "data_keys":sorted(data.keys()) if isinstance(data,dict) else None,
            "klines_count":len(rows),
            "valid_bar_count":len(bars),
            "malformed_row_count":malformed_rows,
            "first_raw_row":rows[0][:180] if rows else None,
            "last_raw_row":rows[-1][:180] if rows else None,
            "first_bar_date":min(bars) if bars else None,
            "last_bar_date":max(bars) if bars else None,
            "requested_range":{"beg":"20100101","end":"20271231","lmt":"10000"}
        }
        raise RuntimeError("Eastmoney returned unexpectedly short history: "
            +json.dumps(diagnostic,ensure_ascii=False))
    return bars,meta

def compare(a,b):
    common=sorted(set(a)&set(b))
    recent=common[-30:]
    if not recent:
        raise RuntimeError("No overlapping dates for provider comparison")
    diffs=[abs(a[d]["close"]-b[d]["close"]) for d in recent]
    return {"overlap_total":len(common),"recent_overlap_sessions":len(recent),
        "recent_overlap_start":recent[0],"recent_overlap_end":recent[-1],
        "recent_close_max_abs_diff":max(diffs),"recent_close_tolerance":0.05,
        "recent_close_match":max(diffs)<=0.05,
        "recent_close_pairs":[{"date":d,"tencent_close":a[d]["close"],
                               "eastmoney_close":b[d]["close"]} for d in recent]}

def main():
    observed_at=now()
    results={}
    errors={}
    bars_by_source={}
    for name,fn in (("tencent",tencent),("eastmoney",eastmoney)):
        try:
            bars,meta=fn()
            bars_by_source[name]=bars
            latest=max(bars)
            results[name]={"request":meta,"row_count":len(bars),
                "first_bar_date":min(bars),"latest_bar_date":latest,
                "latest_close":bars[latest]["close"],
                "latest_bar_volume_raw":bars[latest]["volume_raw"]}
        except Exception as exc:
            errors[name]=f"{type(exc).__name__}: {exc}"
    output={"probe_version":"cyb-live-provider-observation-v0.4",
        "probe_observed_at_utc":observed_at,
        "probe_observed_at_china":datetime.now(CHINA).isoformat(),
        "instrument":"创业板指数 399006",
        "mode":"READ_ONLY_NO_LOCAL_FILE_WRITE",
        "providers":results,
        "errors":errors,
        "timestamp_semantics":{
            "response_received_at_utc":"This probe's observation time only.",
            "http_date":"Provider/server response header; not a confirmed market-data publication time.",
            "last_modified":"Recorded only if supplied; not interpreted as bar-level first availability.",
            "first_available_at_utc":"UNKNOWN_NOT_RECORDED unless provider supplies verifiable item-level evidence."
        }}
    if len(bars_by_source)==2:
        output["cross_source_close_check"]=compare(bars_by_source["tencent"],bars_by_source["eastmoney"])
    if errors:
        output["audit_status"]="PARTIAL_PROVIDER_UNAVAILABLE"
    elif not output.get("cross_source_close_check",{}).get("recent_close_match",False):
        output["audit_status"]="FAILED_CROSS_SOURCE_CLOSE_MISMATCH"
    else:
        output["audit_status"]="PASS"
    print(json.dumps(output,ensure_ascii=False,indent=2))
    if output["audit_status"]=="FAILED_CROSS_SOURCE_CLOSE_MISMATCH":
        raise SystemExit(3)

if __name__=="__main__":
    main()
