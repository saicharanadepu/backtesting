"""Read-only configuration history; never launches a backtest."""
import json
import pandas as pd
import streamlit as st
from research_registry import ResearchRegistry

def render_configuration_history():
    st.header("Configuration version history")
    registry=ResearchRegistry()
    configs=registry.configurations()
    if not configs:
        st.info("No registered configurations yet. Completed training stages populate this library.")
        return
    df=pd.DataFrame(configs)
    strategy=st.selectbox("Strategy",sorted(df.strategy.unique()),key="rh_strategy")
    df=df[df.strategy==strategy]
    cols=st.columns(3)
    tf=cols[0].selectbox("Timeframe",["All"]+sorted(df.timeframe.unique()),key="rh_tf")
    side=cols[1].selectbox("Direction",["All"]+sorted(df.side.unique()),key="rh_side")
    version=cols[2].selectbox("Version",["All"]+sorted(df.version.unique()),key="rh_version")
    for field,value in (("timeframe",tf),("side",side),("version",version)):
        if value!="All": df=df[df[field]==value]
    if df.empty:
        st.info("No matching configurations.")
        return
    ids=set(df.id)
    runs=[r for r in registry.results() if r["config_id"] in ids]
    rows=[]
    for r in runs:
        m=json.loads(r["metrics"] or "{}")
        scope=json.loads(r["scope"])
        rows.append(dict(configuration=r["config_id"],execution=r["id"],timeframe=r["timeframe"],
            version=r["version"],side=r["side"],status=r["status"],stage=scope.get("stage"),
            start=scope.get("start"),end=scope.get("end"),dataset=scope.get("dataset_hash"),
            engine=scope.get("engine_version"),wins=m.get("wins"),losses=m.get("losses"),
            breakeven=m.get("breakeven"),win_pct=m.get("win_rate"),loss_pct=m.get("loss_rate"),
            net_r=m.get("net_r"),profit_factor=m.get("profit_factor"),drawdown_r=m.get("drawdown_r"),
            qualification=m.get("qualification"),created_at=r["created_at"]))
    a,b,c=st.columns(3)
    a.metric("Configurations",len(df))
    b.metric("Executions",len(rows))
    c.metric("Completed",sum(r["status"]=="completed" for r in rows))
    st.dataframe(df[["id","parent_id","version","timeframe","side","reason","created_at"]],hide_index=True)
    if rows:
        results=pd.DataFrame(rows)
        st.caption("Win/loss rates use nonzero net-R outcomes. Breakeven is separate. Rows may overlap; do not sum as portfolio returns.")
        st.dataframe(results,hide_index=True)
        st.download_button("Export execution history",results.to_csv(index=False),"execution_history.csv",key="rh_results")
    lookup={r["id"]:r for r in configs}
    label=lambda k: f'{k[:12]} | {lookup[k]["timeframe"]} | {lookup[k]["side"]} | {lookup[k]["version"]}'
    chosen=st.selectbox("Inspect configuration",df.id.tolist(),format_func=label,key="rh_chosen")
    record=lookup[chosen]
    snapshot=json.loads(record["snapshot"])
    st.json(snapshot)
    st.download_button("Download exact configuration",record["snapshot"],f"configuration_{chosen}.json",mime="application/json",key="rh_download")
    options=[k for k in lookup if k!=chosen and lookup[k]["strategy"]==strategy]
    parent=record["parent_id"]
    if options:
        other=st.selectbox("Compare against",options,index=options.index(parent) if parent in options else 0,format_func=label,key="rh_compare")
        previous=json.loads(lookup[other]["snapshot"])
        p,q=previous["parameters"],snapshot["parameters"]
        changes=[{"parameter":k,"previous":json.dumps(p[k]) if k in p else "(absent)",
                  "selected":json.dumps(q[k]) if k in q else "(absent)"} for k in sorted(set(p)|set(q)) if k not in p or k not in q or p[k]!=q[k]]
        st.caption("Parameter differences only. Performance comparisons require matching dataset, dates, stage, engine, timeframe and direction.")
        st.dataframe(pd.DataFrame(changes,columns=["parameter","previous","selected"]),hide_index=True)
    st.download_button("Export filtered configuration library",json.dumps(df.to_dict("records"),indent=2),"configuration_library.json",mime="application/json",key="rh_library")
