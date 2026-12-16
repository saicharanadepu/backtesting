import io,zipfile,json
from pathlib import Path
import pandas as pd
from phase307 import execute

def render(st,load,start_date,end_date):
    st.subheader('Phase 3.07 · All-pattern baseline')
    st.caption('Includes frozen Double Top 3.08.15 research candidate; experimental frozen-boundary baseline; not textbook certification. Fixed $100 margin requires replenishment; compounding starts with $100 total. Liquidation stress is approximate.')
    folder=st.text_input('BTCUSDT futures aggTrades folder',r'D:\Strategy\dependency_data\OrderFlow\um\BTCUSDT\aggTrades')
    fee=st.number_input('Fee per side (bps)',min_value=0.,value=5.); slip=st.number_input('Slippage per side (bps)',min_value=0.,value=2.)
    start=pd.Timestamp(start_date,tz='UTC');end=pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1)
    settings=(folder,str(start),str(end),fee,slip)
    if st.button('Run all-pattern baseline',type='primary'):
        st.session_state.pop('phase307_result',None)
        try:
            bar=st.progress(0,text='Loading candle data')
            status=st.empty()
            def update(n,t,label):
                status.write(f'{label} — {n:,}/{t:,}')
                bar.progress(min(1.,max(0.,n/max(1,t))),text=f'Stage progress: {n/max(1,t):.1%}')
            result=execute(load(),folder,Path(__file__).with_name('Phase1_Phase2_19_recognition.zip'),start,end,fee,slip,update)
            bar.progress(1.,text='Completed'); status.success('All reports ready')
            st.session_state['phase307_result']=(settings,result)
        except Exception as e: st.exception(e)
    if 'phase307_result' not in st.session_state:return
    saved,result=st.session_state['phase307_result']
    if saved!=settings:st.warning('Settings changed; rerun.');return
    names=['summary','trades','signal_skips','portfolio_skips','coverage','data_audit']
    st.dataframe(result[0][result[0].scope.eq('ALL')])
    for tab,frame in zip(st.tabs(names),result):
        with tab:st.dataframe(frame)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,frame in zip(names,result):z.writestr(name+'.csv',frame.to_csv(index=False))
        z.writestr('metadata.json',json.dumps(dict(settings=settings,phase='3.07',funding=False,liquidation='conservative candle stress, assumed 0.5% maintenance, not exact exchange liquidation',boundary='fixed frozen experimental proxy; unsupported excluded',fixed_margin='replenishment assumed',unseen_validation=False)))
    st.download_button('Download Phase 3.07 results',out.getvalue(),'Phase3_07_results.zip','application/zip')
