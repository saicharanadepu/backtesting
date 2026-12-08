import json,time
from pathlib import Path
import pandas as pd
import streamlit as st

def monitor():
    st.header("Background Job Monitor")
    root=Path.home()/".btc_backtesting"/"jobs"
    jobs=sorted(root.glob("*/job.json"),key=lambda p:p.stat().st_mtime,reverse=True)
    if not jobs:
        st.info("No background jobs submitted.")
        return
    job=st.selectbox("Execution",jobs,format_func=lambda p:p.parent.name)
    p=job.parent
    @st.fragment(run_every="3s")
    def refresh():
        cfg=json.loads(job.read_text())
        try: status=json.loads((p/"status.json").read_text())
        except (OSError,ValueError): status={"meta":cfg["meta"],"states":[],"finished":0}
        meta=status["meta"]
        st.write(meta)
        st.progress(status["finished"]/max(1,len(cfg["ids"])),text=f'{status["finished"]}/{len(cfg["ids"])} configurations finished')
        active=meta["Status"] in ("Queued","Running","Stopping")
        if active and time.time()-status.get("heartbeat",job.stat().st_mtime)>120:
            st.warning("No recent heartbeat. Worker may have stopped or may still be starting. Check log.")
        if active and st.button("Request stop",key="stop_"+p.name):
            (p/"stop").touch()
            st.info("Stop requested. Running batches will finish before stopping.")
        if status["states"]: st.dataframe(pd.DataFrame(status["states"]),hide_index=True,use_container_width=True)
        log=p/"worker.log"
        if log.exists():
            with log.open("rb") as f:
                f.seek(max(0,log.stat().st_size-8000))
                tail=f.read().decode(errors="replace")
            if tail:
                with st.expander("Worker log"): st.code(tail)
    refresh()
