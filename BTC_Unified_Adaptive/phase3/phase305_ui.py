import io,json,zipfile
from pathlib import Path
import pandas as pd
from phase305 import execute

def render(st,load,start_date,end_date):
    st.subheader('Phase 3.05 · Conditional exit and reversal diagnostics')
    st.info('Frozen minute-control trades. Compare first causal warning on winners and losers. Counterfactual exits are not portfolio backtests.')
    start=pd.Timestamp(start_date,tz='UTC'); end=pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1); settings=(str(start),str(end)); root=Path(__file__).parent
    if st.button('Run reversal diagnostics',type='primary'):
        st.session_state.pop('phase305_result',None)
        try:
            bar=st.progress(0); result=execute(load(),root/'Phase1_Phase2_19_recognition.zip',root/'Phase3_04_results.zip',start,end,lambda n,t:bar.progress(n/t,text=f'{n}/{t} trades')); st.session_state['phase305_result']=(settings,result)
        except Exception as e: st.exception(e)
    if 'phase305_result' not in st.session_state:return
    saved,result=st.session_state['phase305_result']
    if saved!=settings: st.warning('Dates changed; rerun.');return
    for tab,frame in zip(st.tabs(['Warning comparison','Trade lifecycle','Warning evidence']),result):
        with tab: st.dataframe(frame)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,frame in zip(('warning_summary','trade_lifecycle','warning_events'),result):z.writestr(name+'.csv',frame.to_csv(index=False))
        z.writestr('metadata.json',json.dumps(dict(phase='3.05',settings=settings,diagnostic_only=True,funding=False)))
    st.download_button('Download Phase 3.05 results',out.getvalue(),'Phase3_05_results.zip','application/zip')
