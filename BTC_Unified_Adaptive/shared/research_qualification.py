"""Record fixed-candidate evaluation; never authorize live trading."""
import json
import pandas as pd
from research_capture import capture_training
from research_registry import ResearchRegistry, canonical

def capture_validation(report,tf,scope,stage,registry=None):
    if report.empty: return 0
    if stage not in ("holdout","final"): raise ValueError("Invalid evaluation stage")
    # Candidate IDs are local to the frozen CSV, not configuration parameters.
    rows=report.drop(columns=["candidate_id"],errors="ignore").rename(columns={"status":"qualification"})
    return capture_training(rows,tf,dict(scope,stage=stage),"V20-V22",registry)

def render_qualification():
    import streamlit as st
    st.header("Validation and qualification")
    runs=ResearchRegistry().results()
    rows=[]
    for r in runs:
        if r["status"]!="completed": continue
        s=json.loads(r["scope"])
        if s.get("stage") not in ("training","holdout","final","legacy_training"): continue
        m=json.loads(r["metrics"] or "{}")
        rows.append(dict(strategy=r["strategy"],timeframe=r["timeframe"],side=r["side"],
            configuration=r["config_id"],version=r["version"],stage=s["stage"],
            start=s["start"],end=s["end"],dataset=s["dataset_hash"],engine=s["engine_version"],
            closed=m.get("closed"),win_pct=m.get("win_rate"),net_r=m.get("net_r"),
            profit_factor=m.get("profit_factor"),drawdown_r=m.get("drawdown_r"),
            result=m.get("qualification"),execution=r["id"]))
    if not rows:
        st.info("No saved qualification evidence."); return
    d=pd.DataFrame(rows)
    for key in ("strategy","timeframe","side"):
        value=st.selectbox(key.title(),["All"]+sorted(d[key].unique()),key="rq_"+key)
        if value!="All": d=d[d[key]==value]
    st.dataframe(d,hide_index=True)
    st.caption("Existing evaluator thresholds: at least 100 closed outcomes, positive net R and profit factor >= 1.2. Legacy training is not independent validation.")
    st.subheader("Qualification evidence by configuration")
    evidence=[]
    for cid,g in d.groupby("configuration"):
        for engine,h in g.groupby("engine"):
            train=h[(h.stage=="training")&(h.result=="TRAINING_PASS")]
            hold=h[(h.stage=="holdout")&(h.result=="PASS")]
            final=h[(h.stage=="final")&(h.result=="PASS")]
            # Conservative: require one exact unambiguous chronological chain.
            state="RESEARCH_ONLY"
            if len(train)==1: state="TRAINING_PASS"
            if len(train)==len(hold)==1 and train.iloc[0].end<=hold.iloc[0].start:
                state="HOLDOUT_PASS"
                if len(final)==1 and hold.iloc[0].end<=final.iloc[0].start:
                    state="REVIEW_REQUIRED_BEFORE_PAPER_TRADING"
            evidence.append(dict(configuration=cid,engine=engine,timeframe=h.iloc[0].timeframe,side=h.iloc[0].side,state=state))
    st.dataframe(pd.DataFrame(evidence),hide_index=True)
    st.caption("Evidence status only: dataset continuity, frozen candidate provenance, untouched final period and paper-trading results require review. No live approval or automatic promotion.")
    st.download_button("Download qualification evidence",d.to_csv(index=False),"qualification_evidence.csv",key="rq_export")
