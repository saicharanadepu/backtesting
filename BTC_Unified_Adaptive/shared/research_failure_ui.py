"""Read saved baseline diagnostics; do not infer causes or configuration attribution."""
from pathlib import Path
import json
import pandas as pd
import streamlit as st

def render_failure_intelligence():
    st.header("Failure intelligence")
    root=Path.home()/".btc_intelligence_v1"/"geometry_reports"
    files=sorted(root.rglob("geometry_trade_diagnostics_*.csv"))
    if not files:
        st.info("No saved trade diagnostics.")
        return
    path=st.selectbox("Saved diagnostic report",files,format_func=lambda p:str(p.relative_to(root)),key="rf_file")
    try:
        d=pd.read_csv(path)
    except (OSError,pd.errors.EmptyDataError,pd.errors.ParserError) as exc:
        st.warning(str(exc)); return
    required={"pattern","side","method","status","diagnostic_flags"}
    if not required.issubset(d.columns):
        st.warning("Report lacks required diagnostic fields."); return
    st.caption("One saved report only. Existing diagnostics cover V8 stop-version trades; they are not linked to adaptive configuration IDs.")
    for field,label in (("pattern","Strategy"),("side","Direction"),("method","Entry method")):
        values=sorted(d[field].dropna().unique(),key=str)
        if not values: return
        choice=st.selectbox(label,["All"]+values,format_func=lambda v:{1:"BUY",-1:"SELL"}.get(v,str(v)) if field=="side" else str(v),key="rf_"+field)
        if choice!="All": d=d[d[field]==choice]
    sl=d[d.status=="SL"].copy()
    a,b,c=st.columns(3)
    a.metric("Trade records",len(d))
    b.metric("Stop-loss exits",len(sl))
    c.metric("Timeout exits",int((d.status=="TIMEOUT").sum()))
    st.caption("Stop-loss exits are not the same as all negative net-R outcomes. Multiple flags can overlap.")
    if sl.empty:
        st.info("No stop-loss exits for this selection."); return
    flags=sl.diagnostic_flags.fillna("").str.split(";").explode()
    flags=flags[flags!=""]
    counts=flags.value_counts().rename_axis("indicator").reset_index(name="count")
    counts["pct_of_sl"]=100*counts["count"]/len(sl)
    st.dataframe(counts,hide_index=True)
    if not counts.empty: st.bar_chart(counts.set_index("indicator")["pct_of_sl"])
    st.subheader("Target reached after stop")
    rows=[]
    for n in (5,10,20,50):
        key=f"target_after_exit_{n}"
        if key not in sl: continue
        x=sl[key].astype(str).str.lower()
        known=x.isin(["true","false"])
        hits=int((x=="true").sum())
        rows.append(dict(bars=n,observable=int(known.sum()),hits=hits,pct=100*hits/known.sum() if known.any() else None))
    if rows:
        st.dataframe(pd.DataFrame(rows),hide_index=True)
    st.caption("Post-stop observations are hindsight diagnostics, never entry signals. Incomplete future windows are excluded.")
    for key in ("mfe_before_exit_r","mae_before_exit_r","bars_held"):
        if key in sl:
            x=pd.to_numeric(sl[key],errors="coerce").dropna()
            if len(x): st.write(key, "median:",round(float(x.median()),3))
    st.subheader("Failed trade explorer")
    selected=st.selectbox("Diagnostic indicator",["All"]+counts.indicator.tolist(),key="rf_flag")
    view=sl if selected=="All" else sl[sl.diagnostic_flags.fillna("").str.split(";").apply(lambda x:selected in x)]
    st.dataframe(view,hide_index=True)
    st.download_button("Download selected failed trades",view.to_csv(index=False),"failed_trade_diagnostics.csv",key="rf_trades")
    st.download_button("Download diagnostic summary",counts.to_csv(index=False),"failure_summary.csv",key="rf_summary")
    st.caption("False sweeps, premature entries and weak displacement require additional explicit detectors; current flags do not establish these causes.")
