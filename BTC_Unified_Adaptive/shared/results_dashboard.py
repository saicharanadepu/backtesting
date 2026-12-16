"""Saved backtest results and filterable research dashboard."""
import json
import os
import tempfile
from pathlib import Path
import pandas as pd
import streamlit as st

ROOT = Path.home() / ".btc_intelligence_v1" / "reports"

def save_report(run_id, meta, results, trades):
    ROOT.mkdir(parents=True, exist_ok=True)
    payload = dict(meta=meta, results=results, trades=trades)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=ROOT, delete=False) as f:
        tmp=Path(f.name)
        json.dump(payload,f,default=str)
    try: os.replace(tmp,ROOT/(run_id+".json"))
    finally: tmp.unlink(missing_ok=True)

def direction_comparison(results, trades):
    st.subheader("BUY vs SELL performance comparison")
    st.caption("Independent runs are preferred. Combined runs can suppress opposite-side opportunities. Direction comparison uses resolved trades only; drawdown is realized cumulative R, not account equity.")
    minimum=st.number_input("Minimum SL/TP2 outcomes per side for comparison",min_value=1,max_value=250,value=100)
    if not {"Configuration","side","status","net_r"}.issubset(trades.columns):
        st.info("No direction-level trade data available.")
        return
    trades=trades.copy()
    trades["Base"]=trades.Configuration.str.split("|",regex=False).str[0]
    trades["net_r"]=pd.to_numeric(trades.net_r,errors="coerce")
    rows=[]
    for base,group in trades.groupby("Base"):
        row={"Strategy":base}
        for label,side in (("BUY","Long"),("SELL","Short")):
            sub=group[group.side==side]
            resolved=int(sub.status.isin(["SL","TP2"]).sum())
            wins=int((sub.status=="TP2").sum())
            closed=sub[sub.status.isin(["SL","TP2","EXPIRED"]) & sub.net_r.notna()]
            rr=closed.net_r
            gains=rr[rr>0].sum(); losses=-rr[rr<0].sum()
            pf=float(gains/losses) if losses>0 else (float("inf") if gains>0 else None)
            dd=None
            if len(closed) and "resolved_at" in closed and closed.resolved_at.notna().all():
                curve=closed.sort_values("resolved_at").net_r.cumsum()
                dd=float((curve.cummax().clip(lower=0)-curve).max())
            row.update({label+" Trades":resolved,label+" Win %":100*wins/resolved if resolved else None,label+" Net R":float(rr.sum()) if len(rr) else None,label+" PF":pf,label+" Expectancy R":float(rr.mean()) if len(rr) else None,label+" Max DD R":dd})
        a,b=row["BUY Expectancy R"],row["SELL Expectancy R"]
        if min(row["BUY Trades"],row["SELL Trades"])<minimum or a is None or b is None: best="Insufficient sample"
        elif max(a,b)<=0: best="Neither profitable"
        elif abs(a-b)<1e-9: best="Tie"
        else: best="BUY" if a>b else "SELL"
        row["Higher expectancy"]=best
        rows.append(row)
    table=pd.DataFrame(rows)
    if table.empty: return
    st.caption("Higher expectancy is an in-sample comparison, not a validated trading recommendation. PF = gross positive R / absolute gross negative R; infinity means no negative R recorded.")
    choice=st.multiselect("Comparison outcome",sorted(table["Higher expectancy"].unique()))
    if choice: table=table[table["Higher expectancy"].isin(choice)]
    st.dataframe(table,hide_index=True,width="stretch")
    st.download_button("Download BUY vs SELL comparison",table.to_csv(index=False),"direction_comparison.csv","text/csv")
    if not table.empty:
        st.bar_chart(table["Higher expectancy"].value_counts())

