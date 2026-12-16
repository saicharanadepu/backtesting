import json
import numpy as np
import os
import tempfile
import uuid
from pathlib import Path
import pandas as pd
import streamlit as st

def run_pipeline(found,frame,step,start,end,tf,report_dir=None,check_cancel=lambda: None,pattern=None):
    st.session_state.pop("geometry_diagnostics",None)
    st.session_state.pop("geometry_optimization",None)
    st.session_state.pop("geometry_adaptive",None)
    for key in ("adaptive_holdout","adaptive_final","adaptive_shortlist","adaptive_capital"):
        st.session_state.pop(key,None)
    from local_geometry_entries import simulate_entries,summarize_entries,compare_risk,compare_volume,compare_structure,advanced_structure
    from local_geometry_validation import freeze,validate
    output=Path.home()/".btc_intelligence_v1"/"geometry_reports"
    if pattern:
        import hashlib
        output=output/"pattern_registries"/hashlib.sha256(pattern.encode()).hexdigest()[:16]
    output.mkdir(parents=True,exist_ok=True)
    if frame.empty or frame.timestamp.min()>start or frame.timestamp.max()+step<end:
        raise ValueError("Incomplete candle coverage for selected period")
    reports=Path(report_dir) if report_dir is not None else output
    reports.mkdir(parents=True,exist_ok=True)
    progress=st.progress(0)
    status=st.empty()
    def stage(n,label):
        check_cancel()
        progress.progress(n/9)
        status.write(label)
    def save(name,df):
        target=reports/(name+".csv") if name.endswith("_"+tf) else reports/(name+"_"+tf+".csv")
        temp=target.with_name(target.name+"."+uuid.uuid4().hex+".tmp")
        try:
            df.to_csv(temp,index=False)
            os.replace(temp,target)
        finally:
            temp.unlink(missing_ok=True)
    stage(0,"V8 · Entry simulation")
    trades=simulate_entries(frame,found); summary=summarize_entries(trades)
    st.session_state["geometry_trade_review"]=(trades,summary)
    save("geometry_entry_trades",trades); save("geometry_entry_summary",summary)
    # Register baseline immediately, even if later optimization is interrupted.
    from research_capture import capture_training,frame_digest
    from local_geometry_validation import metrics
    import hashlib
    engine_files=("local_geometry_optimization.py","local_geometry_entries.py","local_geometry_validation.py","local_pattern_geometry.py")
    engine_version=hashlib.sha256(b"".join(Path(__file__).with_name(p).read_bytes() for p in engine_files)).hexdigest()
    baseline_scope=dict(dataset_hash=frame_digest(frame,found),start=start,end=end,engine_version=engine_version,stage="training",asset="BTC")
    baseline_rows=[]
    eligible=trades[(trades.signal_at>=start)&(trades.exit_at<end)]
    for (name,method,side),g in eligible.groupby(["pattern","method","side"]):
        baseline_rows.append(dict(pattern=name,method=method,side=int(side),buffer_atr=.25,nearest=False,rr=2.,fee=.001,slippage=.0005,horizon=80,qualification="BASELINE",**metrics(g)))
    capture_training(pd.DataFrame(baseline_rows),tf,baseline_scope,"V8-BASELINE")
    from adaptive_entry_selection import adaptive_entries
    adaptive_cache={}
    adaptive_ledger,entry_decisions=adaptive_entries(frame,found,simulation_cache=adaptive_cache)
    save("adaptive_entry_decisions",entry_decisions)
    save("adaptive_entry_trades",adaptive_ledger)
    adaptive_rows=[]
    if not adaptive_ledger.empty:
        eligible_adaptive=adaptive_ledger[(adaptive_ledger.signal_at>=start)&(adaptive_ledger.exit_at<end)]
        for (name,side),g in eligible_adaptive.groupby(["pattern","side"]):
            adaptive_rows.append(dict(pattern=name,method="Adaptive",side=int(side),rvol_min=1.2,body_min=.5,momentum_min=.25,buffer_atr=.25,rr=2.,qualification="EXPERIMENTAL",**metrics(g)))
    capture_training(pd.DataFrame(adaptive_rows),tf,baseline_scope,"ADAPTIVE-ENTRY-V1")
    from hashlib import sha256
    from pathlib import Path as AdaptivePath
    adaptive_hash=sha256((AdaptivePath(__file__).with_name("adaptive_entry_selection.py").read_bytes())).hexdigest()
    v2_ledger,v2_decisions=adaptive_entries(frame,found,regime_policy=True,simulation_cache=adaptive_cache)
    save("adaptive_v2_decisions",v2_decisions)
    save("adaptive_v2_trades",v2_ledger)
    v2_rows=[]
    if not v2_ledger.empty:
        eligible_v2=v2_ledger[(v2_ledger.signal_at>=start)&(v2_ledger.exit_at<end)]
        for (name,side),g in eligible_v2.groupby(["pattern","side"]):
            v2_rows.append(dict(pattern=name,method="Adaptive V2",side=int(side),rvol_min=1.2,body_min=.5,momentum_min=.25,buffer_atr=.25,rr=2.,ema_fast=20,ema_slow=50,regime_atr=.25,policy_hash=adaptive_hash,qualification="EXPERIMENTAL",**metrics(g)))
    capture_training(pd.DataFrame(v2_rows),tf,baseline_scope,"ADAPTIVE-ENTRY-V2")
    comparison=[]
    for version,ledger in (("V1",adaptive_ledger),("V2",v2_ledger)):
        if not ledger.empty:
            scoped=ledger[(ledger.signal_at>=start)&(ledger.exit_at<end)]
            for (name,side),g in scoped.groupby(["pattern","side"]):
                comparison.append(dict(version=version,pattern=name,side=int(side),**metrics(g)))
    save("adaptive_version_comparison",pd.DataFrame(comparison))
    from adaptive_failure_diagnostics import diagnose
    for label,ledger in (("v1",adaptive_ledger),("v2",v2_ledger)):
        scoped=ledger if ledger.empty else ledger[(ledger.signal_at>=start)&(ledger.exit_at<end)]
        detail,summary=diagnose(scoped)
        save("adaptive_"+label+"_failure_details",detail)
        save("adaptive_"+label+"_failure_summary",summary)

    # Bounded training-only sweep. No automatic promotion to validated strategy.
    from itertools import product
    checkpoint_dir=output/"adaptive_checkpoints"
    checkpoint_dir.mkdir(parents=True,exist_ok=True)
    checkpoint_code=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    def checkpoint_path(version,settings):
        identity=dict(scope=baseline_scope,timeframe=tf,policy=adaptive_hash,workflow=checkpoint_code,version=version,settings=settings)
        return checkpoint_dir/(hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()+".json")
    def read_batch(path):
        try:
            payload=json.loads(path.read_text())
            return payload["rows"] if payload.get("complete") is True and isinstance(payload.get("rows"),list) else None
        except (OSError,ValueError,KeyError,TypeError):
            return None
    def write_batch(path,batch):
        from research_capture import clean
        rows=[{k:clean(v) for k,v in row.items()} for row in batch]
        temp=path.with_name(path.name+"."+uuid.uuid4().hex+".tmp")
        try:
            temp.write_text(json.dumps(dict(complete=True,rows=rows),allow_nan=False))
            os.replace(temp,path)
        finally:
            temp.unlink(missing_ok=True)
    tuning_rows=[]
    tuning_settings=list(product((1.0,1.2,1.5),(.4,.6),(.25,.5)))
    for rv,body,mom in tuning_settings:
        check_cancel()
        checkpoint=checkpoint_path("ADAPTIVE-ENTRY-V2-TUNING",[rv,body,mom])
        cached=read_batch(checkpoint)
        if cached is not None:
            capture_training(pd.DataFrame(cached),tf,baseline_scope,"ADAPTIVE-ENTRY-V2-TUNING")
            tuning_rows.extend(cached)
            continue
        tuned,_=adaptive_entries(frame,found,rvol_min=rv,body_min=body,momentum_min=mom,regime_policy=True,simulation_cache=adaptive_cache)
        if tuned.empty:
            write_batch(checkpoint,[])
            continue
        scoped=tuned[(tuned.signal_at>=start)&(tuned.exit_at<end)]
        batch=[]
        for (name,side),g in scoped.groupby(["pattern","side"]):
            batch.append(dict(pattern=name,method="Adaptive V2",side=int(side),rvol_min=rv,body_min=body,momentum_min=mom,buffer_atr=.25,rr=2.,ema_fast=20,ema_slow=50,regime_atr=.25,policy_hash=adaptive_hash,qualification="EXPERIMENTAL",**metrics(g)))
        capture_training(pd.DataFrame(batch),tf,baseline_scope,"ADAPTIVE-ENTRY-V2-TUNING")
        write_batch(checkpoint,batch)
        tuning_rows.extend(batch)
    save("adaptive_v2_threshold_training",pd.DataFrame(tuning_rows))
    stop_rows=[]
    for buffer,cap,nearest in product((.1,.25,.5),(2.,4.),(False,True)):
        check_cancel()
        checkpoint=checkpoint_path("ADAPTIVE-ENTRY-V2-STOP",[buffer,cap,nearest])
        cached=read_batch(checkpoint)
        if cached is not None:
            capture_training(pd.DataFrame(cached),tf,baseline_scope,"ADAPTIVE-ENTRY-V2-STOP")
            stop_rows.extend(cached)
            continue
        ledger,_=adaptive_entries(frame,found,regime_policy=True,buffer=buffer,max_risk=cap,nearest=nearest,simulation_cache=adaptive_cache)
        if ledger.empty:
            write_batch(checkpoint,[])
            continue
        scoped=ledger[(ledger.signal_at>=start)&(ledger.exit_at<end)]
        batch=[]
        for (name,side),g in scoped.groupby(["pattern","side"]):
            batch.append(dict(pattern=name,method="Adaptive V2",side=int(side),rvol_min=1.2,body_min=.5,momentum_min=.25,buffer_atr=buffer,max_risk_atr=cap,nearest=nearest,rr=2.,ema_fast=20,ema_slow=50,regime_atr=.25,policy_hash=adaptive_hash,qualification="EXPERIMENTAL",**metrics(g)))
        capture_training(pd.DataFrame(batch),tf,baseline_scope,"ADAPTIVE-ENTRY-V2-STOP")
        write_batch(checkpoint,batch)
        stop_rows.extend(batch)
    save("adaptive_v2_stop_training",pd.DataFrame(stop_rows))
    # V3 is a separate executable experiment, not a replacement for research signals.
    v3,v3_audit=adaptive_entries(frame,found,regime_policy=True,execution_policy=True,simulation_cache=adaptive_cache)
    save("adaptive_v3_trades",v3)
    save("adaptive_v3_decisions",v3_audit)
    v3_rows=[]
    if not v3.empty:
        scoped=v3[(v3.signal_at>=start)&(v3.exit_at<end)]
        for (name,side),g in scoped.groupby(["pattern","side"]):
            v3_rows.append(dict(pattern=name,method="Adaptive V3",side=int(side),rvol_min=1.2,body_min=.5,momentum_min=.25,buffer_atr=.25,rr=2.,execution_policy="single_position",policy_hash=adaptive_hash,qualification="EXPERIMENTAL",**metrics(g)))
        detail,summary=diagnose(scoped)
        save("adaptive_v3_failure_details",detail)
        save("adaptive_v3_failure_summary",summary)
    capture_training(pd.DataFrame(v3_rows),tf,baseline_scope,"ADAPTIVE-ENTRY-V3")
    from adaptive_trailing import replay
    trail_hash=hashlib.sha256(Path(__file__).with_name("adaptive_trailing.py").read_bytes()).hexdigest()
    trail_rows=[]
    for mode in ("breakeven","atr","structure","progressive"):
        check_cancel()
        trail=replay(frame,v3,mode)
        save("adaptive_v4_"+mode+"_trades",trail)
        if trail.empty: continue
        scoped=trail[(trail.signal_at>=start)&(trail.exit_at<end)]
        batch=[]
        for (name,side),g in scoped.groupby(["pattern","side"]):
            batch.append(dict(pattern=name,method="Adaptive V4",side=int(side),trail_mode=mode,entry_policy="matched_v3",rr=2.,fee=.001,slippage=.0005,horizon=80,policy_hash=adaptive_hash,trail_hash=trail_hash,qualification="EXPERIMENTAL",**metrics(g)))
        capture_training(pd.DataFrame(batch),tf,baseline_scope,"ADAPTIVE-ENTRY-V4")
        trail_rows.extend(batch)
    save("adaptive_v4_trailing_comparison",pd.DataFrame(trail_rows))
    from adaptive_entry_v5 import adaptive_entries as entries_v5
    v5_hash=hashlib.sha256(Path(__file__).with_name("adaptive_entry_v5.py").read_bytes()).hexdigest()
    v5_rows=[]
    for mode in ("control","sweep","displacement","volume","structure","combined"):
        check_cancel()
        ledger,audit=entries_v5(frame,found,regime_policy=True,execution_policy=True,simulation_cache=adaptive_cache,filter_mode=mode,start_at=start)
        save("adaptive_v5_"+mode+"_trades",ledger)
        save("adaptive_v5_"+mode+"_decisions",audit)
        batch=[]
        if not ledger.empty:
            scoped=ledger[(ledger.signal_at>=start)&(ledger.exit_at<end)]
            for (name,side),group in scoped.groupby(["pattern","side"]):
                batch.append(dict(pattern=name,method="Adaptive V5",side=int(side),filter_mode=mode,rr=2.,buffer_atr=.25,policy_hash=v5_hash,qualification="EXPERIMENTAL",**metrics(group)))
            detail,summary=diagnose(scoped)
            save("adaptive_v5_"+mode+"_failure_details",detail)
            save("adaptive_v5_"+mode+"_failure_summary",summary)
        capture_training(pd.DataFrame(batch),tf,baseline_scope,"ADAPTIVE-ENTRY-V5")
        v5_rows.extend(batch)
    save("adaptive_v5_entry_comparison",pd.DataFrame(v5_rows))

    from adaptive_entry_v6 import adaptive_entries as entries_v6
    v6_hash=hashlib.sha256(b"".join(Path(__file__).with_name(p).read_bytes() for p in ("adaptive_entry_v6.py","common_pattern_confirmations.py","adaptive_trailing.py","trade_execution_policy.py"))).hexdigest()
    v6_rows=[]
    # Direction-isolated experiments; not a combined portfolio.
    candidates_v6=[(1,"structure",n,.1,5,b) for n in (10,20,30) for b in (0.,.1,.25)]
    candidates_v6 += [(-1,"sweep",20,d,a,0.) for d in (.05,.1,.2) for a in (3,5,8)]
    for direction,mode,lookback,depth,age,breakout_buffer in candidates_v6:
        check_cancel()
        tag=f"{direction}_{mode}_{lookback}_{depth}_{age}_{breakout_buffer}"
        ledger,audit=entries_v6(frame,found,regime_policy=True,execution_policy=True,simulation_cache=adaptive_cache,filter_mode=mode,start_at=start,direction=direction,lookback=lookback,depth=depth,age=age,breakout_buffer=breakout_buffer)
        save("adaptive_v6_"+tag+"_decisions",audit)
        for exit_mode in ("fixed","structure"):
            check_cancel()
            result=ledger.copy() if exit_mode=="fixed" else replay(frame,ledger,"structure")
            save("adaptive_v6_"+tag+"_"+exit_mode+"_trades",result)
            batch=[]
            if not result.empty:
                scoped=result[(result.signal_at>=start)&(result.exit_at<end)]
                for (name,side),group in scoped.groupby(["pattern","side"]):
                    batch.append(dict(pattern=name,method="Adaptive V6",side=int(side),filter_mode=mode,lookback=lookback,sweep_depth=depth,sweep_age=age,breakout_buffer=breakout_buffer,exit_mode=exit_mode,execution_scope="direction_only_matched_fixed_entries",rr=2.,buffer_atr=.25,policy_hash=v6_hash,qualification="EXPERIMENTAL",**metrics(group)))
                detail,summary=diagnose(scoped)
                save("adaptive_v6_"+tag+"_"+exit_mode+"_failures",detail)
                from common_trade_failure import investigate
                evidence,proposals=investigate(frame,scoped,audit,end)
                save("adaptive_v6_"+tag+"_"+exit_mode+"_learning_evidence",evidence)
                save("adaptive_v6_"+tag+"_"+exit_mode+"_learning_proposals",proposals)

            if not batch:
                for name in found.pattern.unique():
                    batch.append(dict(pattern=name,method="Adaptive V6",side=direction,filter_mode=mode,lookback=lookback,sweep_depth=depth,sweep_age=age,breakout_buffer=breakout_buffer,exit_mode=exit_mode,execution_scope="direction_only_matched_fixed_entries",rr=2.,buffer_atr=.25,policy_hash=v6_hash,qualification="EXPERIMENTAL",closed=0,wins=0,losses=0,net_r=0.))
            capture_training(pd.DataFrame(batch),tf,baseline_scope,"ADAPTIVE-ENTRY-V6")
            v6_rows.extend(batch)
    save("adaptive_v6_comparison",pd.DataFrame(v6_rows))
    from common_trade_failure import investigate
    # Targeted risk and momentum experiments around the two predeclared V6 candidates.
    learning_rows=[]
    learning_hash=hashlib.sha256((v6_hash+hashlib.sha256(Path(__file__).with_name("common_trade_failure.py").read_bytes()).hexdigest()).encode()).hexdigest()
    for direction,mode,lookback,depth,age,bb in ((1,"structure",30,.1,5,.25),(-1,"sweep",20,.05,5,0.)):
        for label,nearest,cap,buffer,momentum,rr in (("control",False,float("inf"),.25,.25,2.),("nearest",True,float("inf"),.25,.25,2.),("risk_cap",True,4.,.25,.25,2.),("momentum",False,float("inf"),.25,.5,2.),("buffer",True,float("inf"),.5,.25,2.),("target",False,float("inf"),.25,.25,1.5)):
            check_cancel()
            tag=f"{direction}_{label}"
            ledger,audit=entries_v6(frame,found,regime_policy=True,execution_policy=True,simulation_cache=adaptive_cache,filter_mode=mode,start_at=start,direction=direction,lookback=lookback,depth=depth,age=age,breakout_buffer=bb,nearest=nearest,max_risk=cap,buffer=buffer,momentum_min=momentum,rr=rr)
            save("adaptive_v7_"+tag+"_trades",ledger)
            save("adaptive_v7_"+tag+"_decisions",audit)
            scoped=ledger if ledger.empty else ledger[(ledger.signal_at>=start)&(ledger.exit_at<end)]
            evidence,proposals=investigate(frame,scoped,audit,end) if not scoped.empty else (pd.DataFrame(),pd.DataFrame())
            save("adaptive_v7_"+tag+"_learning_evidence",evidence)
            save("adaptive_v7_"+tag+"_learning_proposals",proposals)
            batch=[]
            for name in found.pattern.unique():
                group=scoped if scoped.empty else scoped[scoped.pattern==name]
                stats=dict(closed=0,wins=0,losses=0,net_r=0.) if group.empty else metrics(group)
                batch.append(dict(pattern=name,method="Adaptive V7",side=direction,experiment=label,filter_mode=mode,lookback=lookback,sweep_depth=depth,sweep_age=age,breakout_buffer=bb,nearest=nearest,max_risk_atr=cap if np.isfinite(cap) else "unlimited",buffer_atr=buffer,momentum_min=momentum,rr=rr,policy_hash=learning_hash,qualification="EXPERIMENTAL",**stats))
            capture_training(pd.DataFrame(batch),tf,baseline_scope,"ADAPTIVE-ENTRY-V7")
            learning_rows.extend(batch)
    learning=pd.DataFrame(learning_rows)
    if not learning.empty:
        controls=learning[learning.experiment=="control"][["pattern","side","net_r","closed"]].rename(columns={"net_r":"control_net_r","closed":"control_closed"})
        learning=learning.merge(controls,on=["pattern","side"],how="left")
        learning["delta_net_r"]=learning.net_r-learning.control_net_r
        learning["decision"]=np.where(learning.experiment=="control","CONTROL",np.where((learning.delta_net_r>0)&(learning.closed>=100),"HOLDOUT_CANDIDATE",np.where(learning.delta_net_r>0,"INSUFFICIENT_SAMPLE","RETAIN_CONTROL")))
    save("adaptive_v7_learning_comparison",learning)

    # V8: compare each method-specific gate independently against the retained side baseline.
    from adaptive_entry_v8 import adaptive_entries as entries_v8
    v8_hash=hashlib.sha256((v6_hash+hashlib.sha256(Path(__file__).with_name("adaptive_entry_v8.py").read_bytes()).hexdigest()).encode()).hexdigest()
    v8_rows=[]
    for direction,mode,lookback,depth,age,bb,nearest,cap in ((1,"structure",30,.1,5,.25,False,float("inf")),(-1,"sweep",20,.05,5,0.,True,4.)):
        for gate in ("control","early","breakout","retest","all"):
            check_cancel()
            tag=f"{direction}_{gate}"
            ledger,audit=entries_v8(frame,found,regime_policy=True,execution_policy=True,simulation_cache=adaptive_cache,filter_mode=mode,start_at=start,direction=direction,lookback=lookback,depth=depth,age=age,breakout_buffer=bb,nearest=nearest,max_risk=cap,gate=gate)
            save("adaptive_v8_"+tag+"_trades",ledger)
            save("adaptive_v8_"+tag+"_decisions",audit)
            scoped=ledger if ledger.empty else ledger[(ledger.signal_at>=start)&(ledger.exit_at<end)]
            evidence,proposals=investigate(frame,scoped,audit,end) if not scoped.empty else (pd.DataFrame(),pd.DataFrame())
            save("adaptive_v8_"+tag+"_learning_evidence",evidence)
            save("adaptive_v8_"+tag+"_learning_proposals",proposals)
            batch=[]
            for name in found.pattern.unique():
                group=scoped if scoped.empty else scoped[scoped.pattern==name]
                stats=dict(closed=0,wins=0,losses=0,net_r=0.) if group.empty else metrics(group)
                batch.append(dict(pattern=name,method="Adaptive V8",side=direction,experiment=gate,filter_mode=mode,lookback=lookback,sweep_depth=depth,sweep_age=age,breakout_buffer=bb,nearest=nearest,max_risk_atr=cap if np.isfinite(cap) else "unlimited",rr=2.,policy_hash=v8_hash,qualification="EXPERIMENTAL",**stats))
            capture_training(pd.DataFrame(batch),tf,baseline_scope,"ADAPTIVE-ENTRY-V8")
            v8_rows.extend(batch)
    v8=pd.DataFrame(v8_rows)
    if not v8.empty:
        controls=v8[v8.experiment=="control"][["pattern","side","net_r"]].rename(columns={"net_r":"control_net_r"})
        v8=v8.merge(controls,on=["pattern","side"],how="left")
        v8["delta_net_r"]=v8.net_r-v8.control_net_r
        v8["decision"]=np.where(v8.experiment=="control","CONTROL",np.where((v8.delta_net_r>0)&(v8.closed>=100),"HOLDOUT_CANDIDATE",np.where(v8.delta_net_r>0,"INSUFFICIENT_SAMPLE","RETAIN_CONTROL")))
    save("adaptive_v8_comparison",v8)

    from adaptive_entry_v9 import adaptive_entries as entries_v9
    v9_hash=hashlib.sha256(b"".join(Path(__file__).with_name(p).read_bytes() for p in ("adaptive_entry_v9.py","local_geometry_entries.py","common_pattern_confirmations.py","trade_execution_policy.py"))).hexdigest()
    v9_rows=[]
    for direction,mode,lookback,depth,age,bb,nearest,cap in ((1,"structure",30,.1,5,.25,False,float("inf")),(-1,"sweep",20,.05,5,0.,True,4.)):
        for experiment in ("control","early_reclaim","trend_retest","breakout_context"):
            check_cancel()
            tag=f"{direction}_{experiment}"
            ledger,audit=entries_v9(frame,found,regime_policy=True,execution_policy=True,simulation_cache=adaptive_cache,filter_mode=mode,start_at=start,direction=direction,lookback=lookback,depth=depth,age=age,breakout_buffer=bb,nearest=nearest,max_risk=cap,gate="control",experiment=experiment)
            save("adaptive_v9_"+tag+"_trades",ledger)
            save("adaptive_v9_"+tag+"_decisions",audit)
            scoped=ledger if ledger.empty else ledger[(ledger.signal_at>=start)&(ledger.exit_at<end)]
            evidence,proposals=investigate(frame,scoped,audit,end)
            save("adaptive_v9_"+tag+"_learning_evidence",evidence)
            save("adaptive_v9_"+tag+"_learning_proposals",proposals)
            flags=["base_ok","regime_allowed","legacy_filter_pass","method_gate_pass"]
            if not audit.empty and "accepted" in audit:
                rejected=audit[audit.accepted.eq(False)]
                counts=[]
                for (name,method),g in rejected.groupby(["pattern","method"]):
                    for flag in flags:
                        counts.append(dict(pattern=name,method=method,gate=flag,rejected=int(g[flag].eq(False).sum()),total_rejected=len(g)))
                save("adaptive_v9_"+tag+"_rejection_counts",pd.DataFrame(counts))
            if not scoped.empty:
                save("adaptive_v9_"+tag+"_method_outcomes",pd.DataFrame([dict(pattern=name,entry_method=method,**metrics(g)) for (name,method),g in scoped.groupby(["pattern","selected_method"])]))
            batch=[]
            for name in found.pattern.unique():
                group=scoped if scoped.empty else scoped[scoped.pattern==name]
                stats=dict(closed=0,wins=0,losses=0,net_r=0.) if group.empty else metrics(group)
                batch.append(dict(pattern=name,method="Adaptive V9",side=direction,experiment=experiment,filter_mode=mode,lookback=lookback,sweep_depth=depth,sweep_age=age,breakout_buffer=bb,nearest=nearest,max_risk_atr=cap if np.isfinite(cap) else "unlimited",rr=2.,policy_hash=v9_hash,qualification="EXPERIMENTAL",**stats))
            capture_training(pd.DataFrame(batch),tf,baseline_scope,"ADAPTIVE-ENTRY-V9")
            v9_rows.extend(batch)
    save("adaptive_v9_comparison",pd.DataFrame(v9_rows))

    from adaptive_entry_v10 import adaptive_entries as entries_v10
    from entry_quality_v10 import outcome_features,decision
    v10_hash=hashlib.sha256(b"".join(Path(__file__).with_name(p).read_bytes() for p in ("adaptive_entry_v10.py","entry_quality_v10.py","local_geometry_entries.py","common_pattern_confirmations.py","trade_execution_policy.py"))).hexdigest()
    v10_rows=[]
    for direction,mode,lookback,depth,age,bb,nearest,cap in ((1,"structure",30,.1,5,.25,False,float("inf")),(-1,"sweep",20,.05,5,0.,True,4.)):
        controls={}
        for family,rule in [(None,"none")]+[(f,q) for f in ("early","breakout","retest") for q in ("none","reclaim","acceleration","risk","room")]:
            check_cancel()
            tag=f"{direction}_{family or 'control'}_{rule}"
            ledger,audit=entries_v10(frame,found,regime_policy=True,execution_policy=True,simulation_cache=adaptive_cache,filter_mode=mode,start_at=start,direction=direction,lookback=lookback,depth=depth,age=age,breakout_buffer=bb,nearest=nearest,max_risk=cap,gate="control",quality_family=family,quality_rule=rule)
            save("adaptive_v10_"+tag+"_trades",ledger)
            save("adaptive_v10_"+tag+"_decisions",audit)
            scoped=ledger if ledger.empty else ledger[(ledger.signal_at>=start)&(ledger.exit_at<end)]
            save("adaptive_v10_"+tag+"_outcome_features",outcome_features(scoped))
            batch=[]
            for name in found.pattern.unique():
                group=scoped if scoped.empty else scoped[scoped.pattern==name]
                stats=dict(closed=0,wins=0,losses=0,net_r=0.,drawdown_r=0.,profit_factor=0.) if group.empty else metrics(group)
                if family is None: controls[name]=stats
                baseline=controls[name]
                qualification="CONTROL" if family is None else decision(stats,baseline)
                batch.append(dict(pattern=name,method="Adaptive V10",side=direction,quality_family=family or "control",quality_rule=rule,filter_mode=mode,lookback=lookback,sweep_depth=depth,sweep_age=age,breakout_buffer=bb,nearest=nearest,max_risk_atr=cap if np.isfinite(cap) else "unlimited",rr=2.,policy_hash=v10_hash,qualification=qualification,**stats))
            capture_training(pd.DataFrame(batch),tf,baseline_scope,"ADAPTIVE-ENTRY-V10")
            v10_rows.extend(batch)
    save("adaptive_v10_comparison",pd.DataFrame(v10_rows))

    from adaptive_entry_v11 import adaptive_entries as entries_v11
    from entry_quality_v11 import outcome_features as outcomes_v11,decision as decision_v11
    v11_hash=hashlib.sha256(b"".join(Path(__file__).with_name(p).read_bytes() for p in ("adaptive_entry_v11.py","entry_quality_v11.py","local_geometry_entries.py","common_pattern_confirmations.py","trade_execution_policy.py"))).hexdigest()
    v11_rows=[]
    v11_ledgers={}
    v11_evidence={}
    for direction,mode,lookback,depth,age,bb,nearest,cap in ((1,"structure",30,.1,5,.25,False,float("inf")),(-1,"sweep",20,.05,5,0.,True,4.)):
        controls={}
        for family,rule in [(None,"none"),("early","room"),("early","room_unknown"),("breakout","acceleration"),("combined",{"early":"room","breakout":"acceleration"}),("combined",{"early":"room_unknown","breakout":"acceleration"})]:
            check_cancel()
            tag=f"{direction}_{family or 'control'}_{len(v11_rows)}"
            ledger,audit=entries_v11(frame,found,regime_policy=True,execution_policy=True,simulation_cache=adaptive_cache,filter_mode=mode,start_at=start,direction=direction,lookback=lookback,depth=depth,age=age,breakout_buffer=bb,nearest=nearest,max_risk=cap,gate="control",quality_family=family,quality_rule=rule)
            save("adaptive_v11_"+tag+"_trades",ledger)
            save("adaptive_v11_"+tag+"_decisions",audit)
            scoped=ledger if ledger.empty else ledger[(ledger.signal_at>=start)&(ledger.exit_at<end)]
            save("adaptive_v11_"+tag+"_outcome_features",outcomes_v11(scoped))
            evidence,proposals=investigate(frame,scoped,audit,end)
            v11_ledgers[(direction,family or "control",json.dumps(rule,sort_keys=True))]=scoped
            v11_evidence[(direction,family or "control",json.dumps(rule,sort_keys=True))]=evidence
            save("adaptive_v11_"+tag+"_learning_evidence",evidence)
            save("adaptive_v11_"+tag+"_learning_proposals",proposals)
            if not scoped.empty and not audit.empty and "regime" in audit:
                context=audit.dropna(subset=["regime"]).drop_duplicates(["formation_id","signal_at","side","method"]).rename(columns={"method":"selected_method"})
                keys=["formation_id","signal_at","side","selected_method"]
                if "regime" in scoped.columns:
                    joined=scoped.copy()
                    joined["regime"]=joined["regime"].fillna("unknown")
                else:
                    joined=scoped.merge(context[keys+["regime"]],on=keys,how="left",validate="many_to_one")
                    joined["regime"]=joined["regime"].fillna("unknown")
                joined["year"]=pd.to_datetime(joined.signal_at,unit="s",utc=True).dt.year
                save("adaptive_v11_"+tag+"_regime_year",pd.DataFrame([dict(pattern=name,regime=regime,year=year,**metrics(g)) for (name,regime,year),g in joined.groupby(["pattern","regime","year"],dropna=False)]))
            batch=[]
            for name in found.pattern.unique():
                group=scoped if scoped.empty else scoped[scoped.pattern==name]
                stats=dict(closed=0,wins=0,losses=0,net_r=0.,drawdown_r=0.,profit_factor=0.) if group.empty else metrics(group)
                if family is None: controls[name]=stats
                qualification="CONTROL" if family is None else decision_v11(stats,controls[name])
                closed=stats["closed"]
                batch.append(dict(pattern=name,method="Adaptive V11",side=direction,quality_family=family or "control",quality_rule=json.dumps(rule,sort_keys=True),policy_hash=v11_hash,qualification=qualification,total_trades=len(group),breakeven=closed-stats["wins"]-stats["losses"],**stats))
            capture_training(pd.DataFrame(batch),tf,baseline_scope,"ADAPTIVE-ENTRY-V11")
            v11_rows.extend(batch)
    save("adaptive_v11_comparison",pd.DataFrame(v11_rows))
    st.dataframe(pd.DataFrame(v11_rows),use_container_width=True)

    from combined_research_v12 import combined_report,proposals_from_failures
    combined_rows=[]
    for name in found.pattern.unique():
        selected={}
        for side in (1,-1):
            candidates=[r for r in v11_rows if r["pattern"]==name and r["side"]==side]
            control=next(r for r in candidates if r["quality_family"]=="control")
            qualified=[r for r in candidates if r["closed"]>=100 and r["net_r"]>max(0,control["net_r"]) and r["win_pct"]>=control["win_pct"] and r["profit_factor"]>=max(1.,control["profit_factor"]) and r["drawdown_r"]<=control["drawdown_r"]]
            best=max(qualified,key=lambda r:(r["net_r"],r["win_pct"])) if qualified else control
            selected[side]=(side,best["quality_family"],best["quality_rule"])
        for label,keys in (("control",{s:(s,"control",json.dumps("none")) for s in (1,-1)}),("training_best",selected)):
            check_cancel()
            parts=[]
            for side in (1,-1):
                g=v11_ledgers[keys[side]]
                parts.append(g if g.empty else g[g.pattern==name])
            combined,overlap,stats=combined_report(*parts)
            tag=hashlib.sha256(str(name).encode()).hexdigest()[:12]+"_"+label
            save("adaptive_v12_combined_"+tag+"_trades",combined)
            save("adaptive_v12_combined_"+tag+"_overlap",overlap)
            combined_rows.append(dict(pattern=name,selection=label,buy_configuration=str(keys[1]),sell_configuration=str(keys[-1]),**stats))
    combined_df=pd.DataFrame(combined_rows)
    combined_df["scope_id"]=hashlib.sha256(json.dumps(dict(baseline_scope,timeframe=tf),sort_keys=True,default=str).encode()).hexdigest()
    combined_df["timeframe"]=tf
    combined_df["test_start"]=start
    combined_df["test_end"]=end
    from combined_best_history import record
    best_comparison=record(combined_df)
    save("adaptive_combined_best_history_comparison",best_comparison)

    save("adaptive_v12_combined_comparison",combined_df)
    st.subheader("Combined BUY + SELL — one active position")
    st.dataframe(combined_df,use_container_width=True)
    learning_rows=[]
    for side in (1,-1):
        key=selected[side]
        for rule in dict.fromkeys(proposals_from_failures(v11_evidence[key])+["reclaim","strong_close","impulse","momentum3","sweep_confirmed","structure_shift","displacement_volume","retest_confirmed","room","sweep_quality","adaptive_regime","pivot_sweep_stop"]):
            for family in (("early",) if rule=="pivot_sweep_stop" else ("retest",) if rule=="retest_confirmed" else ("breakout",) if rule in ("structure_shift","displacement_volume") else ("regime",) if rule=="adaptive_regime" else ("early","breakout","retest")):
                learning_rows.append(dict(side=side,quality_family=family,quality_rule=rule,baseline_family=key[1],baseline_rule=key[2],status="PROPOSED_NOT_TESTED"))
    save("adaptive_v12_evidence_generated_candidates",pd.DataFrame(learning_rows))

    # Execute evidence-generated hypotheses against the selected training champion.
    learned=[]
    retained_details={}
    from parallel_research import execute
    workers=max(1,min(4,os.cpu_count() or 1))
    jobs=[]
    metadata={}
    for proposal in learning_rows:
        check_cancel()
        direction=proposal["side"]; family=proposal["quality_family"]; rule=proposal["quality_rule"]
        mode,lookback,depth,age,bb,nearest,cap=("structure",30,.1,5,.25,False,float("inf")) if direction==1 else ("sweep",20,.05,5,0.,True,4.)
        prior_rule=json.loads(proposal["baseline_rule"])
        prior_family=proposal["baseline_family"]
        rules=dict(prior_rule) if isinstance(prior_rule,dict) else ({prior_family:prior_rule} if prior_family!="control" else {})
        baseline_early="early" in rules
        if family!="regime" and rule!="pivot_sweep_stop":
            existing=rules.get(family,"none")
            rules[family]=list(dict.fromkeys((existing if isinstance(existing,list) else [existing])+[rule]))
        job=dict(regime_policy=True,execution_policy=True,filter_mode=mode,start_at=start,direction=direction,lookback=lookback,depth=depth,age=age,breakout_buffer=bb,nearest=nearest,max_risk=cap,gate="control",quality_family="combined",quality_rule=rules,strict_experiment=not baseline_early or family=="regime",adaptive_regime=family=="regime",sweep_structure=rule=="pivot_sweep_stop")
        jobs.append(job)
        metadata[id(job)]=(proposal,rules)
    parallel_progress=st.progress(0)
    parallel_status=st.empty()
    for completed,(job,(ledger,audit)) in enumerate(execute(frame,found,jobs,workers,check_cancel),1):
        proposal,rules=metadata[id(job)]
        direction=proposal["side"]; family=proposal["quality_family"]; rule=proposal["quality_rule"]
        prior_family=proposal["baseline_family"]
        parallel_progress.progress(completed/max(1,len(jobs)))
        parallel_status.write(f"Adaptive experiments: {completed}/{len(jobs)} completed · {workers} CPU workers")
        scoped=ledger if ledger.empty else ledger[(ledger.signal_at>=start)&(ledger.exit_at<end)]
        evidence,proposals=investigate(frame,scoped,audit,end) if not scoped.empty else (pd.DataFrame(),pd.DataFrame())
        tag=f"{direction}_{family}_{rule}"
        detail={"trades":scoped,"failure_evidence":evidence}
        if "shadow_net_r" in audit:
            shadow=audit[audit.shadow_net_r.notna() & audit.shadow_exit_at.lt(end) & audit.signal_at.ge(start) & audit.shadow_status.ne("CENSORED")].copy()
            shadow=shadow.drop_duplicates(["pattern","side","signal_at","shadow_entry","shadow_sl","shadow_tp"])
            detail["missed_signals"]=shadow
            summary=[]
            for name,g in shadow.groupby("pattern"):
                w=g.shadow_net_r.gt(0); l=g.shadow_net_r.lt(0)
                summary.append(dict(pattern=name,side=direction,family=family,rule=rule,rejected_signals=len(g),hypothetical_winners=int(w.sum()),hypothetical_losers=int(l.sum()),missed_positive_r=float(g.loc[w,"shadow_net_r"].sum()),avoided_negative_r=float(-g.loc[l,"shadow_net_r"].sum())))
            save("adaptive_missed_"+tag+"_summary",pd.DataFrame(summary))
            if summary: st.dataframe(pd.DataFrame(summary),hide_index=True)
        # Keep detailed evidence only for the leading candidate per pattern and side.
        flag="wide_stop" if rule=="risk" else "weak_followthrough" if rule in ("acceleration","impulse","momentum3") else "entry_quality"
        base_key=(direction,prior_family,proposal["baseline_rule"])
        base_evidence=v11_evidence[base_key]
        base_ledger=v11_ledgers[base_key]
        for name in found.pattern.unique():
            group=scoped if scoped.empty else scoped[scoped.pattern==name]
            stats=dict(closed=0,wins=0,losses=0,net_r=0.,drawdown_r=0.,profit_factor=0.) if group.empty else metrics(group)
            base=next(x for x in v11_rows if x["pattern"]==name and x["side"]==direction and x["quality_family"]==prior_family and x["quality_rule"]==proposal["baseline_rule"])
            def failure_count(e):
                if e.empty or flag not in e or "pattern" not in e: return 0
                return int(e.loc[e.pattern==name,flag].eq(True).sum())
            before,after=failure_count(base_evidence),failure_count(evidence)
            original=base_ledger if base_ledger.empty else base_ledger[base_ledger.pattern==name]
            def identities(g,winning):
                if g.empty: return set()
                return set(zip(g.loc[g.net_r.gt(0) if winning else g.net_r.lt(0),"signal_at"],g.loc[g.net_r.gt(0) if winning else g.net_r.lt(0),"side"]))
            old_w=identities(original,True); old_l=identities(original,False)
            new_w=identities(group,True); new_l=identities(group,False)
            rank=(float(stats["net_r"]),-float(stats.get("drawdown_r",0)),int(stats["closed"]))
            slot=(name,direction)
            if stats["closed"]>0 and (slot not in retained_details or rank>retained_details[slot][0]):
                retained_details[slot]=(rank,tag,{k:(v[v.pattern==name].copy() if "pattern" in v else v.copy()) for k,v in detail.items()})
            learned.append(dict(pattern=name,side=direction,quality_family=family,quality_rule=rule,baseline_family=prior_family,baseline_rule=proposal["baseline_rule"],candidate_rules=json.dumps(rules,sort_keys=True),winning_signals_retained=len(old_w&new_w),winning_signals_lost=len(old_w-new_w),losing_signals_removed=len(old_l-new_l),target_failure=flag,failures_before=before,failures_after=after,baseline_losses=base["losses"],baseline_closed=base["closed"],baseline_net_r=base["net_r"],delta_net_r=stats["net_r"]-base["net_r"],qualification=decision_v11(stats,base),**stats))
    for (name,direction),(rank,tag,detail) in retained_details.items():
        prefix="adaptive_best_"+hashlib.sha256(str(name).encode()).hexdigest()[:12]+"_"+tag
        for kind,data in detail.items():
            save(prefix+"_"+kind,data)
    learned_df=pd.DataFrame(learned)
    save("adaptive_v13_learning_results",learned_df)
    st.subheader("Evidence-generated experiments — before and after")
    st.dataframe(learned_df,use_container_width=True)










    adaptive_cache.clear()





    stage(1,"V9 · Risk comparison")
    risk=compare_risk(frame,found); st.session_state["geometry_risk_report"]=risk
    save("geometry_risk_comparison",risk)
    stage(2,"V10 · Volume")
    volume,vt=compare_volume(frame,found); st.session_state["geometry_volume_review"]=(volume,vt)
    save("geometry_volume_comparison",volume); save("geometry_volume_trades",vt)
    stage(3,"V11 · Market regime")
    structure,stt=compare_structure(frame,vt); st.session_state["geometry_structure_review"]=(structure,stt)
    save("geometry_structure_comparison",structure); save("geometry_structure_trades",stt)
    stage(4,"V12 · Swing structure")
    advanced,details=advanced_structure(frame,stt); st.session_state["geometry_advanced_review"]=(advanced,details)
    save("geometry_advanced_structure_comparison",advanced); save("geometry_advanced_structure_trades",details)
    stage(5,"V13 · Frozen qualification and validation")
    ts=lambda x:int(pd.Timestamp(x,tz="UTC").timestamp())
    a,b=ts("2021-01-01"),ts("2022-01-01")
    path=output/("v13_frozen_registry_BTC_"+tf+".json")
    if not path.exists() and start<=a and end>=b:
        registry=freeze(details,a,b)
        registry["asset"]="BTC"; registry["timeframe"]=tf
        payload=json.dumps(registry,indent=2,allow_nan=False,default=lambda v:v.item() if isinstance(v,np.generic) else (_ for _ in ()).throw(TypeError(type(v).__name__)))
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=output,delete=False) as handle:
            temp=Path(handle.name); handle.write(payload)
        try: os.link(temp,path)
        finally: temp.unlink(missing_ok=True)
    if path.exists():
        registry=json.loads(path.read_text(encoding="utf-8"))
        if registry.get("asset")!="BTC" or registry.get("timeframe")!=tf: raise ValueError("Registry identity mismatch")
        st.session_state["v13_registry_path"]=str(path)
        for label,lo,hi in [("2022_2025",b,ts("2026-01-01")),("2026",ts("2026-01-01"),min(end,ts("2027-01-01")))]:
            if start<=lo and end>=hi and hi>lo:
                result=validate(details,registry,lo,hi)
                save("geometry_validation_"+label,result)
                st.session_state["v13_validation_"+label]=result
    stage(6,"V14–V15 · Pattern audit and trade diagnostics")
    from local_pattern_diagnostics import audit_patterns,diagnose_trades
    audit=audit_patterns(found)
    diagnostics=diagnose_trades(frame,details[details.stop_version=="V8"])
    save("geometry_pattern_audit",audit)
    from local_pattern_context import pattern_context
    context_report=pattern_context(frame,found)
    save("geometry_pattern_context",context_report)
    st.session_state["geometry_pattern_context"]=context_report
    save("geometry_trade_diagnostics",diagnostics)
    st.session_state["geometry_diagnostics"]=(audit,diagnostics)
    st.session_state.pop("geometry_optimization",None)
    if end>start:
        train_start,train_end=start,end
        stage(7,"V16–V19 · Training-only optimization")
        from local_geometry_optimization import optimize,SimulationCache,ExperimentCheckpoint
        opt_progress=st.progress(0)
        def opt_update(done,total):
            check_cancel()
            opt_progress.progress(done/total)
        simulation_cache=SimulationCache()
        experiment_checkpoint=ExperimentCheckpoint(reports/"experiments") if report_dir is not None else None
        optimization=optimize(frame,found,train_start,train_end,opt_update,cache=simulation_cache,checkpoint=experiment_checkpoint)
        save("geometry_training_optimization",optimization)
        from research_capture import capture_training,frame_digest
        import hashlib
        engine_files=("local_geometry_optimization.py","local_geometry_entries.py","local_geometry_validation.py","local_pattern_geometry.py")
        engine_version=hashlib.sha256(b"".join(Path(__file__).with_name(p).read_bytes() for p in engine_files)).hexdigest()
        capture_scope=dict(dataset_hash=frame_digest(frame,found),start=train_start,end=train_end,engine_version=engine_version,stage="training",asset="BTC")
        capture_training(optimization,tf,capture_scope,"V16-V19")
        st.session_state["geometry_optimization"]=optimization
        stage(8,"V20–V22 · Confirmation and adaptive research")
        from local_geometry_optimization import adaptive_candidates
        adaptive_progress=st.progress(0)
        def adaptive_update(n,total):
            check_cancel()
            adaptive_progress.progress(n/max(1,total))
        adaptive=adaptive_candidates(frame,found,optimization,train_start,train_end,adaptive_update,cache=simulation_cache,checkpoint=experiment_checkpoint)
        st.caption(f"Simulation cache: {simulation_cache.hits} reused, {simulation_cache.misses} calculated; {simulation_cache.bytes/1024**2:.1f} MiB retained")
        del simulation_cache
        adaptive["timeframe"]=tf
        save("geometry_adaptive_"+tf,adaptive)
        capture_training(adaptive,tf,capture_scope,"V20-V22")
        st.session_state["geometry_adaptive"]=adaptive
        from local_adaptive_validation import evaluate,capital_simulation,KEYS
        status.write("V23–V25 · Fixed candidate holdout evaluation")
        registry_file=output/("adaptive_training_registry_"+tf+".csv")
        if train_start==a and train_end==b and not registry_file.exists() and not adaptive.empty:
            candidates=adaptive[adaptive.qualification=="TRAINING_PASS"].drop_duplicates(KEYS).copy()
            candidates["candidate_id"]=range(len(candidates))
            if not candidates.empty:
                temp=registry_file.with_name(registry_file.name+"."+uuid.uuid4().hex+".tmp")
                try:
                    candidates.to_csv(temp,index=False)
                    os.link(temp,registry_file)
                finally:
                    temp.unlink(missing_ok=True)

    else:
        st.caption("Training not run: invalid selected date range.")
    from local_adaptive_validation import evaluate,capital_simulation,KEYS
    registry_file=output/("adaptive_training_registry_"+tf+".csv")
    if registry_file.exists():
        candidates=pd.read_csv(registry_file)
        # OFF is a literal filter setting.
        candidates["momentum"]=candidates["momentum"].fillna("OFF")
        cutoff=ts("2026-01-01")
        if start<=b and end>=cutoff:
            check_cancel()
            holdout,ledger=evaluate(frame,found,candidates,b,cutoff)
            save("adaptive_holdout_"+tf,holdout)
            from research_qualification import capture_validation
            from research_capture import frame_digest
            import hashlib
            engine_files=("local_geometry_optimization.py","local_geometry_entries.py","local_geometry_validation.py","local_pattern_geometry.py")
            evaluation_engine=hashlib.sha256(b"".join(Path(__file__).with_name(p).read_bytes() for p in engine_files)).hexdigest()
            evaluation_scope=dict(dataset_hash=frame_digest(frame,found),start=b,end=cutoff,engine_version=evaluation_engine,asset="BTC")
            capture_validation(holdout,tf,evaluation_scope,"holdout")
            st.session_state["adaptive_holdout"]=holdout
            passed=candidates[candidates.candidate_id.isin(holdout.loc[holdout.status=="PASS","candidate_id"])] if not holdout.empty else candidates.iloc[:0]
            if end>cutoff and not passed.empty:
                check_cancel()
                final,final_ledger=evaluate(frame,found,passed,cutoff,end)
                save("adaptive_final_evaluation_"+tf,final)
                capture_validation(final,tf,dict(evaluation_scope,start=cutoff,end=end),"final")
                st.session_state["adaptive_final"]=final
                # Simulate all pre-2026 shortlisted candidates, regardless of final outcome.
                st.session_state["adaptive_shortlist"]=passed
                capital=capital_simulation(final_ledger)
                save("adaptive_capital_"+tf,capital)
                st.session_state["adaptive_capital"]=capital
                qualified=final[final.status=="PASS"].copy()
                qualified["approval"]="PAPER_TRADING_REQUIRED"
                save("adaptive_qualified_"+tf,qualified)

    stage(9,"Research complete. Open Results for reports or Patterns for historical examples.")

