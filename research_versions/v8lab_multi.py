from research_versions import v8lab_adaptive

def run(frame,found,step,start,end,tf,report_dir,check_cancel):
    import streamlit as st
    st.caption('V8 pilot: integrity-gated adaptive research, VWAP proxies and optional candle delta. Trade-level order flow not yet integrated.')
    return v8lab_adaptive.run(frame,found,step,start,end,tf,report_dir,check_cancel,stage_override=6)
