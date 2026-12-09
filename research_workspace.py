import json
import pandas as pd
import streamlit as st
from research_registry import ResearchRegistry

def overview():
    registry=ResearchRegistry()
    st.caption("Local registry: "+str(registry.path))
    from research_migration import recover_saved_reports
    if "rw_recovery" not in st.session_state or st.button("Refresh saved reports",key="rw_recover"):
        with st.spinner("Recovering saved research reports..."):
            st.session_state["rw_recovery"]=recover_saved_reports(registry)
    recovery=st.session_state["rw_recovery"]
    if recovery:
        with st.expander("Historical recovery details"):
            st.dataframe(pd.DataFrame(recovery),hide_index=True)
        errors=sum(r["status"]!="Recovered" for r in recovery)
        if errors: st.warning(f"{errors} report(s) could not be recovered. See recovery details.")
    runs=registry.results()
    configs=registry.configurations()
    if not configs:
        st.info("No registered configurations yet. Open History and import saved training reports. Existing CSV reports are not automatically registered.")
        return
    strategy=st.selectbox("Strategy",sorted({r["strategy"] for r in configs}),key="rw_strategy")
    selected=[r for r in runs if r["strategy"]==strategy]
    completed=[r for r in selected if r["status"]=="completed"]
    a,b,c=st.columns(3)
    a.metric("Saved configurations",sum(r["strategy"]==strategy for r in configs))
    b.metric("Completed executions",len(completed))
    c.metric("Failed / stopped executions",sum(r["status"] in ("failed","stopped") for r in selected))
    rows=[]
    for r in completed:
        m=json.loads(r["metrics"] or "{}"); scope=json.loads(r["scope"])
        rows.append(dict(timeframe=r["timeframe"],direction=r["side"],version=r["version"],stage=scope.get("stage"),win_pct=m.get("win_rate"),loss_pct=m.get("loss_rate"),wins=m.get("wins"),losses=m.get("losses"),closed=m.get("closed"),net_r=m.get("net_r"),profit_factor=m.get("profit_factor"),qualification=m.get("qualification"),configuration=r["config_id"],execution=r["id"],start=scope.get("start"),end=scope.get("end")))
    if not rows:
        st.info("No completed executions for this strategy."); return
    d=pd.DataFrame(rows)
    a,b,c=st.columns(3)
    tf=a.selectbox("Timeframe",["All"]+sorted(d.timeframe.unique()),key="rw_tf")
    side=b.selectbox("Direction",["All"]+sorted(d.direction.unique()),key="rw_side")
    stage=c.selectbox("Stage",["All"]+sorted(d.stage.dropna().unique()),key="rw_stage")
    for k,v in (("timeframe",tf),("direction",side),("stage",stage)):
        if v!="All": d=d[d[k]==v]
    st.dataframe(d,hide_index=True)
    if d.empty: return
    lookup={r["id"]:r for r in completed}
    chosen=st.selectbox("Inspect saved execution",d.execution.tolist(),format_func=lambda k: f'{lookup[k]["timeframe"]} | {lookup[k]["side"]} | {lookup[k]["version"]} | {k[:8]}',key="rw_execution")
    r=lookup[chosen]; m=json.loads(r["metrics"])
    a,b,c=st.columns(3)
    a.metric("Win rate",f'{m["win_rate"]:.2f}%' if m.get("win_rate") is not None else "N/A")
    b.metric("Loss rate",f'{m["loss_rate"]:.2f}%' if m.get("loss_rate") is not None else "N/A")
    c.metric("Net R",str(m.get("net_r","N/A")))
    st.json(json.loads(r["snapshot"]))
    st.download_button("Download exact configuration",r["snapshot"],"configuration_"+r["config_id"]+".json",key="rw_config")
    st.download_button("Download filtered execution history",d.to_csv(index=False),"execution_history.csv",key="rw_history")
    st.caption("Win/loss rates exclude zero net-R outcomes. Execution rows are not pooled across overlapping experiments.")