def evolution_dashboard(selected,scope):
    import hashlib
    st.subheader("Strategy evolution")
    root=selected.parent
    history=[]
    for run in sorted(root.iterdir()):
        meta=run/"research_scope.json"
        if not meta.is_file(): continue
        try: info=json.loads(meta.read_text())
        except (OSError,ValueError): continue
        if any(info.get(k)!=scope.get(k) for k in ("pattern","start","end")): continue
        for p in sorted(run.glob("*/geometry_entry_trades_*.csv")):
            try: d=pd.read_csv(p)
            except (OSError,pd.errors.EmptyDataError,pd.errors.ParserError): continue
            if not {"status","net_r"}.issubset(d.columns): continue
            x=pd.to_numeric(d.loc[d.status!="CENSORED","net_r"],errors="coerce").dropna()
            history.append({"Version":run.name[:12],"Timeframe":p.parent.name,"Closed":len(x),"Win %":100*(x>0).mean() if len(x) else None,"Loss %":100*(x<0).mean() if len(x) else None,"Net R":x.sum(),"Saved UTC":pd.Timestamp(p.stat().st_mtime,unit="s",tz="UTC").isoformat()})
    if history:
        hist=pd.DataFrame(history).sort_values("Saved UTC")
        st.caption("Same pattern and date range; version identifies a saved run, not proof of identical candle data. Baseline only.")
        st.dataframe(hist,hide_index=True,use_container_width=True)
        st.download_button("Download evolution history",hist.to_csv(index=False),"strategy_evolution.csv",key="evolution_csv")
    st.subheader("Configuration library")
    tables=[]
    for p in sorted(selected.glob("*/geometry_adaptive_*.csv")):
        try: d=pd.read_csv(p)
        except (OSError,pd.errors.EmptyDataError,pd.errors.ParserError): continue
        if d.empty: continue
        d["timeframe"]=p.parent.name
        fields=["pattern","method","side","buffer_atr","nearest","rr","max_risk_atr","volume_threshold","momentum","body_atr","timeframe"]
        d["configuration_id"]=[hashlib.sha256(json.dumps({k:row.get(k) for k in fields},sort_keys=True,default=str).encode()).hexdigest()[:16] for row in d.to_dict("records")]
        tables.append(d)
    if not tables:
        st.info("Configuration results appear after full-year training.")
        return
    configs=pd.concat(tables,ignore_index=True)
    cols=st.columns(3)
    cols[0].metric("Tested",len(configs))
    cols[1].metric("Training passed",int((configs.qualification=="TRAINING_PASS").sum()))
    cols[2].metric("Timeframes",configs.timeframe.nunique())
    st.dataframe(configs,hide_index=True,use_container_width=True)
    st.download_button("Download all tested configurations",configs.to_csv(index=False),"tested_configurations.csv",key="all_configurations")
    chosen=st.selectbox("Configuration to export",range(len(configs)),format_func=lambda i:f"{configs.iloc[i].configuration_id} · {configs.iloc[i].timeframe} · {configs.iloc[i].method}",key="config_export_select")
    record=json.loads(configs.iloc[chosen].to_json())
    st.download_button("Download selected configuration (JSON)",json.dumps({"run":selected.name,"scope":scope,"stage":"training","configuration":record},indent=2),"configuration_"+record["configuration_id"]+".json",key="single_config_json")

