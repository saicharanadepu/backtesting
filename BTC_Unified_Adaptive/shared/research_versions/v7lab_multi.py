from pathlib import Path
import pandas as pd
from research_versions import v7lab_adaptive
def run(frame,found,step,start,end,tf,report_dir,check_cancel):
    import streamlit as st
    st.caption('Win rate first: fixed structural stop, 0.25 ATR, 2R target, fixed timeframe holding period. Previously examined holdout is not fresh validation.')
    import json,gc
    path=Path(report_dir)
    scope_file=next((x/'research_scope.json' for x in path.parents if (x/'research_scope.json').exists()),path/'research_scope.json')
    scope=json.loads(scope_file.read_text()) if scope_file.exists() else {}
    target=16
    overall=st.progress(0.)
    for stage in range(1,target+1):
        check_cancel()
        gc.collect()
        st.subheader(f'{tf} | Stage {stage}/16')
        marker=path/f'stage_{stage}_complete.json'
        if not marker.exists():
            if stage<=6:
                ok=v7lab_adaptive.run(frame,found,step,start,end,tf,path,check_cancel,stage_override=stage)
            else:
                from research_versions import v7lab_extended
                st.caption(v7lab_extended.LABELS[stage])
                ok=v7lab_extended.run(stage,frame,found,step,start,end,tf,path,check_cancel)
            if not ok:
                st.warning(f'{tf}: pipeline stopped at stage {stage}; no completion recorded.')
                return
            tmp=marker.with_suffix('.tmp')
            tmp.write_text(json.dumps({'stage':stage,'timeframe':tf,'start':int(start),'end':int(end)}))
            tmp.replace(marker)
        else:
            st.caption('Completed stage recovered from checkpoint.')
        gc.collect()
        overall.progress(stage/target)
    final=path/'v7lab_stage_6_selected.csv'
    if final.exists():
        st.dataframe(pd.read_csv(final),hide_index=True)
        st.download_button('Download pipeline results',final.read_bytes(),f'{tf}_V7_pipeline_results.csv',key='v7pipeline_'+tf)
def leaderboard(root):
    import streamlit as st
    files=list(Path(root).glob('*/v7lab/v7lab_selected.csv'))
    if files:
        d=pd.concat([pd.read_csv(p) for p in files],ignore_index=True)
        st.dataframe(d,hide_index=True)
        st.download_button('Download win rate results across timeframes',d.to_csv(index=False),'v7lab_selected.csv')
