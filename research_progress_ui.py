import json
import pandas as pd
import streamlit as st
from research_registry import ResearchRegistry

TFS=("1M","5M","15M","30M","1H","4H","6H","12H","1D","1W")

def render_progress():
    st.subheader("Timeframe improvement matrix")
    runs=[r for r in ResearchRegistry().results() if r["status"]=="completed"]
    if not runs:
        st.info("No completed registered executions."); return
    strategy=st.selectbox("Strategy",sorted({r["strategy"] for r in runs}),key="rp_strategy")
    side=st.radio("Direction",["BUY","SELL"],horizontal=True,key="rp_side")
    runs=[r for r in runs if r["strategy"]==strategy and r["side"]==side]
    versions=sorted({r["version"] for r in runs})
    if len(versions)<2:
        st.info("At least two saved versions are required for comparison."); return
    a,b=st.columns(2)
    old=a.selectbox("Reference version",versions,key="rp_old")
    new=b.selectbox("Updated version",versions,index=len(versions)-1,key="rp_new")
    if old==new: st.info("Select different versions."); return
    rows=[]; audit=[]
    for tf in TFS:
        left=[r for r in runs if r["timeframe"]==tf and r["version"]==old]
        right=[r for r in runs if r["timeframe"]==tf and r["version"]==new]
        pairs=[(x,y) for x in left for y in right if json.loads(x["scope"])==json.loads(y["scope"]) and not str(json.loads(x["scope"]).get("dataset_hash","")).startswith("legacy-report:")]
        if not pairs:
            rows.append(dict(timeframe=tf,status="No matched evidence")); continue
        with st.expander(tf+" · Select matched configurations"):
            ids=list(range(len(pairs)))
            def label(i):
                x,y=pairs[i]
                return x["id"][:8]+" → "+y["id"][:8]
            i=st.selectbox("Execution pair",ids,format_func=label,key="rp_pair_"+tf)
            x,y=pairs[i]
            st.json({"reference":json.loads(x["snapshot"]),"updated":json.loads(y["snapshot"]),"scope":json.loads(x["scope"])})
        m,n=json.loads(x["metrics"]),json.loads(y["metrics"])
        row=dict(timeframe=tf,status="Matched",reference=x["id"],updated=y["id"])
        for key in ("win_rate","loss_rate","net_r","profit_factor","drawdown_r","closed"):
            p,q=m.get(key),n.get(key)
            row["old_"+key]=p; row["new_"+key]=q
            row["delta_"+key]=q-p if isinstance(p,(int,float)) and isinstance(q,(int,float)) else None
        rows.append(row); audit.append({"timeframe":tf,"reference":x,"updated":y})
    df=pd.DataFrame(rows)
    st.dataframe(df,hide_index=True)
    matched=df[df.status=="Matched"]
    if not matched.empty:
        st.caption("Win/loss change in percentage points")
        st.bar_chart(matched.set_index("timeframe")[["delta_win_rate","delta_loss_rate"]])
        st.caption("Net R change")
        st.bar_chart(matched.set_index("timeframe")[["delta_net_r"]])
    st.download_button("Download comparison CSV",df.to_csv(index=False),"timeframe_improvement.csv",key="rp_csv")
    st.download_button("Download exact comparison evidence",json.dumps(audit,indent=2),"timeframe_improvement.json",key="rp_json")
    st.caption("Only identical dataset, dates, stage and engine scope are compared. Historical reports with unknown provenance are excluded. Improvements are descriptive, not qualification.")