def download_all_reports():
    import io, zipfile, json
    root=Path.home()/".btc_intelligence_v1"/"geometry_reports"
    runs=root/"runs"
    choices=sorted([p for p in runs.iterdir() if p.is_dir() and any(p.glob("*/*.csv"))],key=lambda p:p.stat().st_mtime,reverse=True) if runs.is_dir() else []
    if not choices:
        st.caption("No saved research reports available for export.")
        return
    active=st.session_state.get("geometry_export_run")
    selected=st.selectbox("Report bundle",choices,index=next((i for i,p in enumerate(choices) if str(p)==active),0),format_func=lambda p:p.name,key="export_bundle_run")
    files=sorted(selected.glob("*/*.csv"))
    scope_file=selected/"research_scope.json"
    scope=json.loads(scope_file.read_text()) if scope_file.exists() else {}
    st.subheader(f'{scope.get("number","—")} / 39 · {scope.get("pattern","Legacy research")}')
    rows=[]
    for tf in scope.get("timeframes",["1M","5M","15M","30M","1H","4H","1D"]):
        p=selected/tf/("geometry_entry_trades_"+tf+".csv")
        if not p.exists():
            rows.append({"Timeframe":tf,"Status":"Not available"})
            continue
        try:
            d=pd.read_csv(p)
        except pd.errors.EmptyDataError:
            rows.append({"Timeframe":tf,"Status":"No trades"})
            continue
        for side in ("ALL","BUY","SELL"):
            g=d if side=="ALL" else d[d.side.astype(str).str.upper().isin([side,"1" if side=="BUY" else "-1"])]
            net=pd.to_numeric(g.loc[g.status!="CENSORED","net_r"],errors="coerce").dropna()
            n=len(net); wins=int((net>0).sum()); losses=int((net<0).sum())
            rows.append({"Timeframe":tf,"Side":side,"Status":"Baseline saved","Closed":n,"Wins":wins,"Losses":losses,"Win %":round(100*wins/n,2) if n else None,"Loss %":round(100*losses/n,2) if n else None,"Flat":int((net==0).sum()),"Net R":round(net.sum(),2),"PF":round(net[net>0].sum()/abs(net[net<0].sum()),2) if losses else None})
    st.caption("Baseline results after costs; timeout exits included by realized P&L. Not optimized or qualified.")
    st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
    with st.expander("Evolution history and downloadable configurations",expanded=True):
        evolution_dashboard(selected,scope)
    st.caption(f"{len(files)} saved CSV reports across the selected run. Frozen registries are included separately; incomplete runs may contain partial reports.")
    if st.button("Prepare all reports (ZIP)",key="prepare_report_bundle"):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
            for p in files: z.write(p,"reports/"+p.relative_to(selected).as_posix())
            if scope_file.exists(): z.write(scope_file,"research_scope.json")
            import hashlib
            registry_root=root/"pattern_registries"/hashlib.sha256(scope["pattern"].encode()).hexdigest()[:16] if scope.get("pattern") else root
            for p in sorted(registry_root.glob("*")):
                if p.is_file() and "registry" in p.name.lower() and p.suffix in (".csv",".json"):
                    z.write(p,"registries/"+p.name)
            z.writestr("manifest.json",json.dumps({"run":selected.name,"reports":[p.relative_to(selected).as_posix() for p in files],"note":"Saved reports only; may include partial execution. Registries are shared snapshots."},indent=2))
        st.session_state["report_bundle"]=(str(selected),buf.getvalue())
    bundle=st.session_state.get("report_bundle")
    if bundle and bundle[0]==str(selected):
        st.download_button("Download all reports",bundle[1],file_name="BTC_research_"+selected.name+".zip",mime="application/zip",key="download_report_bundle")

