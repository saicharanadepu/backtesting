import io,json,zipfile
from pathlib import Path
import pandas as pd
from phase3051 import execute

def render(st,load,start_date,end_date):
    st.subheader('Phase 3.05.1 · Adaptive trade protection')
    st.info('26 configurations: fixed entry, both sides, profit protection, early loss protection and 1m fixed control. Experimental only.')
    start=pd.Timestamp(start_date,tz='UTC'); end=pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1)
    fee=st.number_input('Fee per side (bps)',min_value=0.,value=5.); slip=st.number_input('Slippage per side (bps)',min_value=0.,value=2.)
    settings=(str(start),str(end),fee,slip)
    if st.button('Run all 26 exit configurations',type='primary'):
        st.session_state.pop('phase3051_result',None)
        try:
            bar=st.progress(0); result=execute(load(),Path(__file__).with_name('Phase1_Phase2_19_recognition.zip'),start,end,fee,slip,lambda n,t:bar.progress(n/t,text=f'{n}/{t} complete')); st.session_state['phase3051_result']=(settings,result)
        except Exception as e: st.exception(e)
    if 'phase3051_result' not in st.session_state:return
    saved,result=st.session_state['phase3051_result']
    if saved!=settings: st.warning('Settings changed; rerun.');return
    for tab,frame in zip(st.tabs(['Configuration results','Trade lifecycle','Skipped signals','Matched exit comparison']),result):
        with tab: st.dataframe(frame)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,frame in zip(('summary','trades','skips','exit_comparison'),result):z.writestr(name+'.csv',frame.to_csv(index=False))
        z.writestr('metadata.json',json.dumps(dict(phase='3.05.1',settings=settings,funding=False,minute_ambiguity='stop first',entry='regime+rsi_slope',atr_buffer=.5)))
    st.download_button('Download Phase 3.05.1 results',out.getvalue(),'Phase3_05_1_results.zip','application/zip')
