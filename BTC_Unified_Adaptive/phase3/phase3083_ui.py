import io,zipfile,json
from pathlib import Path
import pandas as pd
from phase3083 import execute

def render(st,load,start_date,end_date):
    st.subheader('Phase 3.08.3 · Adaptive Market Behavior Intelligence')
    st.caption('Experimental frozen-boundary baseline; not textbook certification. Fixed $100 margin requires replenishment; compounding starts with $100 total. Liquidation stress is approximate.')
    folder=st.text_input('BTCUSDT futures aggTrades folder',r'D:\Strategy\dependency_data\OrderFlow\um\BTCUSDT\aggTrades')
    fee=st.number_input('Fee per side (bps)',min_value=0.,value=5.); slip=st.number_input('Slippage per side (bps)',min_value=0.,value=2.)
    start=pd.Timestamp(start_date,tz='UTC');end=pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1)
    settings=(folder,str(start),str(end),fee,slip)
    if st.button('Run Adaptive Market Behavior Intelligence',type='primary'):
        st.session_state.pop('phase3083_result',None)
        try:
            bar=st.progress(0,text='Loading candle data')
            status=st.empty()
            def update(n,t,label):
                status.write(f'{label} — {n:,}/{t:,}')
                bar.progress(min(1.,max(0.,n/max(1,t))),text=f'Stage progress: {n/max(1,t):.1%}')
            result=execute(load(),folder,Path(__file__).with_name('Phase1_Phase2_19_recognition.zip'),start,end,fee,slip,update)
            bar.progress(1.,text='Completed'); status.success('All reports ready')
            st.session_state['phase3083_result']=(settings,result)
        except Exception as e: st.exception(e)
    if 'phase3083_result' not in st.session_state:return
    saved,result=st.session_state['phase3083_result']
    if saved!=settings:st.warning('Settings changed; rerun.');return
    st.dataframe(result['summary'])
    for name,frame in result.items():
        with st.expander(name):st.dataframe(frame)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,frame in result.items():z.writestr(name+'.csv',frame.to_csv(index=False))
        z.writestr('metadata.json',json.dumps(dict(settings=settings,phase='3.08.3',funding=False,unseen_validation=False,decision='experimental; no promotion')))
    st.download_button('Download Phase 3.08.3 results',out.getvalue(),'Phase3_08_3_results.zip','application/zip')
