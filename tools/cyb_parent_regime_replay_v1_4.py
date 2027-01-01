#!/usr/bin/env python3
"""Refresh a causal parent-regime replay and audit 45 candidate-state coverage.

The replay is deliberately parent-regime-only. It does not assign one of the 45
fine-grained states from a proxy rule, and it does not publish probabilities.
"""
from __future__ import annotations
import argparse,csv,json
from collections import Counter,defaultdict
from pathlib import Path

def read_csv(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def write_csv(path,rows,fields=None):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if fields is None: fields=list(rows[0]) if rows else []
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore")
        w.writeheader();w.writerows(rows)

def fnum(row,key):
    v=row.get(key,"")
    return None if v in ("",None,"NaN","nan") else float(v)

def replay_parent_regime(weekly,features,confirm_weeks=3):
    if len(weekly)!=len(features) or [x["period"] for x in weekly]!=[x["date"] for x in features]:
        raise ValueError("weekly and feature date axes are not exactly aligned")
    if len(weekly)<205: raise ValueError("insufficient history for 104-week drawdown and EMA200 context")
    out=[];regime="UNCONFIRMED";episode=0;episode_start=None;episode_duration=0
    candidate=None;streak=0;state_duration=0;previous_regime=None
    closes=[float(x["close"]) for x in weekly]
    for i,(bar,ft) in enumerate(zip(weekly,features)):
        close=closes[i]
        ema40=fnum(ft,"ema40");ema120=fnum(ft,"ema120");ema200=fnum(ft,"ema200")
        s40=fnum(ft,"ema40_slope_8w");s60=fnum(ft,"ema60_slope_13w")
        if None in (ema40,ema120,ema200,s40,s60):
            cand="INSUFFICIENT_DATA"
        elif regime=="BULL_REGIME" and close<ema40 and s40<0:
            cand="TOP_TRANSITION"
        elif close>ema120 and (s40>=0 or s60>=0):
            cand="BULL_REGIME"
        elif close<ema120 and s40<0 and s60<0:
            cand="BEAR_REGIME"
        else:
            cand="NEUTRAL"
        if cand in ("BULL_REGIME","BEAR_REGIME","TOP_TRANSITION"):
            if cand==candidate: streak+=1
            else: candidate=cand;streak=1
            if streak>=confirm_weeks and regime!=cand:
                previous_regime=regime
                regime=cand;episode+=1;episode_start=bar["period"];episode_duration=0;state_duration=0
        else:
            candidate=None;streak=0
        if regime!="UNCONFIRMED":
            episode_duration+=1;state_duration+=1
        else:
            episode_duration=0;state_duration=0
        window=closes[max(0,i-103):i+1]
        rolling_high=max(window)
        dd=(close/rolling_high-1)*100 if rolling_high else None
        vs200=(close/ema200-1)*100 if ema200 else None
        deep=int(regime=="BEAR_REGIME" and ((dd is not None and dd<=-30) or (vs200 is not None and vs200<=-20)))
        r4=(close/closes[i-4]-1)*100 if i>=4 else None
        row={
            "week_date":bar["period"],"week_end":bar["end"],"weekly_close":f"{close:.6f}",
            "candidate_environment":cand,"candidate_streak_weeks":streak,
            "confirmed_parent_regime":regime,"previous_regime":previous_regime or "",
            "parent_episode_id":f"P{episode:03d}" if episode else "",
            "parent_episode_start":episode_start or "",
            "parent_episode_duration_weeks":episode_duration if episode else 0,
            "regime_duration_weeks":state_duration,
            "drawdown_104w_pct":"" if dd is None else f"{dd:.6f}",
            "close_vs_ema200_pct":"" if vs200 is None else f"{vs200:.6f}",
            "deep_drawdown_condition":deep,
            "return_4w_pct":"" if r4 is None else f"{r4:.6f}",
            "status":"DRAFT_NOT_CALIBRATED"
        }
        out.append(row)
    return out

def build_candidate_matrix(network,probe):
    probe_by={x["state_id"]:x for x in probe}
    rows=[]
    for state in network["states"]:
        sid=state["id"];family=state["family"];p=probe_by.get(sid)
        if family=="TRANSITION":
            hits=episodes=None;bucket="SPECIAL_TRANSITION"
            note="特殊状态；不参加42个价格/技术代理规则扫描"
            action="保留特殊门；按数据质量/证据冲突/制度冲击定义单独审计"
        elif p is None:
            hits=episodes=None;bucket="MISSING_PROBE_RECORD"
            note="候选网络有定义，但缺少代理规则扫描记录"
            action="补齐可审计规则定义和逐周命中向量"
        else:
            hits=int(p["weekly_hits"]);episodes=int(p["contiguous_episodes"])
            if hits==0:
                bucket="ZERO_HIT"
                note="旧849周探索性扫描零命中；不等于历史不存在"
                action="检查规则缺失、条件过窄、字段不可用或状态语义不清"
            elif hits<10:
                bucket="RARE_LT10"
                note="旧849周探索性扫描命中稀少"
                action="优先检查跨独立周期覆盖与规则稳定性；不得估计概率"
            elif hits>100:
                bucket="BROAD_GT100"
                note="旧849周探索性扫描命中较宽"
                action="检查父级约束、事件顺序和与相邻标签的可分性"
            else:
                bucket="INTERMEDIATE"
                note="旧849周探索性扫描命中处于中间区间"
                action="需逐周命中矩阵及完整周期留出后再评价"
        rows.append({
            "state_id":sid,"state_name":state["name"],"family":family,
            "definition":state["definition"],"weekly_hits_849w_baseline":"" if hits is None else hits,
            "contiguous_episodes_849w_baseline":"" if episodes is None else episodes,
            "first_hit_849w_baseline":p.get("first_hit","") if p else "",
            "last_hit_849w_baseline":p.get("last_hit","") if p else "",
            "coverage_bucket":bucket,"evidence_note":note,"review_action":action,
            "hit_matrix_available":"NO","mutually_exclusive_assignment":"NOT_VALIDATED"
        })
    return rows

def summarize(replay,matrix):
    regimes=Counter(x["confirmed_parent_regime"] for x in replay)
    episodes={}
    for x in replay:
        eid=x["parent_episode_id"]
        if eid:
            e=episodes.setdefault(eid,{"regime":x["confirmed_parent_regime"],"start":x["week_date"],"end":x["week_date"],"weeks":0})
            e["end"]=x["week_date"];e["weeks"]+=1
    lengths=[x["weeks"] for x in episodes.values()]
    fam=defaultdict(Counter)
    for x in matrix:fam[x["family"]][x["coverage_bucket"]]+=1
    return {
        "status":"PASS_PARENT_REGIME_REPLAY_ONLY",
        "replay_rows":len(replay),"date_range":[replay[0]["week_date"],replay[-1]["week_date"]],
        "latest":replay[-1],"regime_week_counts":dict(regimes),
        "parent_episode_count":len(episodes),
        "parent_episode_lengths_weeks":{"min":min(lengths) if lengths else None,"median":sorted(lengths)[len(lengths)//2] if lengths else None,"max":max(lengths) if lengths else None},
        "candidate_state_count":len(matrix),
        "exploratory_proxy_rule_count":sum(x["coverage_bucket"]!="SPECIAL_TRANSITION" for x in matrix),
        "zero_hit_states":[x["state_id"] for x in matrix if x["coverage_bucket"]=="ZERO_HIT"],
        "rare_lt10_states":[x["state_id"] for x in matrix if x["coverage_bucket"]=="RARE_LT10"],
        "broad_gt100_states":[x["state_id"] for x in matrix if x["coverage_bucket"]=="BROAD_GT100"],
        "family_coverage":{k:dict(v) for k,v in fam.items()},
        "limitations":[
            "Parent-regime replay is a separate coarse environment layer, not a 45-state classifier.",
            "The 42-state probe counts are the prior 849-week exploratory baseline, not recalculated on the new 850-week feature set.",
            "No weekly hit matrix is present, so same-week overlaps and label confusion cannot be calculated from aggregate counts.",
            "Parent episodes are rule-defined segments, not independent complete bull/bear cycles.",
            "No probabilities, predictive performance, or trading signals are produced."
        ]
    }

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--weekly",required=True);ap.add_argument("--features",required=True)
    ap.add_argument("--network",required=True);ap.add_argument("--probe",required=True)
    ap.add_argument("--out-dir",required=True);ap.add_argument("--expected-latest",required=True)
    args=ap.parse_args()
    weekly=read_csv(args.weekly);features=read_csv(args.features)
    if weekly[-1]["period"]!=args.expected_latest:raise ValueError("weekly input does not end at expected latest period")
    network=json.loads(Path(args.network).read_text(encoding="utf-8"))
    probe=read_csv(args.probe)
    if len(network["states"])!=45:raise ValueError("candidate network must contain exactly 45 states")
    replay=replay_parent_regime(weekly,features)
    matrix=build_candidate_matrix(network,probe)
    summary=summarize(replay,matrix)
    out=Path(args.out_dir);out.mkdir(parents=True,exist_ok=True)
    write_csv(out/"cyb_parent_regime_replay_v1_4.csv",replay)
    write_csv(out/"cyb_45_state_coverage_matrix_v1_2.csv",matrix)
    (out/"cyb_parent_regime_replay_v1_4_summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
