import pandas as pd
import streamlit as st
from local_geometry_entries import simulate_entries
from local_geometry_validation import metrics
from trade_execution_policy import enforce

def run_baseline(found,frame,start,end,tf,report_dir,check_cancel):
    check_cancel()
    indexed=found.reset_index(drop=True).copy()
    names=indexed["pattern"].to_dict()
    indexed["pattern"]=indexed.index.astype(str)
    trades=simulate_entries(frame,indexed)
    trades["formation_id"]=trades["pattern"].astype(int)
    trades["pattern"]=trades["formation_id"].map(names)
    trades=trades[(trades.signal_at>=start)&(trades.entry_at<end)].copy()
    trades.loc[trades.exit_at>=end,"status"]="CENSORED"
    trades.loc[trades.status=="CENSORED","net_r"]=float("nan")
    rows=[]
    for (pattern,method,side),g in trades.groupby(["pattern","method","side"]):
        check_cancel()
        independent,_=enforce(g)
        rows.append(dict(pattern=pattern,method=method,side=side,timeframe=tf,total_trades=len(independent),**metrics(independent)))
    summary=pd.DataFrame(rows)
    summary.to_csv(report_dir/"all_patterns_summary.csv",index=False)
    if not trades.empty:
        combined,audit=enforce(trades)
        pd.DataFrame([dict(timeframe=tf,total_trades=len(combined),**metrics(combined))]).to_csv(report_dir/"all_patterns_combined_summary.csv",index=False)
        st.write("Combined baseline — one active position per timeframe")
        st.dataframe(pd.DataFrame([metrics(combined)]))
    st.write("Independent pattern and entry-method performance")
    st.dataframe(summary,use_container_width=True)
