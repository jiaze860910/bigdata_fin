#!/usr/bin/env python3
"""Descriptive full-cycle statistics and empirical duration frequencies for ChiNext.

This deliberately does not fit a universal indicator model. It summarizes the
three currently mapped peak-to-trough and trough-to-peak historical phases.
All probabilities are empirical frequencies from tiny, overlapping-cycle
samples and are labelled exploratory, not calibrated forecasts.
"""
from __future__ import annotations
import argparse, csv, json, statistics
from datetime import date
from pathlib import Path

CYCLES = [
    ("R0", "2010-12-20", "2012-12-03", "2015-06-01"),
    ("R1", "2015-06-01", "2018-10-15", "2021-08-02"),
    ("R2", "2021-08-02", "2024-01-29", "2026-06-22"),
]
DURATION_THRESHOLDS = (13, 26, 52, 78, 104, 156)
RETURN_THRESHOLDS = (10, 20, 30, 50)

def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def write_csv(path, rows):
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    fields=list(rows[0]) if rows else []
    with p.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)

def _date(s):
    return date.fromisoformat(s)

def build_phase_rows(weekly, cycles=CYCLES):
    if not weekly: raise ValueError("weekly data is empty")
    dates=[r["period"] for r in weekly]
    if dates != sorted(dates) or len(dates)!=len(set(dates)):
        raise ValueError("weekly dates must be unique and ascending")
    by_date={r["period"]:r for r in weekly}
    out=[]
    for cid,top,bottom,next_top in cycles:
        for kind,start,end in (("BEAR",top,bottom),("BULL",bottom,next_top)):
            if start not in by_date or end not in by_date:
                raise ValueError(f"{cid} {kind} anchor missing from weekly data: {start} / {end}")
            i,j=dates.index(start),dates.index(end)
            if j<=i: raise ValueError(f"{cid} {kind} phase has invalid date order")
            segment=weekly[i:j+1]
            p0=float(by_date[start]["close"]); p1=float(by_date[end]["close"])
            highs=[float(r["high"]) for r in segment]
            lows=[float(r["low"]) for r in segment]
            peak=p0; max_dd=0.0
            for r in segment:
                hi=float(r["high"]); lo=float(r["low"])
                peak=max(peak,hi)
                if peak: max_dd=min(max_dd,(lo/peak-1)*100)
            if kind=="BEAR":
                excursion=(min(lows)/p0-1)*100
                favorable=(max(highs)/p0-1)*100
            else:
                excursion=(max(highs)/p0-1)*100
                favorable=(min(lows)/p0-1)*100
            out.append({
                "cycle_id":cid,"phase":kind,"start_date":start,"end_date":end,
                "duration_weeks":j-i,"start_close":f"{p0:.6f}","end_close":f"{p1:.6f}",
                "phase_close_return_pct":f"{(p1/p0-1)*100:.4f}",
                "phase_extreme_pct":f"{excursion:.4f}",
                "opposite_excursion_pct":f"{favorable:.4f}",
                "max_peak_to_trough_drawdown_pct":f"{max_dd:.4f}",
                "weekly_observations":len(segment),
                "cycle_boundaries_shared":True,
                "sample_independence":"NOT_INDEPENDENT_ADJACENT_CYCLES"
            })
    return out

def _stats(values):
    vals=[float(x) for x in values]
    return {"n":len(vals),"mean":round(statistics.mean(vals),4),
            "median":round(statistics.median(vals),4),
            "min":round(min(vals),4),"max":round(max(vals),4)}

def summarize(phase_rows, current_phase=None, elapsed_weeks=None):
    result={"status":"EXPLORATORY_HISTORICAL_CYCLE_FREQUENCIES",
      "method":"Descriptive statistics of completed full bull/bear phases; no universal indicator fitting.",
      "phase_sample_counts":{},"phase_statistics":{},"empirical_duration_frequencies":{},
      "conditional_duration_frequencies":{},"empirical_extreme_frequencies":{},
      "limitations":[
        "Only three mapped bear phases and three mapped bull phases are available.",
        "Adjacent peak-to-peak cycles share turning-point boundaries and are not independent.",
        "Empirical frequencies are descriptive small-sample proportions, not calibrated probabilities or guarantees.",
        "The historical phase boundaries are retrospective anchors; they are not live signals.",
        "No single indicator set is assumed to explain every cycle."
      ],
      "probabilities_calibrated":False,"universal_indicator_model_fitted":False}
    for phase in ("BEAR","BULL"):
        rows=[r for r in phase_rows if r["phase"]==phase]
        durations=[int(r["duration_weeks"]) for r in rows]
        extremes=[float(r["phase_extreme_pct"]) for r in rows]
        returns=[float(r["phase_close_return_pct"]) for r in rows]
        result["phase_sample_counts"][phase]=len(rows)
        if not rows:
            result["phase_statistics"][phase]={"duration_weeks":None,"close_return_pct":None,
              "phase_extreme_pct":None,"average_duration_months":None}
            result["empirical_duration_frequencies"][phase]={}
            result["empirical_extreme_frequencies"][phase]={}
            continue
        result["phase_statistics"][phase]={
          "duration_weeks":_stats(durations),"close_return_pct":_stats(returns),
          "phase_extreme_pct":_stats(extremes),
          "average_duration_months":round(statistics.mean(durations)*7/30.4375,2)}
        result["empirical_duration_frequencies"][phase]={
          str(t):{"count":sum(d>=t for d in durations),"n":len(durations),
                  "frequency_pct":round(sum(d>=t for d in durations)/len(durations)*100,1)}
          for t in DURATION_THRESHOLDS}
        # For bear phases, extreme is a negative drawdown; for bull phases, positive rise.
        result["empirical_extreme_frequencies"][phase]={
          str(t):{"count":sum((abs(x)>=t if phase=="BEAR" else x>=t) for x in extremes),
                  "n":len(extremes),
                  "frequency_pct":round(sum((abs(x)>=t if phase=="BEAR" else x>=t) for x in extremes)/len(extremes)*100,1)}
          for t in RETURN_THRESHOLDS}
        if current_phase==phase and elapsed_weeks is not None:
            surviving=[d for d in durations if d>=elapsed_weeks]
            result["conditional_duration_frequencies"][phase]={
              "elapsed_weeks":elapsed_weeks,"historical_phases_reaching_elapsed":len(surviving),
              "n_total":len(durations),
              "additional_weeks":{
                str(h):{"count":sum(d>=elapsed_weeks+h for d in surviving),
                        "n":len(surviving),
                        "frequency_pct":round(sum(d>=elapsed_weeks+h for d in surviving)/len(surviving)*100,1) if surviving else None}
                for h in (4,13,26,52)},
              "interpretation":"Among historical phases that had already lasted this long, fraction lasting at least another horizon; tiny descriptive sample only."}
    return result

