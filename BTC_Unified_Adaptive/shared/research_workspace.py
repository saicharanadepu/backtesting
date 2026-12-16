import json
import pandas as pd
import streamlit as st
from research_registry import ResearchRegistry

def overview():
    registry=ResearchRegistry()
    from research_package import render_package
    render_package(registry)
    runs=registry.results()
    configs=registry.configurations()
    if not configs:
        st.info("Fresh research workspace. Run a new experiment in Fine-tuning. Historical imports are optional and available in History.")
        return
    strategy=st.selectbox("Strategy",sorted({r["strategy"] for r in configs}),key="rw_strategy")
    selected=[r for r in runs if r["strategy"]==strategy]
    completed=[r for r in selected if r["status"]=="completed"]
    a,b,c=st.columns(3)
    a.metric("Saved configurations",sum(r["strategy"]==strategy for r in configs))
    b.metric("Completed executions",len(completed))
    c.metric("Failed / stopped executions",sum(r["status"] in ("failed","stopped") for r in selected))
    with st.expander("Cumulative research statistics (repeated experiments)"):
        st.subheader("Overall research trade outcomes")
        totals=[json.loads(r["metrics"] or "{}") for r in completed]
        wins=sum(int(m.get("wins") or 0) for m in totals)
        losses=sum(int(m.get("losses") or 0) for m in totals)
        closed=sum(int(m.get("closed") if m.get("closed") is not None else (m.get("wins") or 0)+(m.get("losses") or 0)) for m in totals)
        be=max(0,closed-wins-losses)
        a,b,c,d,e=st.columns(5)
        a.metric("Total closed trades",f"{closed:,}")
        b.metric("Wins",f"{wins:,}")
        c.metric("Losses",f"{losses:,}")
        d.metric("Win rate",f"{100*wins/closed:.2f}%" if closed else "N/A")
        e.metric("Loss rate",f"{100*losses/closed:.2f}%" if closed else "N/A")
        st.caption(f"Breakeven: {be:,} · All completed experiments for this strategy; repeated historical trades across configurations are counted separately. Not a portfolio result.")
    from pathlib import Path
    root=Path.home()/".btc_intelligence_v1"/"geometry_reports"
    reports=sorted(root.rglob("adaptive_v12_combined_comparison*.csv"),key=lambda p:p.stat().st_mtime,reverse=True) if root.exists() else []
    combined=[]
    for p in reports:
        try:
            frame=pd.read_csv(p)
            frame=frame[frame.pattern==strategy].copy()
            if not frame.empty:
                frame["report"]=str(p.relative_to(root))
                combined.append(frame)
        except (OSError,ValueError,KeyError,pd.errors.EmptyDataError):
            continue
    st.subheader("Combined BUY + SELL — previous best versus current")
    history=[]
    for p in root.rglob("adaptive_combined_best_history_comparison*.csv"):
        try:
            h=pd.read_csv(p)
            h=h[h.pattern==strategy].copy()
            if not h.empty:
                h["report"]=str(p.relative_to(root))
                history.append(h)
        except (OSError,ValueError,KeyError):
            continue
    if history:
        h=pd.concat(history,ignore_index=True)
        st.dataframe(h.drop(columns=["current_configuration","previous_configuration"],errors="ignore"),hide_index=True,use_container_width=True)
        st.caption("Exact-scope training comparisons only; first results have no prior benchmark.")
    else:
        st.info("Run research to populate combined history.")

    st.subheader("Combined BUY + SELL — one active position")
    if combined:
        table=pd.concat(combined,ignore_index=True)
        report=st.selectbox("Combined test report",table.report.unique(),format_func=lambda x: str(Path(x).parent.name)+" · "+str(Path(x).parent.parent.name)[-21:],key="rw_combined_report")
        subset=table[table.report==report]
        reference=subset[subset.selection=="control"]
        current=subset[subset.selection=="training_best"]
        if not reference.empty and not current.empty:
            old=reference.iloc[0]; new=current.iloc[0]
            st.caption("Same report and test period · control benchmark versus best candidate in this run")
            cols=st.columns(2)
            for col,row,label in ((cols[0],old,"Retained control benchmark"),(cols[1],new,"Current run — best candidate")):
                with col:
                    st.markdown("**"+label+"**")
                    closed=int(row["closed"]); wins=int(row["wins"]); losses=int(row["losses"])
                    a,b,c=st.columns(3)
                    a.metric("Trades",int(row.get("total_trades",closed)))
                    b.metric("Wins",wins)
                    c.metric("Losses",losses)
                    a,b=st.columns(2)
                    a.metric("Win rate",f"{100*wins/closed:.2f}%" if closed else "N/A")
                    b.metric("Loss rate",f"{100*losses/closed:.2f}%" if closed else "N/A")
                    a,b=st.columns(2)
                    a.metric("Net R",f'{row["net_r"]:.2f}')
                    b.metric("Drawdown R",f'{row.get("drawdown_r",0):.2f}')
            risk=st.number_input("Fixed simulated risk per trade ($)",min_value=1.0,value=100.0,step=10.0,key="rw_risk_dollars")
            capital=st.number_input("Starting capital ($)",min_value=1.0,value=10000.0,step=100.0,key="rw_starting_capital")
            money=[]
            for label,row in (("Control",old),("Current candidate",new)):
                net=float(row.net_r)*risk
                money.append({"Configuration":label,"Net P&L ($)":round(net,2),"Return (%)":round(100*net/capital,2),"Drawdown ($)":round(float(row.get("drawdown_r",0))*risk,2),"Profit factor":row.get("profit_factor")})
            st.dataframe(pd.DataFrame(money),hide_index=True,use_container_width=True)
            st.caption("Fixed dollar risk simulation; not compounded or actual account P&L.")
            if int(new.closed)<100 or float(new.get("profit_factor",0))<1.2:
                st.warning("Research candidate only: fewer than 100 closed trades or profit factor below 1.20.")
            delta=float(new.net_r-old.net_r)
            st.metric("Net R change",f"{delta:+.2f}R")
            st.write("**Improved in training**" if delta>1e-9 else "**Deteriorated in training**" if delta< -1e-9 else "**Unchanged**")
            st.caption("Control is the fixed benchmark, not necessarily the best prior run. Training candidates are not independently validated.")
        else:
            st.info("Comparable control and candidate rows are required.")
        st.dataframe(subset.drop(columns="report"),hide_index=True)
    else:
        st.info("Run V12 to generate a combined chronological trade report. Overall research counts above are already available from saved executions.")
    meaningful=[r for r in completed if (json.loads(r["metrics"] or "{}").get("wins") or 0)+(json.loads(r["metrics"] or "{}").get("losses") or 0)>0]
    st.caption(f"{len(meaningful):,} configurations with resolved outcomes · {len(completed)-len(meaningful):,} without nonzero outcomes")
    if meaningful:
        latest=max(meaningful,key=lambda r:r.get("finished_at") or r["created_at"])
        st.subheader("Current execution versus best prior comparable execution")
        st.caption(f'{latest["timeframe"]} · {latest["side"]} · {latest["version"]}')
        current=json.loads(latest["metrics"] or "{}")
        peers=[r for r in meaningful if r["id"]!=latest["id"] and r["timeframe"]==latest["timeframe"] and r["side"]==latest["side"] and json.loads(r["scope"])==json.loads(latest["scope"]) and r["config_id"]!=latest["config_id"] and (r.get("finished_at") or r["created_at"])<(latest.get("finished_at") or latest["created_at"])]
        peers=[r for r in peers if isinstance(json.loads(r["metrics"] or "{}").get("net_r"),(int,float))]
        peers.sort(key=lambda r:json.loads(r["metrics"])["net_r"],reverse=True)
        previous=None
        if peers:
            reference=peers[0]
            st.caption(f'Best prior comparable execution: {reference["version"]} · {reference["id"][:8]}')
            previous=json.loads(reference["metrics"] or "{}")
        cols=st.columns(4)
        for col,key,label in zip(cols,("win_rate","loss_rate","net_r","drawdown_r"),("Win rate","Loss rate","Net R","Drawdown R")):
            v=current.get(key); p=previous.get(key) if previous else None
            numeric=isinstance(v,(int,float))
            delta=v-p if numeric and isinstance(p,(int,float)) else None
            col.metric(label,f"{v:.2f}"+("%" if key.endswith("rate") else "") if numeric else "N/A",delta=f"{delta:+.2f}"+(" pp" if key.endswith("rate") else "") if delta is not None else None,delta_color="inverse" if key=="loss_rate" else "off" if key=="drawdown_r" else "normal")
        if previous is None:
            st.info("Baseline recorded. No comparable previous configuration for this timeframe, direction and test scope.")
        else:
            n,p=current.get("net_r"),previous.get("net_r")
            if isinstance(n,(int,float)) and isinstance(p,(int,float)):
                st.write("**Net R improved**" if n>p else "**Net R worsened**" if n<p else "**Net R unchanged**")
            st.caption("Compare trade counts, profit factor and drawdown before accepting a change. This is not out-of-sample qualification.")
        st.caption(f'Closed trades: {current.get("closed","N/A")} · Wins: {current.get("wins","N/A")} · Losses: {current.get("losses","N/A")} · Profit factor: {current.get("profit_factor","N/A")}')
        st.divider()
    rows=[]
    for r in completed:
        m=json.loads(r["metrics"] or "{}"); scope=json.loads(r["scope"])
        snapshot=json.loads(r["snapshot"]); params=snapshot.get("parameters",{})
        rows.append(dict(method=params.get("method","Unknown"),parameters_json=json.dumps(params,sort_keys=True),scope_json=json.dumps(scope,sort_keys=True),drawdown_r=m.get("drawdown_r"),strategy=r["strategy"],timeframe=r["timeframe"],direction=r["side"],version=r["version"],stage=scope.get("stage"),win_pct=m.get("win_rate"),loss_pct=m.get("loss_rate"),wins=m.get("wins"),losses=m.get("losses"),closed=m.get("closed"),net_r=m.get("net_r"),profit_factor=m.get("profit_factor"),qualification=m.get("qualification"),configuration=r["config_id"],execution=r["id"],start=scope.get("start"),end=scope.get("end")))
    if not rows:
        st.info("No completed executions for this strategy."); return
    d=pd.DataFrame(rows)
    show_empty=st.checkbox("Include configurations without resolved outcomes",value=False,key="rw_show_empty")
    if not show_empty: d=d[(d.wins.fillna(0)+d.losses.fillna(0))>0]
    if d.empty:
        st.info("No configurations with resolved outcomes in this selection."); return
    a,b,c=st.columns(3)
    tf=a.selectbox("Timeframe",["All"]+sorted(d.timeframe.unique()),key="rw_tf")
    side=b.selectbox("Direction",["All"]+sorted(d.direction.unique()),key="rw_side")
    stage=c.selectbox("Stage",["All"]+sorted(d.stage.dropna().unique()),key="rw_stage")
    for k,v in (("timeframe",tf),("direction",side),("stage",stage)):
        if v!="All": d=d[d[k]==v]
    cohorts=sorted(d.scope_json.unique())
    if len(cohorts)>1:
        cohort=st.selectbox("Comparable test scope",cohorts,format_func=lambda v: f'{json.loads(v).get("stage")} | {json.loads(v).get("start")}–{json.loads(v).get("end")} | {str(json.loads(v).get("engine_version"))[:12]} | {str(json.loads(v).get("dataset_hash"))[:12]}',key="rw_cohort")
        d=d[d.scope_json==cohort]
    st.subheader("Best configurations by timeframe")
    minimum=st.number_input("Minimum closed trades",min_value=1,value=100,step=10,key="rw_min_closed")
    eligible=d[(d.closed.fillna(0)>=minimum)&d.net_r.notna()].copy()
    if not eligible.empty:
        eligible=eligible.sort_values(["net_r","win_pct"],ascending=False).drop_duplicates(["timeframe","direction"])
        eligible["status"]=eligible.net_r.map(lambda v:"Profitable in sample" if v>0 else "Not profitable")
        st.dataframe(eligible[["timeframe","direction","method","win_pct","loss_pct","closed","net_r","profit_factor","status"]].round(2),hide_index=True)
        st.caption("Ranked by net R within the selected filters. Training results are not independently validated.")
    else:
        st.info("No configurations meet the minimum trade count.")
    st.subheader("Strategy improvement comparison")
    versions=["V8-BASELINE","ADAPTIVE-ENTRY-V1","ADAPTIVE-ENTRY-V2","ADAPTIVE-ENTRY-V2-TUNING","ADAPTIVE-ENTRY-V2-STOP"]+["ADAPTIVE-ENTRY-V"+str(i) for i in range(3,13)]
    comparison=d[d.version.isin(versions)&(d.closed.fillna(0)>=minimum)&d.net_r.notna()].copy()
    if comparison.empty:
        st.info("No eligible version results in this test scope.")
    else:
        comparison=comparison.sort_values(["net_r","win_pct"],ascending=False).drop_duplicates(["timeframe","direction","version"])
        for (period,direction),g in comparison.groupby(["timeframe","direction"]):
            st.markdown(f"**{period} · {direction}**")
            g=g.assign(version=pd.Categorical(g.version,categories=versions,ordered=True)).sort_values("version")
            st.dataframe(g[["version","method","closed","wins","losses","win_pct","loss_pct","net_r","profit_factor","drawdown_r"]].round(2),hide_index=True)
            st.bar_chart(g.set_index("version")[["net_r"]])
        st.caption("Best eligible configuration per version, ranked by net R. Training selection is not independent validation; trade counts can differ.")
        st.download_button("Download version comparison",comparison.to_csv(index=False),"version_comparison.csv",key="rw_version_compare")
    with st.expander("All individual configuration results"):
        st.dataframe(d[["timeframe","direction","method","version","win_pct","loss_pct","closed","net_r","profit_factor"]].round(2),hide_index=True)
    if d.empty: return
    lookup={r["id"]:r for r in completed}
    chosen=st.selectbox("Inspect saved execution",d.execution.tolist(),format_func=lambda k: f'{lookup[k]["timeframe"]} | {lookup[k]["side"]} | {lookup[k]["version"]} | {k[:8]}',key="rw_execution")
    r=lookup[chosen]; m=json.loads(r["metrics"])
    a,b,c=st.columns(3)
    a.metric("Win rate",f'{m["win_rate"]:.2f}%' if m.get("win_rate") is not None else "N/A")
    b.metric("Loss rate",f'{m["loss_rate"]:.2f}%' if m.get("loss_rate") is not None else "N/A")
    c.metric("Net R",str(m.get("net_r","N/A")))
    with st.expander("Configuration details"):
        st.json(json.loads(r["snapshot"]))
    st.download_button("Download exact configuration",r["snapshot"],"configuration_"+r["config_id"]+".json",key="rw_config")
    st.download_button("Download filtered execution history",d.to_csv(index=False),"execution_history.csv",key="rw_history")
    st.caption("Win/loss rates exclude zero net-R outcomes. Execution rows are not pooled across overlapping experiments.")
