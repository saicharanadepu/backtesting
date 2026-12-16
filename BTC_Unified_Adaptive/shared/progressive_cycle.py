"""One V1 cycle: historical V8 stages followed by consolidated discovery and evidence history."""
import json, hashlib, shutil
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
from stage_reports import save, load, button

def write(p,obj):
    tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,indent=2,default=str),encoding='utf-8'); tmp.replace(p)

def history(path,tf):
    path=Path(path); root=path.parent.parent; scope=json.loads((root/'research_scope.json').read_text()) if (root/'research_scope.json').exists() else {}
    store=root.parent.parent/'progressive_history'; store.mkdir(parents=True,exist_ok=True)
    key=hashlib.sha256(json.dumps({k:scope.get(k) for k in ('pattern','start','end','data_identity')},sort_keys=True).encode()+tf.encode()).hexdigest()
    dest=store/key/root.name; dest.mkdir(parents=True,exist_ok=True)
    names=['joint_comparison.csv','joint_selected.csv','joint_trade_evidence.csv','joint_missed_opportunities.csv','baseline_summary.csv','discovery_comparison.csv','candidate_decisions.csv','entry_exit_experiments.csv','entry_exit_selected.csv','selected.csv','deep_loss_evidence.csv','sample_adequacy.csv','overlap_audit.csv']
    comparisons=[]
    for name in names:
        p=path/name
        if not p.exists(): continue
        shutil.copy2(p,dest/name)
        if name not in ('discovery_comparison.csv','entry_exit_experiments.csv'): continue
        d=pd.read_csv(p); keys=[k for k in ('pattern','side','method','rule','policy','fold') if k in d]
        if not keys or not {'net_r','closed'}.issubset(d): continue
        d=d[d.fold.isin(['train','validation'])].copy(); d['expectancy']=d.net_r/d.closed.replace(0,float('nan'))
        baseline=d[d.get('rule',d.get('policy')).eq('baseline')]; join=[k for k in keys if k not in ('rule','policy')]
        if not baseline.empty:
            b=baseline[join+['net_r','closed','expectancy']].drop_duplicates(join).rename(columns={k:'baseline_'+k for k in ('net_r','closed','expectancy')}); d=d.merge(b,on=join,how='left'); d['delta_expectancy']=d.expectancy-d.baseline_expectancy
        d['source_report']=name; comparisons.append(d)
    if comparisons: pd.concat(comparisons,ignore_index=True).to_csv(path/'progressive_comparison.csv',index=False)
    stages=[]
    for p in sorted(path.rglob('stage_status/*.json')):
        m=json.loads(p.read_text()); stages.append({'location':str(p.parent.parent.relative_to(path)),**{k:m.get(k) for k in ('stage','label','status')}})
    previous=[p.name for p in dest.parent.iterdir() if p.is_dir() and p!=dest]
    result={'scope':scope,'timeframe':tf,'recorded_utc':datetime.now(timezone.utc).isoformat(),'previous_comparable_runs':sorted(previous),'stages':stages,'limitations':['V8 and discovery use different chronological splits; do not pool metrics.','Historical stages 12 and 17–20 are candidate replay, not independent tests.','No automatic promotion of holdout winners.','Failure evidence is diagnostic, not proof of causation.']}
    write(path/'progressive_cycle.json',result); write(dest/'cycle.json',result)
    return result

def run(frame,found,step,start,end,tf,path,check_cancel,base_frame=None):
    import streamlit as st
    from research_versions import v8lab_multi, discovery
    path=Path(path); path.mkdir(parents=True,exist_ok=True); legacy=path/'historical_v8'; legacy.mkdir(exist_ok=True)
    st.subheader('V1.0 complete cycle · historical research stages 1–20')
    check_cancel()
    if v8lab_multi.run(frame,found,step,start,end,tf,legacy,check_cancel,base_frame=base_frame) is False: raise RuntimeError('Historical stage failed; inspect stage reports before continuing')
    check_cancel(); st.subheader('V1.0 complete cycle · consolidated discovery and entry/exit research')
    if discovery.run(16,frame,found,step,start,end,tf,path,check_cancel,base_frame=base_frame) is False: raise RuntimeError('Discovery failed')
    from unified_reports import evaluate
    evaluate(path); history(path,tf)
    d=pd.read_csv(path/'candidate_decisions.csv')
    counts=d.reason.value_counts().to_dict()
    selected=pd.read_csv(path/'selected.csv')
    diagnostic={'candidate_reasons':counts,'selected_rows':len(selected),'first_qualification_blocker':26 if selected.empty else None,'upstream_stage':21,'next_action':'Inspect training and validation rejection reasons; retain thresholds and tune only on development data.' if selected.empty else 'Evaluate frozen candidates on holdout.'}
    write(path/'research_blockers.json',diagnostic)
    st.subheader('Research qualification checkpoint'); st.json(diagnostic)
    return True