def dashboard():
    st.header("Backtesting Results Dashboard")
    files=sorted(ROOT.glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True)
    if not files:
        st.info("No saved executions yet. Run a backtest first.")
        return
    runs=[]
    for p in files:
        try:
            obj=json.loads(p.read_text(encoding="utf-8"))
            if obj.get("meta",{}).get("Report version") == 7:
                runs.append((p.stem,obj))
        except (OSError,ValueError): continue
    if not runs:
        st.warning("No V7 reports yet. Legacy reports are excluded.")
        return
    meta=pd.DataFrame([dict(Run=k,**v["meta"]) for k,v in runs])
    st.caption("Reports include completed worker results, including partial runs. Cloud disk is not permanent.")
    a,b=st.columns(2)
    tf=a.multiselect("Entry timeframe",sorted(meta["Entry"].unique()))
    ht=b.multiselect("HTF",sorted(meta["HTF"].unique()))
    if tf: meta=meta[meta.Entry.isin(tf)]
    if ht: meta=meta[meta.HTF.isin(ht)]
    if meta.empty:
        st.info("No matching runs.")
        return
    lookup=dict(runs)
    run=st.selectbox("Saved execution",meta.Run.tolist(),format_func=lambda k: f'{lookup[k]["meta"]["Start"]} to {lookup[k]["meta"]["End"]} | {lookup[k]["meta"]["Entry"]} / {lookup[k]["meta"]["HTF"]} | {k[:8]}')
    obj=lookup[run]
    st.caption(f'{obj["meta"]["Start"]} to {obj["meta"]["End"]} | {obj["meta"]["Entry"]} | HTF: {obj["meta"]["HTF"]} | {obj["meta"]["Status"]}')
    df=pd.DataFrame(obj["results"])
    if df.empty:
        st.info("No finished configurations yet.")
        return
    view=st.radio("Performance direction",["Combined","BUY","SELL","Compare BUY vs SELL"],horizontal=True)
    raw_trades=pd.DataFrame(obj["trades"])
    if "status" in raw_trades: raw_trades=raw_trades[raw_trades.status.isin(["SL","TP2"])].copy()
    if view=="Compare BUY vs SELL":
        direction_comparison(df,raw_trades)
        return
    if view!="Combined":
        if "Direction mode" in df:
            df=df[df["Direction mode"].isna() | df["Direction mode"].isin(["Both",view])].copy()
        side="Long" if view=="BUY" else "Short"
        for idx,row in df.iterrows():
            subset=raw_trades[(raw_trades.Configuration==row.Strategy)&(raw_trades.side==side)] if {"Configuration","side","status"}.issubset(raw_trades.columns) else pd.DataFrame()
            w=int((subset.status=="TP2").sum()) if not subset.empty else 0
            l=int((subset.status=="SL").sum()) if not subset.empty else 0
            df.loc[idx,["Resolved","Wins","Losses","Win rate %","Net R"]]=[w+l,w,l,100*w/(w+l) if w+l else float("nan"),pd.to_numeric(subset.get("net_r",pd.Series(dtype=float)),errors="coerce").sum()]
        st.caption("Direction metrics use saved trades only; combined runs share one active setup, so independent direction runs can differ.")
    for c in ["Resolved","Wins","Losses","Win rate %","Net R"]:
        df[c]=pd.to_numeric(df.get(c,pd.Series(index=df.index,dtype=float)),errors="coerce")
    a,b,c=st.columns(3)
    states=a.multiselect("Execution status",sorted(df.State.dropna().unique()))
    minimum=b.number_input("Minimum resolved trades",0,250,0)
    wr=c.slider("Minimum win rate (%)",0,100,0)
    a,b,c=st.columns(3)
    search=a.text_input("Strategy ID contains")
    profitable=b.checkbox("Positive Net R only")
    target=c.checkbox("250 trades reached only")
    if states: df=df[df.State.isin(states)]
    if minimum: df=df[df.Resolved>=minimum]
    if wr: df=df[df["Win rate %"]>=wr]
    if search: df=df[df.Strategy.str.contains(search,case=False,regex=False)]
    if profitable: df=df[df["Net R"]>0]
    if target: df=df[df.Resolved>=250]
    sort=st.selectbox("Rank by",["Net R","Win rate %","Resolved","Wins","Losses"])
    df=df.sort_values(sort,ascending=False,na_position="last")
    n=df.Resolved.sum(); wins=df.Wins.sum()
    cols=st.columns(5)
    for col,label,val in zip(cols,["Configurations","Resolved trades","Wins","Losses","Weighted win rate"],[len(df),int(n),int(wins),int(df.Losses.sum()),f"{100*wins/n:.2f}%" if n else "N/A"]): col.metric(label,val)
    st.caption("Weighted win rate = total TP2 outcomes / total SL and TP2 outcomes. Configurations may overlap; results are not portfolio returns.")
    import altair as alt
    raw=raw_trades[raw_trades.Configuration.isin(df.Strategy)] if "Configuration" in raw_trades else pd.DataFrame()
    if view in ("BUY","SELL") and "side" in raw: raw=raw[raw.side==("Long" if view=="BUY" else "Short")]
    expired=int((raw.get("status",pd.Series(dtype=str))=="EXPIRED").sum())
    net=float(df["Net R"].sum())
    a,b,c,d=st.columns(4)
    a.metric("Net R",f"{net:,.2f}")
    b.metric("Profitable configurations",int((df["Net R"]>0).sum()))
    c.metric("Resolved outcomes",int(n))
    d.metric("250 trades reached",int((df.Resolved>=250).sum()))
    left,right=st.columns(2)
    with left:
        st.subheader("Trade outcomes")
        pie=pd.DataFrame({"Outcome":["Pass","Fail"],"Count":[int(wins),int(df.Losses.sum())]})
        st.altair_chart(alt.Chart(pie).mark_arc(innerRadius=55).encode(theta="Count:Q",color=alt.Color("Outcome:N",scale=alt.Scale(domain=["Pass","Fail"],range=["#16a34a","#dc2626"])),tooltip=["Outcome","Count"]),use_container_width=True)
    with right:
        st.subheader("Execution status")
        counts=df.State.value_counts().rename_axis("Status").reset_index(name="Count")
        st.altair_chart(alt.Chart(counts).mark_arc(innerRadius=55).encode(theta="Count:Q",color="Status:N",tooltip=["Status","Count"]),use_container_width=True)
    left,right=st.columns(2)
    with left:
        st.subheader("Top strategies by Net R")
        top=df.dropna(subset=["Net R"]).nlargest(15,"Net R")
        st.altair_chart(alt.Chart(top).mark_bar().encode(x="Net R:Q",y=alt.Y("Strategy:N",sort="-x"),color=alt.condition(alt.datum["Net R"]>0,alt.value("#16a34a"),alt.value("#dc2626")),tooltip=["Strategy","Net R","Resolved"]),use_container_width=True)
    with right:
        st.subheader("Top win rates")
        top=df[df.Resolved>0].nlargest(15,"Win rate %")
        st.altair_chart(alt.Chart(top).mark_bar(color="#2563eb").encode(x=alt.X("Win rate %:Q",scale=alt.Scale(domain=[0,100])),y=alt.Y("Strategy:N",sort="-x"),tooltip=["Strategy","Win rate %","Resolved"]),use_container_width=True)
    if {"side","status"}.issubset(raw.columns):
        st.subheader("BUY / SELL outcomes")
        sides=raw[raw.status.isin(["SL","TP2","EXPIRED"])].groupby(["side","status"]).size().reset_index(name="Trades")
        st.altair_chart(alt.Chart(sides).mark_bar().encode(x="side:N",y="Trades:Q",color=alt.Color("status:N",scale=alt.Scale(domain=["TP2","SL"],range=["#16a34a","#dc2626"])),tooltip=["side","status","Trades"]),use_container_width=True)
    st.subheader("Strategy rankings")
    st.dataframe(df,hide_index=True,width="stretch")
    chart=df.dropna(subset=[sort]).head(20)
    if not chart.empty: st.bar_chart(chart.set_index("Strategy")[sort])
    st.download_button("Download filtered strategy results",df.to_csv(index=False),"filtered_strategies.csv","text/csv")
    trades=raw_trades.copy()
    if "status" in trades: trades["status"]=trades.status.replace({"TP2":"PASS","SL":"FAIL"})
    st.subheader("Trade history")
    if trades.empty or "Configuration" not in trades:
        st.info("No saved trades.")
        return
    trades=trades[trades.Configuration.isin(df.Strategy)]
    if view!="Combined" and "side" in trades: trades=trades[trades.side==("Long" if view=="BUY" else "Short")]
    a,b,c=st.columns(3)
    ids=a.multiselect("Trade strategy",sorted(trades.Configuration.unique()))
    sides=b.multiselect("Direction",sorted(trades.side.dropna().unique()) if "side" in trades else [])
    outcomes=c.multiselect("Trade outcome",sorted(trades.status.dropna().unique()) if "status" in trades else [])
    if ids: trades=trades[trades.Configuration.isin(ids)]
    if sides: trades=trades[trades.side.isin(sides)]
    if outcomes: trades=trades[trades.status.isin(outcomes)]
    if "signal_close" in trades:
        trades=trades.assign(SignalUTC=pd.to_datetime(trades.signal_close,unit="s",utc=True,errors="coerce"))
        valid=trades.SignalUTC.dropna()
        if not valid.empty:
            dates=st.date_input("Trade signal date range (UTC)",(valid.min().date(),valid.max().date()))
            if len(dates)==2: trades=trades[trades.SignalUTC.dt.date.between(*dates)]
    audit=trades.copy()
    audit["Direction"]=audit.get("side",pd.Series(index=audit.index,dtype=str)).replace({"Long":"BUY","Short":"SELL"})
    for source,label in [("reference_entry","Reference Entry"),("stop","Stop Loss"),("tp2_price","Take Profit (TP2)")]:
        audit[label]=pd.to_numeric(audit.get(source,pd.Series(index=audit.index,dtype=float)),errors="coerce")
    audit["Entry Reason"]=audit.get("entry_reason",pd.Series(index=audit.index,dtype=str)).fillna("Not recorded")
    first=["Configuration","Direction","SignalUTC","Reference Entry","Stop Loss","Take Profit (TP2)","Entry Reason","status","net_r"]
    ordered=[c for c in first if c in audit]+[c for c in audit if c not in first]
    audit=audit[ordered]
    st.caption("Reference Entry is the signal price, not necessarily the actual fill. Missing historical values remain blank.")
    st.dataframe(audit,hide_index=True,width="stretch",column_config={c:st.column_config.NumberColumn(c,format="%.2f") for c in ["Reference Entry","Stop Loss","Take Profit (TP2)"]})
    st.download_button("Download filtered trades",audit.to_csv(index=False),"filtered_trades.csv","text/csv")