def research_page():
    from research_workspace import overview
    from research_progress_ui import render_progress
    from research_history_ui import render_configuration_history
    from research_timeframe_ui import render_timeframe_performance
    from research_direction_ui import render_direction_performance
    from research_leaderboard_ui import render_leaderboard
    from research_improvement_ui import render_improvement
    from research_failure_ui import render_failure_intelligence
    from research_migration import render_migration
    from research_download_ui import render_download_center
    from research_qualification import render_qualification
    from research_final_selection import render_final_selection
    from liquidity_pool_comparison import render_pool_comparison
    st.title("Strategy Research Lab")
    sections={
        "Overview":{"Saved executions":overview},
        "Fine-tuning":{"Liquidity pool comparison":render_pool_comparison},
        "Performance":{"Timeframes":render_timeframe_performance,"BUY / SELL":render_direction_performance,"Leaderboard":render_leaderboard,"Version comparison":render_improvement,"Timeframe improvements":render_progress,"Failure analysis":render_failure_intelligence},
        "History":{"Configuration library":render_configuration_history,"Import historical reports":render_migration,"Research exports":render_download_center,"Original reports":None},
        "Final selection":{"Qualification":render_qualification,"Best by timeframe":render_final_selection}
    }
    section=st.radio("Research workspace",list(sections),horizontal=True,key="rw_section")
    pages=sections[section]
    page=st.selectbox("View",list(pages),key="rw_view_"+section) if len(pages)>1 else next(iter(pages))
    if pages[page] is not None:
        pages[page]()
        return
    download_all_reports()
    st.header("Strategy research")
    st.caption(st.session_state.get("geometry_run_label","Run Step 1 first"))
    for key,title,names in [
        ("geometry_trade_review","V8 · Entries",("geometry_entry_trades","geometry_entry_summary")),
        ("geometry_risk_report","V9 · Risk",("geometry_risk_comparison",)),
        ("geometry_volume_review","V10 · Volume",("geometry_volume_comparison","geometry_volume_trades")),
        ("geometry_structure_review","V11 · Regime",("geometry_structure_comparison","geometry_structure_trades")),
        ("geometry_advanced_review","V12 · Swing structure",("geometry_advanced_structure_comparison","geometry_advanced_structure_trades"))]:
        with st.expander(title):
            value=st.session_state.get(key)
            if value is None: st.info("Not completed"); continue
            frames=value if isinstance(value,tuple) else (value,)
            st.dataframe(frames[1] if key=="geometry_trade_review" else frames[0],hide_index=True)
            for name,df in zip(names,frames):
                st.download_button("Export "+name,df.to_csv(index=False),name+".csv",key=name)

    if "geometry_diagnostics" in st.session_state:
        audit,diagnostics=st.session_state["geometry_diagnostics"]
        with st.expander("V14–V15 · Pattern audit and RCA"):
            st.dataframe(audit,hide_index=True)
            if not diagnostics.empty:
                st.dataframe(diagnostics.groupby(["pattern","diagnostic_flags"]).size().reset_index(name="records"),hide_index=True)
            st.download_button("Export pattern audit",audit.to_csv(index=False),"geometry_pattern_audit.csv")
            st.download_button("Export trade diagnostics",diagnostics.to_csv(index=False),"geometry_trade_diagnostics.csv")

    if "geometry_optimization" in st.session_state:
        result=st.session_state["geometry_optimization"]
        with st.expander("V16–V19 · Training optimization"):
            if not result.empty:
                st.dataframe(result.groupby(["pattern","qualification"]).size().reset_index(name="configurations"),hide_index=True)
                st.dataframe(result.sort_values("net_r",ascending=False),hide_index=True)
            st.download_button("Export training optimization",result.to_csv(index=False),"geometry_training_optimization.csv")

    if "geometry_adaptive" in st.session_state:
        result=st.session_state["geometry_adaptive"]
        with st.expander("V20–V22 · Adaptive candidates"):
            if not result.empty:
                st.dataframe(result.sort_values("net_r",ascending=False),hide_index=True)
            st.download_button("Export adaptive candidates",result.to_csv(index=False),"geometry_adaptive.csv")
    output=Path.home()/".btc_intelligence_v1"/"geometry_reports"
    files=sorted(output.glob("geometry_adaptive_*.csv")) + sorted(output.glob("runs/*/*/geometry_adaptive_*.csv"))
    if files:
        with st.expander("V21 · Saved timeframe comparison"):
            frames=[pd.read_csv(p) for p in files]
            combined=pd.concat(frames,ignore_index=True)
            if not combined.empty and "qualification" in combined:
                st.dataframe(combined.groupby(["timeframe","qualification"]).size().reset_index(name="configurations"),hide_index=True)
                st.download_button("Export timeframe comparison",combined.to_csv(index=False),"geometry_timeframe_comparison.csv")

