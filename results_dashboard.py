"""Saved backtest results and filterable research dashboard."""
import json
import os
import tempfile
from pathlib import Path
import pandas as pd
import streamlit as st

ROOT = Path.home() / ".btc_backtesting" / "reports"

def save_report(run_id, meta, results, trades):
    ROOT.mkdir(parents=True, exist_ok=True)
    payload = dict(meta=meta, results=results, trades=trades)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=ROOT, delete=False) as f:
        tmp=Path(f.name)
        json.dump(payload,f,default=str)
    try: os.replace(tmp,ROOT/(run_id+".json"))
    finally: tmp.unlink(missing_ok=True)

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
            runs.append((p.stem,obj))
        except (OSError,ValueError): continue
    if not runs:
        st.warning("No readable reports.")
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
    st.write(obj["meta"])
    df=pd.DataFrame(obj["results"])
    if df.empty:
        st.info("No finished configurations yet.")
        return
    view=st.radio("Performance direction",["Combined","BUY","SELL"],horizontal=True)
    raw_trades=pd.DataFrame(obj["trades"])
    if view!="Combined":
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
    minimum=b.number_input("Minimum resolved trades",0,500,0)
    wr=c.slider("Minimum win rate (%)",0,100,0)
    a,b,c=st.columns(3)
    search=a.text_input("Strategy ID contains")
    profitable=b.checkbox("Positive Net R only")
    target=c.checkbox("500 trades reached only")
    if states: df=df[df.State.isin(states)]
    if minimum: df=df[df.Resolved>=minimum]
    if wr: df=df[df["Win rate %"]>=wr]
    if search: df=df[df.Strategy.str.contains(search,case=False,regex=False)]
    if profitable: df=df[df["Net R"]>0]
    if target: df=df[df.Resolved>=500]
    sort=st.selectbox("Rank by",["Net R","Win rate %","Resolved","Wins","Losses"])
    df=df.sort_values(sort,ascending=False,na_position="last")
    n=df.Resolved.sum(); wins=df.Wins.sum()
    cols=st.columns(5)
    for col,label,val in zip(cols,["Configurations","Resolved trades","Wins","Losses","Weighted win rate"],[len(df),int(n),int(wins),int(df.Losses.sum()),f"{100*wins/n:.2f}%" if n else "N/A"]): col.metric(label,val)
    st.caption("Weighted win rate = total TP2 outcomes / total SL and TP2 outcomes. Configurations may overlap; results are not portfolio returns.")
    st.dataframe(df,hide_index=True,width="stretch")
    chart=df.dropna(subset=[sort]).head(20)
    if not chart.empty: st.bar_chart(chart.set_index("Strategy")[sort])
    st.download_button("Download filtered strategy results",df.to_csv(index=False),"filtered_strategies.csv","text/csv")
    trades=pd.DataFrame(obj["trades"])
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
    st.dataframe(trades,hide_index=True,width="stretch")
    st.download_button("Download filtered trades",trades.to_csv(index=False),"filtered_trades.csv","text/csv")
