import json,time,os,sys,sqlite3,subprocess
from pathlib import Path
import pandas as pd
import streamlit as st

def monitor():
    st.header("Background Job Monitor")
    root=Path.home()/".btc_intelligence_v1"/"jobs"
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
        stale=time.time()-status.get("heartbeat",job.stat().st_mtime)>120
        if (not active or stale) and meta["Status"]!="Finished" and (p/"candles.pkl").exists():
            if st.button("Resume / retry unfinished tasks",key="resume_"+p.name):
                try:
                    with sqlite3.connect(p/"coordinator_lock.sqlite3",timeout=0) as lock:
                        lock.execute("BEGIN EXCLUSIVE")
                        (p/"stop").unlink(missing_ok=True)
                    flags={"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS} if os.name=="nt" else {"start_new_session":True}
                    with (p/"worker.log").open("ab") as log:
                        proc=subprocess.Popen([sys.executable,str(Path(__file__).with_name("background_job.py")),str(p)],stdin=subprocess.DEVNULL,stdout=log,stderr=log,**flags)
                    (p/"pid").write_text(str(proc.pid))
                    st.info("Resume requested. Monitor the heartbeat and worker log.")
                except (OSError,sqlite3.Error) as exc: st.warning(f"Unable to resume: {exc}")
        if active and st.button("Request stop",key="stop_"+p.name):
            (p/"stop").touch()
            st.info("Stop requested. Running batches will finish before stopping.")
        if status["states"]: st.dataframe(pd.DataFrame(status["states"]),hide_index=True,width="stretch")
        log=p/"worker.log"
        if log.exists():
            with log.open("rb") as f:
                f.seek(max(0,log.stat().st_size-8000))
                tail=f.read().decode(errors="replace")
            if tail:
                with st.expander("Worker log"): st.code(tail)
    refresh()
