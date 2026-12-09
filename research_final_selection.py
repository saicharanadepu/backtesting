"""Conservative candidate selection; no automatic live approval."""
import json
import math
import pandas as pd
import streamlit as st
from research_registry import ResearchRegistry

TIMEFRAMES=("1M","5M","15M","30M","1H","4H","6H","12H","1D","1W")

def number(v):
    try:
        n=float(v)
        return n if math.isfinite(n) else None
    except (ValueError,TypeError): return None

def candidates(runs):
    groups={}
    for r in runs:
        if r["status"]!="completed": continue
        s=json.loads(r["scope"]); m=json.loads(r["metrics"] or "{}")
        if s.get("stage") not in ("training","holdout","final"): continue
        key=(r["config_id"],s.get("engine_version"),s.get("dataset_hash"),s.get("asset"))
        groups.setdefault(key,[]).append((r,s,m))
    output=[]
    for key,group in groups.items():
        stages={stage:[x for x in group if x[1]["stage"]==stage] for stage in ("training","holdout","final")}
        if any(len(x)!=1 for x in stages.values()): continue
        t,h,f=(stages[k][0] for k in ("training","holdout","final"))
        if not (t[1]["start"]<t[1]["end"]<=h[1]["start"]<h[1]["end"]<=f[1]["start"]<f[1]["end"]): continue
        if t[2].get("qualification") not in ("PASS","TRAINING_PASS"): continue
        if any(x[2].get("qualification")!="PASS" for x in (h,f)): continue
        if any(number(x[2].get("closed")) is None or number(x[2]["closed"])<100 or (number(x[2].get("net_r")) or 0)<=0 or (number(x[2].get("profit_factor")) or 0)<1.2 for x in (h,f)): continue
        r,s,m=f
        if r["side"] not in ("BUY","SELL") or r["timeframe"] not in TIMEFRAMES: continue
        wr=number(m.get("win_rate")); dd=number(m.get("drawdown_r")); pf=number(m.get("profit_factor")); net=number(m.get("net_r")); n=number(m.get("closed"))
        if wr is None or dd is None or dd<0 or not 0<=wr<=100: continue
        # Partial score only: 75 points observable; regime, recognition and
        # verified cost provenance are not inferred from aggregate reports.
        score=20+15*min(pf/2,1)+15/(1+dd/max(net,1e-9))+10*wr/100+5*min(n/500,1)
        output.append(dict(strategy=r["strategy"],timeframe=r["timeframe"],side=r["side"],configuration=r["config_id"],version=r["version"],win_rate=wr,loss_rate=m.get("loss_rate"),profit_factor=pf,net_r=net,drawdown_r=dd,closed=n,partial_score=round(score,2),score_max=65,status="REVIEW_REQUIRED",snapshot=json.loads(r["snapshot"]),evidence=[x[0]["id"] for x in (t,h,f)],scope=s))
    return sorted(output,key=lambda x:(-x["partial_score"],-x["net_r"],x["configuration"]))

def render_final_selection():
    st.header("Final strategy selection")
    st.caption("Only matched training, holdout and final evidence on the same dataset and engine. Research candidates, not approved trading configurations.")
    rows=candidates(ResearchRegistry().results())
    tf=st.selectbox("Timeframe",TIMEFRAMES,key="rfs_tf")
    side=st.selectbox("Direction",["All","BUY","SELL"],key="rfs_side")
    st.dataframe(pd.DataFrame([dict(timeframe=t,candidates=sum(r["timeframe"]==t for r in rows)) for t in TIMEFRAMES]),hide_index=True)
    selected=[r for r in rows if r["timeframe"]==tf and (side=="All" or r["side"]==side)]
    if not selected:
        st.info("No independently qualified candidates for this selection."); return
    best={}
    for r in selected: best.setdefault((r["strategy"],r["side"]),r)
    view=list(best.values())
    st.dataframe(pd.DataFrame([{k:v for k,v in r.items() if k not in ("snapshot","scope","evidence")} for r in view]),hide_index=True)
    st.caption("Partial quality score out of 65: validation 20, profit factor 15, drawdown relative to net R 15, win rate 10, sample size 5. Remaining 35 points require cost, regime and recognition evidence. Ranking is provisional.")
    st.download_button("Export shortlisted configurations",json.dumps(dict(status="REVIEW_REQUIRED_NOT_APPROVED",candidates=view),indent=2),"timeframe_candidates.json",mime="application/json",key="rfs_export")
