#!/usr/bin/env python3
"""Fail-closed provenance and incremental snapshot audit for ChiNext weekly datasets.

No vendor publication/first-seen timestamp is inferred. Computation time is recorded
separately from market-period dates and first availability.
"""
from __future__ import annotations
import hashlib, json, os
from datetime import datetime, timezone
from collections import Counter

RULE_VERSION = "cyb-availability-audit-v0.3"

def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()

def date_axis(rows, key):
    if not rows:
        raise ValueError("empty dataset")
    dates=[r[key] for r in rows]
    if dates != sorted(dates) or len(dates) != len(set(dates)):
        raise ValueError("date axis duplicate or unordered")
    return dates

def build_stage_manifest(stage_name, rows, date_key, computed_at_utc=None,
                         source_hash="", code_version=None, rule_version=RULE_VERSION):
    dates=date_axis(rows,date_key)
    computed_at_utc=computed_at_utc or datetime.now(timezone.utc).isoformat()
    return {
      "stage":stage_name,
      "row_count":len(rows),
      "date_key":date_key,
      "period_start":dates[0],
      "period_end":dates[-1],
      "computed_at_utc":computed_at_utc,
      "first_available_at_utc":"",
      "availability_status":"UNKNOWN_NOT_RECORDED",
      "source_snapshot_sha256":source_hash,
      "code_version":code_version or os.environ.get("GITHUB_SHA","UNKNOWN_NOT_RECORDED"),
      "rule_version":rule_version,
    }

def decorate_records(rows, date_key, computed_at_utc, source_hash="",
                     code_version=None, rule_version=RULE_VERSION):
    out=[]
    for row in rows:
        item=dict(row)
        item["period_date"]=row[date_key]
        item["computed_at_utc"]=computed_at_utc
        item["first_available_at_utc"]=""
        item["availability_status"]="UNKNOWN_NOT_RECORDED"
        item["source_snapshot_sha256"]=source_hash
        item["code_version"]=code_version or os.environ.get("GITHUB_SHA","UNKNOWN_NOT_RECORDED")
        item["rule_version"]=rule_version
        out.append(item)
    return out

def _canonical_row(row):
    out={}
    for key,value in row.items():
        if isinstance(value,str):
            try:
                number=float(value)
                out[key]=number
            except ValueError:
                out[key]=value
        else:
            out[key]=value
    return out

def compare_snapshots(previous, current, date_key):
    """Classify overlap revisions, append-only growth, and gaps without guessing holidays."""
    old_dates=date_axis(previous,date_key)
    new_dates=date_axis(current,date_key)
    old={r[date_key]:r for r in previous}
    new={r[date_key]:r for r in current}
    overlap=sorted(set(old)&set(new))
    revised=[d for d in overlap if _canonical_row(old[d])!=_canonical_row(new[d])]
    appended=sorted(set(new)-set(old))
    removed=sorted(set(old)-set(new))
    if revised or removed:
        status="REVISED_OR_REMOVED"
    elif appended:
        status="APPENDED"
    else:
        status="UNCHANGED"
    # Calendar gaps are flagged, not automatically treated as missing trading weeks:
    # exchange holidays and suspensions require a verified trading calendar.
    gaps=[]
    for left,right in zip(new_dates,new_dates[1:]):
        try:
            from datetime import date
            delta=(date.fromisoformat(right)-date.fromisoformat(left)).days
            if delta>7:gaps.append({"after":left,"before":right,"calendar_gap_days":delta})
        except ValueError:
            raise ValueError("date axis contains invalid ISO date")
    return {"status":status,"appended_dates":appended,"revised_dates":revised,
            "removed_dates":removed,"calendar_gaps_requiring_calendar_review":gaps,
            "first_new_date":appended[0] if appended else "",
            "last_new_date":appended[-1] if appended else ""}

def assert_no_unverified_partial_week(daily_rows, expected_week_end=None):
    """Only accept a trailing week as complete with an explicit verified week-end date.

    If expected_week_end is absent, a Friday observation is the conservative fallback.
    Holiday-shortened weeks must supply an independently verified expected_week_end.
    """
    if not daily_rows:
        raise ValueError("missing daily input")
    from datetime import date
    last=date.fromisoformat(daily_rows[-1]["date"])
    expected=date.fromisoformat(expected_week_end) if expected_week_end else None
    if expected is not None:
        if last < expected:
            raise ValueError("trailing week incomplete")
        if last > expected:
            raise ValueError("daily data extends beyond declared week end")
    elif last.weekday()!=4:
        raise ValueError("trailing week completion unverified; expected Friday or verified calendar")
    return True

def audit_bundle(daily, stages, daily_hash, computed_at_utc=None, code_version=None):
    computed_at_utc=computed_at_utc or datetime.now(timezone.utc).isoformat()
    manifests=[]
    for name,rows,key in stages:
        manifests.append(build_stage_manifest(name,rows,key,computed_at_utc,
                         daily_hash,code_version))
    return {"audit_version":RULE_VERSION,"computed_at_utc":computed_at_utc,
            "daily_source_rows":len(daily),"daily_source_start":daily[0]["date"],
            "daily_source_end":daily[-1]["date"],"daily_source_sha256":daily_hash,
            "code_version":code_version or os.environ.get("GITHUB_SHA","UNKNOWN_NOT_RECORDED"),
            "stages":manifests,
            "first_available_at_policy":"NEVER_INFERRED; UNKNOWN_NOT_RECORDED unless source evidence is supplied"}

if __name__=="__main__":
    raise SystemExit("Import this audit module from the isolated generation pipeline.")
