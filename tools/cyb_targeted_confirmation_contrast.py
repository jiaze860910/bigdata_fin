"""V1.4.9：2020有效上涨与2021假确认的当时可得特征差异审计。"""
from __future__ import annotations
from statistics import median

TARGETS=("2020-11-13","2021-05-28")
CONTROL_DATES=("2021-01-08","2021-11-12")
WEEKLY_FEATURES=(
 "drawdown_from_52w_high_pct","close_to_ma60_pct","ma40_to_ma60_spread_pct",
 "ma40_4w_slope_pct","ma60_4w_slope_pct","weeks_since_26w_low",
 "current_4w_return_pct","previous_4w_return_pct","volatility_ratio")
MONTHLY_FEATURES=("fan_width_pct","ema20_slope_3m_pct","price_vs_ema50_pct","ema_positive_slope_count")

def _round(v):
 return round(float(v),3) if v is not None else None

def _rank_percentile(values, value):
 clean=sorted(float(x) for x in values if x is not None)
 if value is None or not clean: return None
 less=sum(x<float(value) for x in clean); equal=sum(x==float(value) for x in clean)
 return round((less+0.5*equal)/len(clean)*100,1)

def _outcome(e):
 o=(e.get("forward_outcomes") or {}).get("52",{})
 return {"complete":bool(o.get("complete")),"return_52w_pct":o.get("return_pct"),
         "mae_52w_pct":o.get("mae_pct"),"mfe_52w_pct":o.get("mfe_pct"),
         "retrospective_label":e.get("52w_outcome_label_retrospective_only")}

def targeted_confirmation_contrast(confirmation_quality, cross_layer):
 """仅读取确认周及此前特征；未来52周仅作结果描述，不参与特征筛选。"""
 weekly={x["confirmation_date"]:x for x in (confirmation_quality or {}).get("events",[])}
 monthly={x["confirmation_date"]:x for x in (cross_layer or {}).get("events",[])}
 rows=[]
 for day,e in sorted(weekly.items()):
  f=e.get("as_of_features") or {}; m=monthly.get(day,{})
  row={"confirmation_date":day,"weekly_features":{k:f.get(k) for k in WEEKLY_FEATURES},
       "monthly_features":{k:m.get(k) for k in MONTHLY_FEATURES},
       "monthly_state":m.get("monthly_state"),"monthly_context_date":m.get("monthly_context_date"),
       "bottom_path_candidate":bool(m.get("bottom_path_coverage_at_confirmation")),
       "bull_continuation_context":bool(m.get("bull_continuation_context")),
       "feature_cutoff":day,"uses_future_data_for_features":False,"outcome":_outcome(e)}
  cur=f.get("current_4w_return_pct"); prev=f.get("previous_4w_return_pct")
  row["weekly_features"]["momentum_change_4w_pct"]=(
      round(cur-prev,3) if cur is not None and prev is not None else None)
  rows.append(row)
 by_date={x["confirmation_date"]:x for x in rows}
 cases={}
 for day in TARGETS+CONTROL_DATES:
  x=by_date.get(day)
  cases[day]=x if x else {"match_status":"not_found","confirmation_date":day}
 primary_a=by_date.get(TARGETS[0]); primary_b=by_date.get(TARGETS[1])
 contrasts=[]
 if primary_a and primary_b:
  for layer,keys in (("weekly",WEEKLY_FEATURES+("momentum_change_4w_pct",)),
                     ("monthly",MONTHLY_FEATURES)):
   a=primary_a[layer+"_features"]; b=primary_b[layer+"_features"]
   for key in keys:
    av=a.get(key); bv=b.get(key)
    contrasts.append({"layer":layer,"feature":key,"2020_value":_round(av),
       "2021_value":_round(bv),"delta_2021_minus_2020":_round(bv-av) if av is not None and bv is not None else None})
 # Empirical ranks against all matched strict-confirmation events are descriptive only.
 ranks={}
 for day in TARGETS:
  x=by_date.get(day)
  if not x: continue
  ranks[day]={}
  for layer,keys in (("weekly",WEEKLY_FEATURES+("momentum_change_4w_pct",)),("monthly",MONTHLY_FEATURES)):
   ranks[day][layer]={}
   for key in keys:
    value=x[layer+"_features"].get(key)
    ranks[day][layer][key]=_rank_percentile(
      [z[layer+"_features"].get(key) for z in rows],value)
 # Matched completed 52w events and nearby 2021 controls; no independent-sample inference.
 complete=[x for x in rows if x["outcome"]["complete"]]
 controls=[{"date":d,"outcome":cases[d].get("outcome"),
            "weekly_features":cases[d].get("weekly_features"),
            "monthly_features":cases[d].get("monthly_features")} for d in CONTROL_DATES]
 return {"version":"1.4.9","as_of_event_count":len(rows),
  "completed_52w_event_count":len(complete),"primary_pair_same_cycle_anchor":"2019-01-04",
  "primary_pair_same_cycle":True,
  "primary_cases":{d:cases[d] for d in TARGETS},
  "nearby_2021_control_cases":controls,
  "pairwise_feature_contrasts":contrasts,"all_event_rank_percentiles":ranks,
  "candidate_interpretation":[
   "2020-11的周线MA40/MA60间距、MA40四周斜率及距26周低点周数均高于2021-05，提示中期趋势成熟度可能比短线涨幅更有辨识价值。",
   "2021-05的当前及前一段四周收益均更强，但MA40斜率更弱；短线动量强并不等于中期趋势质量高。",
   "2021-05的月线价格相对EMA50更高，而EMA20三月斜率和扇宽低于2020-11；可能反映价格更偏离长期均线、但均线扩张质量较弱。",
   "2021-01-08是重要反例：周线MA40/MA60间距和MA40斜率仍较强，但其52周结果并未持续。上述单点差异不足以形成可靠过滤规则。"],
  "limitations":[
   "2020-11-13与2021-05-28属于同一2019-01-04大周期组，无法用留一周期法把二者相互隔离；本轮仅做同周期事件级对照。",
   "特征只来自确认周及以前已完成的周/月数据；未来52周收益和MAE仅作事后结果展示。",
   "样本事件有限且同一周期内存在相关性；秩百分位只是样本位置，不是概率或预测准确率。",
   "2021-01-08说明部分中期结构特征也可能出现在未持续事件中；2021-11-12作为同周期后续对照，不可当作独立验证。",
   "本模块不拟合分类器、不搜索最优阈值、不输出实时买卖规则，不接入策略A、正式六阶段、仓位阈值或cron。"],
  "feature_cutoff_rule":"所有输入特征必须在对应周线确认日已知；月线只取此前最近一个已结束自然月。",
  "future_data_used_for_features":False,"future_data_used_for_feature_selection":False,
  "future_data_used_for_outcome_description_only":True,"research_only":True}
