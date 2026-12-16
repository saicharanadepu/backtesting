from pathlib import Path
from research_versions import v8lab_adaptive,v8lab_extended
from research_versions.v8_inputs import lower_features,footprint
import pandas as pd

def run(frame,found,step,start,end,tf,report_dir,check_cancel,base_frame=None):
    import streamlit as st
    path=Path(report_dir)
    fp=footprint(frame,step,check_cancel)
    import json
    (path/'orderflow_coverage.json').write_text(json.dumps(fp.attrs.get('coverage',{}),indent=2))
    st.write('Order-flow coverage',fp.attrs.get('coverage',{}).get('covered_bars',0), '/',len(frame))
    aux=lower_features(base_frame,frame,step).merge(fp,on='signal_at',validate='one_to_one')
    from stage_reports import save,load,button
    labels={1:'Baseline',2:'Individual confirmations',3:'Combination search',4:'Regime search',5:'Risk optimization',6:'Validation and holdout',**v8lab_extended.LABELS,17:'Delta',18:'CVD',19:'Footprint',20:'Combined flow'}
    for stage,label in labels.items():
        if not (path/'stage_status'/f'{stage}.json').exists(): save(path,stage,label,'Pending',[])
    def execute(stage,fn):
        check_cancel(); label=labels[stage]; st.subheader(f'{tf} | Stage {stage}: {label}')
        m=load(path,stage)
        if m is None:
            save(path,stage,label,'Running',[])
            if fn() is False: save(path,stage,label,'Failed',[]); return False
            files=list(path.glob(f'v8lab_stage_{stage}_*.csv'))
            for p in list(files):
                try: d=pd.read_csv(p)
                except pd.errors.EmptyDataError: continue
                if 'configuration_id' in d:
                    files.extend(path/'checkpoints'/str(i)/'trades.csv' for i in d.configuration_id.dropna().unique())
            m=save(path,stage,label,'Completed',files)
        button(path,m,f'live_{tf}_{stage}'); return True
    for stage in range(1,7):
        if not execute(stage,lambda: v8lab_adaptive.run(frame,found,step,start,end,tf,path,check_cancel,stage_override=stage,aux=aux)): return False
    progress=st.progress(0.)
    for stage in range(7,17):
        if stage==12: continue
        if not execute(stage,lambda: v8lab_extended.run(stage,frame,found,step,start,end,tf,path,check_cancel)): return False
        progress.progress((stage-6)/14)
    d=pd.read_csv(path/'v8lab_stage_6_comparison.csv')
    for stage,rules in [(12,['ltf aligned']),(17,['delta aligned']),(18,['cvd aligned']),(19,['footprint aligned']),(20,['flow combined','full confluence'])]:
        check_cancel(); q=d[d.rule.isin(rules)]
        q.to_csv(path/f'v8lab_stage_{stage}_candidate_replay.csv',index=False)
        st.caption(f'Stage {stage}: {len(q)} candidate evaluations; no rows means unavailable inputs or no eligible candidates.')
        m=save(path,stage,labels[stage],'No qualifying candidates' if q.empty else 'Replay',[path/f'v8lab_stage_{stage}_candidate_replay.csv']); button(path,m,f'live_{tf}_{stage}')
        if q.empty: st.warning(f'Stage {stage} not evaluated: '+('no footprint bars available' if stage==19 and not fp.footprint_ratio.notna().any() else 'no eligible replay candidates; inspect qualification reports'))
    progress.progress(1.)
    st.caption('Research only. Auxiliary stages use causal candidate replay; inherited diagnostics are not independent validation. Missing inputs are not fabricated.')
    return True
