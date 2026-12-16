"""Compare research results without implying causal or validated improvement."""
import json
import pandas as pd
import streamlit as st
from research_registry import ResearchRegistry

def render_improvement():
    st.header("Performance improvement intelligence")
    runs=[r for r in ResearchRegistry().results() if r["status"]=="completed"]
    if not runs:
        st.info("No completed experiments to compare.")
        return
    lookup={r["id"]:r for r in runs}
    label=lambda k: f'{lookup[k]["version"]} | {lookup[k]["timeframe"]} | {lookup[k]["side"]} | {lookup[k]["config_id"][:12]} | {k[:8]}'
    strategy=st.selectbox("Strategy",sorted({r["strategy"] for r in runs}),key="ri_strategy")
    chosen=st.selectbox("Updated execution",[r["id"] for r in runs if r["strategy"]==strategy],format_func=label,key="ri_new")
    new=lookup[chosen]
    scope=json.loads(new["scope"])
    # Engine changes may confound comparisons; require exact scope by default.
    matches=[r for r in runs if r["id"]!=chosen and all(r[k]==new[k] for k in ("strategy","timeframe","side")) and json.loads(r["scope"])==scope]
    if not matches:
        st.info("No comparable execution with identical dataset, dates, engine, stage and direction.")
        return
    ids=[r["id"] for r in matches]
    parent=next((r["id"] for r in matches if r["config_id"]==new["parent_id"]),None)
    old=lookup[st.selectbox("Reference execution",ids,index=ids.index(parent) if parent else 0,format_func=label,key="ri_old")]
    a,b=json.loads(old["snapshot"]),json.loads(new["snapshot"])
    st.caption("Recorded parent comparison" if old["config_id"]==new["parent_id"] else "Manually selected reference; no recorded parent relationship implied.")
    st.write("Change reason:",b.get("reason") or "Not recorded")
    p,q=a["parameters"],b["parameters"]
    changes=[dict(parameter=k,previous=json.dumps(p[k]) if k in p else "(absent)",updated=json.dumps(q[k]) if k in q else "(absent)") for k in sorted(set(p)|set(q)) if k not in p or k not in q or p[k]!=q[k]]
    st.dataframe(pd.DataFrame(changes,columns=["parameter","previous","updated"]),hide_index=True)
    x,y=json.loads(old["metrics"]),json.loads(new["metrics"])
    metrics=[]
    for k in ("closed","wins","losses","breakeven","win_rate","loss_rate","net_r","profit_factor","drawdown_r"):
        u,v=x.get(k),y.get(k)
        numeric=lambda z:isinstance(z,(int,float)) and not isinstance(z,bool)
        delta=v-u if numeric(u) and numeric(v) else None
        metrics.append(dict(metric=k,previous=u,updated=v,delta=delta))
    table=pd.DataFrame(metrics)
    st.dataframe(table,hide_index=True)
    rates=table[table.metric.isin(["win_rate","loss_rate"])].set_index("metric")
    st.bar_chart(rates[["previous","updated"]].apply(pd.to_numeric,errors="coerce"),stack=False)
    st.write("Qualification:",x.get("qualification","Unknown"),"→",y.get("qualification","Unknown"))
    st.caption("Rate deltas are percentage points. Higher net R or win rate alone does not prove improvement; compare sample size, drawdown and independent validation.")
    payload=dict(reference=old,updated=new,parameter_changes=changes,metric_changes=metrics,scope=scope)
    st.download_button("Download comparison audit",json.dumps(payload,indent=2,allow_nan=False),"improvement_comparison.json",mime="application/json",key="ri_export")