def render_research_dashboard():
    st.subheader("Research performance")
    root=Path.home()/".btc_intelligence_v1"/"geometry_reports"/"runs"
    runs=sorted([p for p in root.iterdir() if p.is_dir()],key=lambda p:p.stat().st_mtime,reverse=True) if root.exists() else []
    if not runs:
        st.info("No saved research runs yet.")
        return
    run=st.selectbox("Saved research run",runs,format_func=lambda p:p.name[-24:]+" · "+p.name[:12],key="research_saved_run")
    folders=sorted(p for p in run.iterdir() if p.is_dir())
    if not folders: return
    folder=st.selectbox("Report timeframe",folders,format_func=lambda p:p.name,key="research_saved_tf")
    def load(prefix):
        path=folder/(prefix+"_"+folder.name+".csv")
        try: return pd.read_csv(path)
        except (OSError,pd.errors.EmptyDataError,pd.errors.ParserError): return pd.DataFrame()
    training=load("geometry_adaptive")
    holdout=load("adaptive_holdout")
    final=load("adaptive_final_evaluation")
    capital=load("adaptive_capital")
    for label,data,column in (("Training",training,"qualification"),("2022–2025 validation",holdout,"status"),("2026 evaluation",final,"status")):
        if data.empty or column not in data: continue
        st.markdown("**"+label+"**")
        counts=data[column].value_counts()
        cols=st.columns(3)
        cols[0].metric("Configurations",len(data))
        cols[1].metric("Passed",int(counts.get("PASS",0)+counts.get("TRAINING_PASS",0)))
        cols[2].metric("Not qualified",len(data)-int(counts.get("PASS",0)+counts.get("TRAINING_PASS",0)))
        st.bar_chart(counts)
        if {"pattern","side","net_r"}.issubset(data.columns):
            display=data.copy()
            display["Direction"]=display.side.map({1:"BUY",-1:"SELL"}).fillna("Neutral")
            st.caption("Independent configuration results; overlapping trades mean totals are not portfolio returns.")
            st.dataframe(display.groupby("Direction").agg(configurations=("net_r","size"),median_net_r=("net_r","median")),hide_index=False)
            st.dataframe(display.sort_values("net_r",ascending=False),hide_index=True)
        st.download_button("Export "+label,data.to_csv(index=False),label.replace(" ","_")+".csv",key="saved_"+column+label)
    if not training.empty and {"pattern","method","side","qualification","net_r"}.issubset(training.columns):
        st.subheader("Pattern qualification")
        pattern_counts=training.groupby(["pattern","qualification"]).size().unstack(fill_value=0)
        st.bar_chart(pattern_counts)
        st.dataframe(pattern_counts)
        baseline=load("geometry_training_optimization")
        keys=["pattern","method","side"]
        if not baseline.empty and {"experiment","market","net_r","closed","profit_factor",*keys}.issubset(baseline.columns):
            base=baseline[(baseline.experiment=="baseline")&(baseline.market=="ALL")]
            best=training[training.qualification=="TRAINING_PASS"].sort_values("net_r",ascending=False).drop_duplicates(keys)
            columns=keys+["net_r","closed","profit_factor"]
            comparison=base[columns].merge(best[columns],on=keys,suffixes=("_baseline","_optimized"))
            comparison["training_delta_r"]=comparison.net_r_optimized-comparison.net_r_baseline
            st.subheader("Baseline versus optimized — training only")
            st.caption("Best training candidate per pattern, entry method and direction. Selection bias applies; not evidence of future improvement.")
            st.dataframe(comparison.sort_values("training_delta_r",ascending=False),hide_index=True)
            st.download_button("Export baseline comparison",comparison.to_csv(index=False),"baseline_comparison.csv",key="saved_baseline_comparison")
    st.subheader("Timeframe comparison — selected run")
    tf_rows=[]
    for directory in folders:
        path=directory/("geometry_adaptive_"+directory.name+".csv")
        try:
            data=pd.read_csv(path)
        except (OSError,pd.errors.EmptyDataError,pd.errors.ParserError):
            continue
        if "qualification" in data:
            tf_rows.append(dict(timeframe=directory.name,tested=len(data),training_pass=int((data.qualification=="TRAINING_PASS").sum())))
    if tf_rows:
        tf_table=pd.DataFrame(tf_rows).set_index("timeframe")
        st.bar_chart(tf_table)
        st.dataframe(tf_table)
    if not capital.empty and "balance" in capital:
        st.subheader("Capital simulation")
        balance=capital.balance.astype(float)
        peak=balance.cummax().clip(lower=100.)
        dd=((peak-balance)/peak).max()*100
        cols=st.columns(3)
        cols[0].metric("Ending balance",f"${balance.iloc[-1]:,.2f}")
        cols[1].metric("Net P&L",f"${balance.iloc[-1]-100:,.2f}")
        cols[2].metric("Realized drawdown",f"{dd:.2f}%")
        st.line_chart(pd.DataFrame({"Balance":np.r_[100.,balance.to_numpy()]}))
        st.download_button("Export capital ledger",capital.to_csv(index=False),"capital_ledger.csv",key="saved_capital_ledger")
    st.caption("Saved files may include partial runs. Historical qualification is not live-trading approval.")

