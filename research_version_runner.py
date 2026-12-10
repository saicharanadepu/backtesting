"""Selectable research versions; historical originals remain unchanged."""
import importlib
from pathlib import Path
import pandas as pd
import hashlib,json
from datetime import datetime,timezone
VERSIONS={'V2':'v2','V3.0 / V3.1':'v31','V3.2':'v32','V3.3':'v33','V3.4':'v34','V3.5':'v35','V3.6':'v36','V3.7':'v37','V3.8':'v38','V3.9':'v39','V4.0':'v40','V4.1':'v41','V4.2':'v42','V4.3':'v43','V4.4':'v44','V4.5':'v45','V4.6':'v46','V4.7':'v47','V4.8':'v48','V5.0':'v50','V5.1':'v51','V5.1.1':'v511','V5.2':'v52','V6.0':'v60','V6.1':'v61','V6.2':'v62','V6.3':'v63','V6.4':'v64','V6.5':'v65','V6.6':'v66','V6.7':'v67','V6.7.1':'v671','V7.0':'v70','V7.1':'v71','V7 Lab':'v7lab','V8 Lab':'v8lab'}
def supported(version,step):
    if version in ('V7 Lab','V8 Lab'): return True
    if version=='V7.1': return step==86400
    if version in ('V6.0','V6.1','V6.2','V6.3','V6.4','V6.5','V6.6','V6.7','V6.7.1','V7.0'): return True
    ceiling=3600 if version in ('V2','V3.3') else 14400 if version=='V3.4' else 86400
    return step<=ceiling and ceiling%step==0
def run_selected(versions,frame,found,step,start,end,tf,report_dir,check_cancel):
    import streamlit as st
    from candidate_history import HISTORY,enrich
    for version in versions:
        check_cancel()
        if not supported(version,step):
            st.warning(f'{version} skipped on {tf}: required higher timeframe cannot be reconstructed.')
            continue
        name=VERSIONS[version]
        module=importlib.import_module('research_versions.'+name+'_multi')
        dest=Path(report_dir)/name
        dest.mkdir(parents=True,exist_ok=True)
        st.subheader(version+' · '+tf)
        module.run(frame,found,step,start,end,tf,dest,check_cancel)
        from ai_evaluation_summary import render
        render(dest,version,tf,start,end)
        if version in ('V4.0','V4.1','V4.2','V4.3','V4.4','V4.5','V4.6','V4.7','V4.8','V5.0','V5.1','V5.1.1','V5.2','V6.0','V6.1','V6.2','V6.3','V6.4','V6.5','V6.6','V6.7','V6.7.1','V7.0','V7.1','V7 Lab','V8 Lab'): continue
        files=list(dest.glob('*comparison*.csv'))
        for p in files:
            d=pd.read_csv(p)
            if not {'pattern','version','closed','wins','net_r','profit_factor'}.issubset(d.columns): continue
            d=d[d.pattern.notna()].copy()
            if d.empty: continue
            d['timeframe']=tf; d['start']=start; d['end']=end
            d['dataset_hash']=hashlib.sha256(pd.util.hash_pandas_object(frame,index=False).values.tobytes()).hexdigest()
            d['scope_status']='Recorded multi-timeframe run'
            d=enrich(d)
            d['source_module']=name+'_multi.py'
            d['source_hash']=hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
            d['source_commit']=None
            d['horizon_bars']=80
            d['configuration_id']=[hashlib.sha256(json.dumps([str(row.get(k,'')) for k in ('version','pattern','method','side','regime','buffer_atr','nearest_pivot','delay_bars','timeframe','source_hash')]).encode()).hexdigest() for row in d.to_dict('records')]
            run=HISTORY/(name+'_'+tf+'_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
            run.mkdir(parents=True,exist_ok=True)
            d.to_csv(run/'configurations.csv',index=False)
            (run/'scope.json').write_text(json.dumps(dict(version=version,timeframe=tf,start=int(start),end=int(end),source_module=d.source_module.iloc[0],source_hash=d.source_hash.iloc[0]),indent=2),encoding='utf-8')