def make_report(summary, phase_rows, output_path):
    lines=["# 创业板399006：完整牛熊周期统计与经验频率 V0.1","",
      "## 口径","",
      "只统计已标定的三轮完整熊段与三轮完整牛段；不训练统一指标模型，不要求不同周期由同一组指标解释。",
      "平均值、中位数、区间和经验频率均为小样本描述统计，不等于可靠的未来预测概率。相邻周期共享顶部边界，样本并非独立。","",
      "## 历史阶段明细","",
      "| 周期 | 阶段 | 起止 | 周数 | 收盘涨跌幅 | 阶段极值幅度 | 阶段内最大回撤 |",
      "|---|---|---|---:|---:|---:|---:|"]
    for r in phase_rows:
        lines.append(f"| {r['cycle_id']} | {r['phase']} | {r['start_date']} → {r['end_date']} | {r['duration_weeks']} | {r['phase_close_return_pct']}% | {r['phase_extreme_pct']}% | {r['max_peak_to_trough_drawdown_pct']}% |")
    for phase in ("BEAR","BULL"):
        s=summary["phase_statistics"][phase]
        lines += ["",f"## {phase}阶段统计","",
          f"- 样本数：{summary['phase_sample_counts'][phase]}",
          f"- 持续时间：平均 {s['duration_weeks']['mean']} 周，中位数 {s['duration_weeks']['median']} 周，范围 {s['duration_weeks']['min']}–{s['duration_weeks']['max']} 周",
          f"- 收盘涨跌幅：平均 {s['close_return_pct']['mean']}%，中位数 {s['close_return_pct']['median']}%",
          f"- 阶段极值幅度：平均 {s['phase_extreme_pct']['mean']}%，中位数 {s['phase_extreme_pct']['median']}%",
          "", "### 历史持续时间经验频率","",
          "| 持续至少 | 历史次数 | 经验频率 |","|---:|---:|---:|"]
        for t,v in summary["empirical_duration_frequencies"][phase].items():
            lines.append(f"| {t}周 | {v['count']}/{v['n']} | {v['frequency_pct']}% |")
        lines += ["","### 行情幅度经验频率","","| 阈值 | 历史次数 | 经验频率 |","|---:|---:|---:|"]
        for t,v in summary["empirical_extreme_frequencies"][phase].items():
            lines.append(f"| {t}% | {v['count']}/{v['n']} | {v['frequency_pct']}% |")
    lines += ["","## 限制",""]+["- "+x for x in summary["limitations"]]
    Path(output_path).parent.mkdir(parents=True,exist_ok=True)
    Path(output_path).write_text("\n".join(lines)+"\n",encoding="utf-8")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--weekly",required=True);p.add_argument("--out-csv",required=True)
    p.add_argument("--out-json",required=True);p.add_argument("--out-report",required=True)
    p.add_argument("--current-phase",choices=("BEAR","BULL"));p.add_argument("--elapsed-weeks",type=int)
    a=p.parse_args()
    rows=build_phase_rows(read_csv(a.weekly))
    summary=summarize(rows,a.current_phase,a.elapsed_weeks)
    write_csv(a.out_csv,rows)
    Path(a.out_json).parent.mkdir(parents=True,exist_ok=True)
    Path(a.out_json).write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    make_report(summary,rows,a.out_report)
    print(json.dumps({"status":summary["status"],"phase_sample_counts":summary["phase_sample_counts"],
      "phase_statistics":summary["phase_statistics"],"empirical_duration_frequencies":summary["empirical_duration_frequencies"],
      "probabilities_calibrated":False},ensure_ascii=False))
if __name__=="__main__":main()
