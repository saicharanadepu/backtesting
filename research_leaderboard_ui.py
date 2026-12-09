"""Research rankings, not production qualification."""
import json
import pandas as pd
import streamlit as st
from research_registry import ResearchRegistry, canonical, digest

def render_leaderboard():
    st.header("Configuration leaderboard and heatmap")
    rows=[]
    for r in ResearchRegistry().results():
        if r["status"]!="completed": continue
        scope=json.loads(r["scope"])
        params=json.loads(r["snapshot"])["parameters"]
        m=json.loads(r["metrics"] or "{}")
        rows.append(dict(strategy=r["strategy"],version=r["version"],side=r["side"],
            timeframe=r["timeframe"],configuration=r["config_id"],execution=r["id"],
            family=digest(params),parameters=canonical(params),dataset=scope.get("dataset_hash"),
            cohort=canonical({k:v for k,v in scope.items() if k!="dataset_hash"}),
            closed=m.get("closed"),wins=m.get("wins"),losses=m.get("losses"),
            win_pct=m.get("win_rate"),loss_pct=m.get("loss_rate"),net_r=m.get("net_r"),
            profit_factor=m.get("profit_factor"),drawdown_r=m.get("drawdown_r"),
            qualification=m.get("qualification")))
    if not rows:
        st.info("No completed registered configurations.")
        return
    d=pd.DataFrame(rows)
    for key,label in (("strategy","Strategy"),("version","Version"),("side","Direction"),("cohort","Research scope")):
        choice=st.selectbox(label,sorted(d[key].unique()),key="rl_"+key)
        d=d[d[key]==choice]
    # Select exactly one dataset per timeframe; never pool repeated experiments.
    parts=[]
    for tf,g in d.groupby("timeframe"):
        choices=sorted(g.dataset.dropna().unique())
        if not choices: continue
        selected=st.selectbox(tf+" dataset",choices,key="rl_data_"+tf)
        parts.append(g[g.dataset==selected])
    if not parts:
        st.info("No identifiable datasets.")
        return
    d=pd.concat(parts,ignore_index=True)
    for col in ("closed","win_pct","loss_pct","net_r","profit_factor","drawdown_r"):
        d[col]=pd.to_numeric(d[col],errors="coerce")
    minimum=st.number_input("Minimum closed trades for ranking",min_value=0,value=100,step=10,key="rl_min")
    metric=st.selectbox("Ranking metric",["net_r","win_pct","profit_factor","drawdown_r"],key="rl_metric")
    eligible=d[d.closed.ge(minimum)&d[metric].notna()].copy()
    eligible=eligible.sort_values(["timeframe",metric,"configuration"],ascending=[True,metric=="drawdown_r",True])
    eligible["rank"]=eligible.groupby("timeframe").cumcount()+1
    st.caption("Ranked research candidates only. Missing metrics are excluded; failed qualifications remain visible. Infinite profit factors are not ranked as finite values.")
    st.dataframe(eligible.drop(columns=["cohort"]),hide_index=True)
    st.download_button("Download ranked configurations",eligible.to_csv(index=False),"ranked_configurations.csv",key="rl_rank")
    st.subheader("Configuration heatmap")
    # Identical parameter families only. Ambiguous duplicate cells are left blank.
    cells=eligible[~eligible.duplicated(["family","timeframe"],keep=False)].copy()
    if not cells.empty:
        import altair as alt
        families=st.number_input("Maximum families displayed",min_value=1,max_value=500,value=30,key="rl_limit")
        ids=cells.groupby("family")["rank"].min().sort_values().head(int(families)).index
        cells=cells[cells.family.isin(ids)].copy()
        cells["label"]=cells.family.str[:12]
        order=["1M","5M","15M","30M","1H","4H","6H","12H","1D","1W"]
        chart=alt.Chart(cells).mark_rect().encode(x=alt.X("timeframe:N",sort=order),y=alt.Y("label:N",title="Parameter family"),color=alt.Color(metric+":Q",scale=alt.Scale(scheme="redyellowgreen",reverse=metric=="drawdown_r")),tooltip=["configuration","timeframe",metric,"closed","qualification"])
        st.altair_chart(chart,use_container_width=True)
    st.caption("Blank cells mean unavailable, excluded or ambiguous results, not zero performance. Parameter families match exact parameter JSON across timeframes.")
    with st.expander("All results including excluded configurations"):
        st.dataframe(d.drop(columns=["cohort"]),hide_index=True)
        st.download_button("Download all results",d.to_csv(index=False),"all_configuration_results.csv",key="rl_all")
