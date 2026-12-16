import io,zipfile,json
from pathlib import Path
from phase3081 import execute

def render(st,load):
    st.subheader('Phase 3.08.1 · Double Top candle geometry audit')
    st.caption('Frozen July–December 2020 baseline. Diagnostic proxies only; no tuning. Uses local 1-minute candles, not order flow.')
    if st.button('Run geometry audit',type='primary'):
        st.session_state.pop('phase3081',None); bar=st.progress(0,text='Loading candles')
        try:
            root=Path(__file__).parent
            result=execute(load(),root/'Phase3_07_results.zip',root/'Phase1_Phase2_19_recognition.zip',lambda n,t:bar.progress(n/max(t,1),text=f'Geometry candidates {n}/{t}'))
            out=io.BytesIO()
            with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
                for name,frame in result.items():z.writestr(name+'.csv',frame.to_csv(index=False))
                z.writestr('metadata.json',json.dumps(dict(version='3.08.1',baseline='3.07',decision='audit only',thresholds='24 bars prior rise >=2 ATR; peak gap <=1.5 ATR; depth >=1 ATR; pivot 3',manual_validation=False)))
            st.session_state['phase3081']=(result,out.getvalue());bar.progress(1.,text='Audit complete')
        except Exception as e:st.exception(e)
    if 'phase3081' in st.session_state:
        result,raw=st.session_state['phase3081']
        for name in ('geometry_summary','trade_geometry','geometry_candidates','skipped_geometry'):
            with st.expander(name,expanded=name=='geometry_summary'):st.dataframe(result[name])
        st.download_button('Download geometry audit',raw,'Phase3_08_1_results.zip','application/zip')
