#!/usr/bin/env python3
"""Read-only candidate reconstruction of weekly technical indicators."""
import csv,json,math
from collections import defaultdict
from datetime import date,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DAILY=ROOT/"real_data/01_指数数据/cyb_index_daily.csv"
FEATURES=ROOT/"data/warning_system_v1/cyb_weekly_technical_features_v1_0.csv"

def load(p):
 with p.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def ema(xs,span):
 alpha=2/(span+1); out=[]
 for x in xs: out.append(x if not out else alpha*x+(1-alpha)*out[-1])
 return out
def rolling_mean(xs,n,i): return sum(xs[max(0,i-n+1):i+1])/len(xs[max(0,i-n+1):i+1])
def rolling_std_pop(xs,n,i):
 a=xs[max(0,i-n+1):i+1];m=sum(a)/len(a)
 return math.sqrt(sum((x-m)**2 for x in a)/len(a))
def main():
 daily=load(DAILY); stored=load(FEATURES); groups=defaultdict(list)
 for r in daily:
  d=date.fromisoformat(r["date"]); w=d-timedelta(days=d.weekday())
  groups[w.isoformat()].append(r)
 bars=[]
 for w,items in sorted(groups.items()):
  items=sorted(items,key=lambda r:r["date"])
  bars.append({"date":w,"close":float(items[-1]["close"]),
   "high":max(float(x["high"]) for x in items),"low":min(float(x["low"]) for x in items)})
 c=[x["close"] for x in bars]; n=len(c)
 calc={}
 for span in (20,40,60,120,200):calc["ema"+str(span)]=ema(c,span)
 dif=[a-b for a,b in zip(ema(c,12),ema(c,26))]
 dea=ema(dif,9)
 calc["macd"]=dif;calc["macd_signal"]=dea;calc["macd_hist"]=[a-b for a,b in zip(dif,dea)]
 # Wilder RSI seeded with arithmetic mean of first 14 close changes.
 gains=[0.0]+[max(0,c[i]-c[i-1]) for i in range(1,n)]
 losses=[0.0]+[max(0,c[i-1]-c[i]) for i in range(1,n)]
 rsi=[None]*n
 if n>14:
  ag=sum(gains[1:15])/14; al=sum(losses[1:15])/14
  for i in range(14,n):
   if i>14: ag=(ag*13+gains[i])/14; al=(al*13+losses[i])/14
   rsi[i]=100.0 if al==0 else 100-100/(1+ag/al)
 calc["rsi14"]=rsi
 mid=[];up=[];lo=[]
 for i in range(n):
  m=rolling_mean(c,20,i);sd=rolling_std_pop(c,20,i)
  mid.append(m);up.append(m+2*sd);lo.append(m-2*sd)
 calc["boll_mid"]=mid;calc["boll_upper"]=up;calc["boll_lower"]=lo
 # Candidate KDJ: rolling 9-bar RSV; initialize K,D from first RSV; smooth 2/3 old + 1/3 RSV.
 k=[];d=[];j=[]
 for i in range(n):
  hh=max(x["high"] for x in bars[max(0,i-8):i+1]);ll=min(x["low"] for x in bars[max(0,i-8):i+1])
  rsv=50.0 if hh==ll else (c[i]-ll)/(hh-ll)*100
  kv=rsv if not k else (2*k[-1]+rsv)/3
  dv=kv if not d else (2*d[-1]+kv)/3
  k.append(kv);d.append(dv);j.append(3*kv-2*dv)
 calc["k"]=k;calc["d"]=d;calc["j"]=j
 # Sensitivity: keep the same RSV and smoothing convention, vary lookback length.
 for period in (10,11,12,14):
  pk=[];pd=[];pj=[]
  for i in range(n):
   hh=max(x["high"] for x in bars[max(0,i-period+1):i+1])
   ll=min(x["low"] for x in bars[max(0,i-period+1):i+1])
   rsv=100.0 if hh==ll else (c[i]-ll)/(hh-ll)*100
   kv=rsv if not pk else (2*pk[-1]+rsv)/3
   dv=kv if not pd else (2*pd[-1]+kv)/3
   pk.append(kv);pd.append(dv);pj.append(3*kv-2*dv)
  calc["k_period"+str(period)]=pk;calc["d_period"+str(period)]=pd;calc["j_period"+str(period)]=pj
 # Alternate KDJ hypothesis: use rolling weekly closes as the high/low range.
 kc=[];dc=[];jc=[]
 for i in range(n):
  hh=max(c[max(0,i-8):i+1]);ll=min(c[max(0,i-8):i+1])
  rsv=100.0 if hh==ll else (c[i]-ll)/(hh-ll)*100
  kv=rsv if not kc else (2*kc[-1]+rsv)/3
  dv=kv if not dc else (2*dc[-1]+kv)/3
  kc.append(kv);dc.append(dv);jc.append(3*kv-2*dv)
 calc["k_close_range"]=kc;calc["d_close_range"]=dc;calc["j_close_range"]=jc
 # Alternate hypothesis: calculate 9-trading-day KDJ on daily bars, then sample each week's final trading day.
 daily_k=[];daily_d=[];daily_j=[]
 dh=[];dl=[];dc_daily=[];daily_week_last={}
 for row in daily:
  dh.append(float(row["high"]));dl.append(float(row["low"]));dc_daily.append(float(row["close"]))
  q=len(dc_daily)-1
  hh=max(dh[max(0,q-8):q+1]);ll=min(dl[max(0,q-8):q+1])
  rsv=100.0 if hh==ll else (dc_daily[q]-ll)/(hh-ll)*100
  kv=rsv if not daily_k else (2*daily_k[-1]+rsv)/3
  dv=kv if not daily_d else (2*daily_d[-1]+kv)/3
  daily_k.append(kv);daily_d.append(dv);daily_j.append(3*kv-2*dv)
  dd=date.fromisoformat(row["date"]);wk=(dd-timedelta(days=dd.weekday())).isoformat()
  daily_week_last[wk]=(kv,dv,3*kv-2*dv)
 calc["k_daily9"]=[daily_week_last[x["date"]][0] for x in bars]
 calc["d_daily9"]=[daily_week_last[x["date"]][1] for x in bars]
 calc["j_daily9"]=[daily_week_last[x["date"]][2] for x in bars]
 # Slopes and relative distance derived from candidate EMA.
 for name,span in (("ema20_slope_4w",4),("ema40_slope_8w",8),("ema60_slope_13w",13)):
  key={"ema20_slope_4w":"ema20","ema40_slope_8w":"ema40","ema60_slope_13w":"ema60"}[name]
  calc[name]=[None if i<span else (calc[key][i]/calc[key][i-span]-1)*100 for i in range(n)]
 for span in (20,40,120,200):
  calc["close_vs_ema"+str(span)+"_pct"]=[(c[i]/calc["ema"+str(span)][i]-1)*100 for i in range(n)]
 calc["boll_position"]=[None if up[i]==lo[i] else (c[i]-lo[i])/(up[i]-lo[i]) for i in range(n)]
 fields=list(calc)
 result={}
 for f in fields:
  diffs=[]
  stored_field=f.replace("_close_range","").replace("_daily9","")
  if "_period" in f: stored_field=f[0]
  for i,row in enumerate(stored):
   a=calc[f][i];raw=row.get(stored_field,"")
   b=float(raw) if raw not in ("",None) else None
   if a is None and b is None:continue
   if a is None or b is None:diffs.append((i,row["date"],a,b,None if a is None or b is None else a-b));continue
   diffs.append((i,row["date"],a,b,a-b))
  valid=[x for x in diffs if x[4] is not None]
  absd=[abs(x[4]) for x in valid]
  result[f]={"compared":len(valid),"null_mismatch":len(diffs)-len(valid),
    "exact_to_1e-5":sum(x<=1e-5 for x in absd),"max_abs_diff":max(absd) if absd else None,
    "median_abs_diff":sorted(absd)[len(absd)//2] if absd else None,
    "examples":[{"row":x[0],"date":x[1],"rebuilt":round(x[2],8),"stored":round(x[3],8),"diff":round(x[4],8)} for x in valid if abs(x[4])>1e-5][:3]}
 print(json.dumps({"weekly_rows":n,"feature_rows":len(stored),"candidate_method":"EMA recursive seed first close; Wilder RSI14; MACD EMA12/26 and EMA9 signal with histogram DIF-DEA; Bollinger 20,2 population std; KDJ RSV9 and 2/3 smoothing seeded first RSV; slopes percent change over 4/8/13 weeks.","results":result},ensure_ascii=False,indent=2))
if __name__=="__main__":main()
