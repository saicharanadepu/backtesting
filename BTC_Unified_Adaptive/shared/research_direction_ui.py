"""Compare direction-specific experiments using matching parameters and scope."""
import json
import pandas as pd
import streamlit as st
from research_registry import ResearchRegistry, canonical

def render_direction_performance():
    st.header("BUY / SELL performance")
    rows=[]
    for r in ResearchRegistry().results():
        if r["status"]!="completed" or r["side"] not in ("BUY","SELL"): continue
        scope=json.loads(r["scope"])
        params=json.loads(r["snapshot"])["parameters"]
        m=json.loads(r["metrics"] or "{}")
        rows.append(dict(strategy=r["strategy"],version=r["version"],timeframe=r["timeframe"],
            side=r["side"],configuration=r["config_id"],execution=r["id"],
            scope=canonical(scope),parameters=canonical(params),wins=m.get("wins"),
            losses=m.get("losses"),breakeven=m.get("breakeven"),win_pct=m.get("win_rate"),
            loss_pct=m.get("loss_rate"),net_r=m.get("net_r"),profit_factor=m.get("profit_factor"),
            drawdown_r=m.get("drawdown_r"),qualification=m.get("qualification")))
    if not rows:
        st.info("No completed directional experiments.")
        return
    d=pd.DataFrame(rows)
    for field,label in (("strategy","Strategy"),("version","Version"),("timeframe","Timeframe"),("scope","Dataset and execution scope")):
        choice=st.selectbox(label,sorted(d[field].unique()),key="rd_"+field)
        d=d[d[field]==choice]
    st.caption("Only identical parameters, dataset, dates, engine and timeframe are paired. Missing directions are not treated as losses.")
    st.dataframe(d.drop(columns=["scope"]),hide_index=True)
    params=st.selectbox("Configuration parameters",sorted(d.parameters.unique()),key="rd_params")
    selected=[]
    for side in ("BUY","SELL"):
        g=d[(d.parameters==params)&(d.side==side)]
        if g.empty:
            selected.append(dict(side=side,status="Not tested"))
            continue
        execution=st.selectbox(side+" execution",g.execution.tolist(),key="rd_"+side)
        row=g[g.execution==execution].iloc[0].to_dict()
        row["status"]="Completed"
        selected.append(row)
    report=pd.DataFrame(selected)
    st.dataframe(report.drop(columns=["scope","parameters"],errors="ignore"),hide_index=True)
    tested=report[report.status=="Completed"].set_index("side")
    if not tested.empty:
        st.bar_chart(tested[["win_pct","loss_pct"]],stack=False)
        st.bar_chart(tested[["net_r"]])
    if len(tested)==2:
        for field,label in (("win_pct","BUY minus SELL win rate (percentage points)"),("net_r","BUY minus SELL net R")):
            values=pd.to_numeric(tested[field],errors="coerce")
            if values.notna().all(): st.metric(label,round(values["BUY"]-values["SELL"],2))
    st.caption("Net R is an event-study result, not portfolio P&L. Direction differences do not establish statistical significance or live profitability.")
    st.download_button("Download direction comparison",report.to_csv(index=False),"direction_comparison.csv",key="rd_download")