def validation_page():
    download_all_reports()
    render_research_dashboard()
    for key,label in (("adaptive_holdout","Adaptive holdout 2022–2025"),("adaptive_final","Adaptive 2026 evaluation"),("adaptive_shortlist","Pre-2026 shortlist"),("adaptive_capital","Capital simulation")):
        if key in st.session_state:
            with st.expander(label):
                result=st.session_state[key]
                st.dataframe(result,hide_index=True)
                st.download_button("Export "+label,result.to_csv(index=False),key+".csv",key=key)
    st.header("Strategy validation")
    st.caption(st.session_state.get("geometry_run_label","Run Step 1 first"))
    path=st.session_state.get("v13_registry_path")
    if not path:
        st.info("Run a scan covering all of 2021 to freeze the training registry.")
        return
    path=Path(path); registry=json.loads(path.read_text(encoding="utf-8"))
    st.metric("Frozen configurations",len(registry["configs"]))
    st.download_button("Download frozen registry",path.read_bytes(),path.name)
    for label in ("2022_2025","2026"):
        st.subheader(label.replace("_","–"))
        result=st.session_state.get("v13_validation_"+label)
        if result is None: st.info("Selected scan does not cover this validation period."); continue
        if "status" in result:
            cols=st.columns(3)
            for col,state in zip(cols,("PASS","FAIL","INSUFFICIENT")): col.metric(state,int((result.status==state).sum()))
        st.dataframe(result,hide_index=True)
        st.download_button("Export validation "+label,result.to_csv(index=False),"geometry_validation_"+label+".csv",key=label)
