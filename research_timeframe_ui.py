"""Compare saved experiments without aggregating overlapping trades."""
import json
import pandas as pd
import streamlit as st
from research_registry import ResearchRegistry

TIMEFRAMES=("1M","5M","15M","30M","1H","4H","6H","12H","1D","1W")

def render_timeframe_performance():
    st.header("Timeframe performance")
    rows=[]
    for r in ResearchRegistry().results():
        if r["status"]!="completed": continue
        scope=json.loads(r["scope"])
        m=json.loads(r["metrics"] or "{}")
        rows.append(dict(strategy=r["strategy"],version=r["version"],timeframe=r["timeframe"],
            side=r["side"],configuration=r["config_id"],execution=r["id"],
            cohort=json.dumps({k:scope.get(k) for k in ("asset","start","end","stage","engine_version")},sort_keys=True),
            dataset=scope.get("dataset_hash"),wins=m.get("wins"),losses=m.get("losses"),
            flat=m.get("breakeven"),win_pct=m.get("win_rate"),loss_pct=m.get("loss_rate"),
            net_r=m.get("net_r"),profit_factor=m.get("profit_factor"),drawdown_r=m.get("drawdown_r")))
    if not rows:
        st.info("No completed registered experiments.")
        return
    d=pd.DataFrame(rows)
    for key,label in (("strategy","Strategy"),("version","Version"),("side","Direction"),("cohort","Research scope")):
        options=sorted(d[key].unique())
        choice=st.selectbox(label,options,key="rt_"+key)
        d=d[d[key]==choice]
    st.caption("Same dates, stage, engine and direction. Dataset hashes can differ by timeframe. Each row is an independent experiment; no pooled portfolio returns.")
    selected=[]
    for tf in TIMEFRAMES:
        subset=d[d.timeframe.str.upper()==tf]
        if subset.empty:
            selected.append(dict(timeframe=tf,status="Not tested"))
            continue
        with st.expander(tf+" · "+str(len(subset))+" completed experiments"):
            st.dataframe(subset.drop(columns=["cohort","strategy","version","side"]),hide_index=True)
            choice=st.selectbox("Configuration execution",subset.execution.tolist(),
                format_func=lambda k: str(subset.loc[subset.execution==k,"configuration"].iloc[0])[:12]+" / "+k[:8],key="rt_exec_"+tf)
        row=subset[subset.execution==choice].iloc[0].to_dict()
        row["timeframe"]=tf
        row["status"]="Completed"
        selected.append(row)
    report=pd.DataFrame(selected)
    st.dataframe(report.drop(columns=["cohort","strategy","version","side"],errors="ignore"),hide_index=True)
    tested=report[report.status=="Completed"].set_index("timeframe")
    if not tested.empty:
        st.subheader("Win and loss rates (%)")
        st.bar_chart(tested[["win_pct","loss_pct"]],stack=False)
        st.subheader("Net R by selected experiment")
        st.bar_chart(tested[["net_r"]])
        tf=st.selectbox("Outcome breakdown",tested.index.tolist(),key="rt_outcome")
        row=tested.loc[tf]
        counts=pd.DataFrame({"outcome":["Win","Loss","Breakeven"],"count":[row.wins,row.losses,row.flat]}).dropna()
        if not counts.empty and counts["count"].sum()>0:
            import altair as alt
            st.altair_chart(alt.Chart(counts).mark_arc(innerRadius=45).encode(theta="count:Q",color="outcome:N",tooltip=["outcome","count"]),use_container_width=True)
        st.caption("Win/loss percentages exclude breakeven. Outcome chart includes breakeven when recorded.")
    st.download_button("Download timeframe comparison",report.to_csv(index=False),"timeframe_comparison.csv",key="rt_download")
