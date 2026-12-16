import io,json,zipfile
from pathlib import Path
import pandas as pd
from phase3069 import execute, ValidationError

def render(st,load,start_date,end_date):
    st.subheader('Phase 3.06.9 · Balanced adaptive loss protection')
    st.caption('Build 3.06.9-r1 | '+str(Path(__file__).resolve()))
    folder=st.text_input('BTCUSDT futures aggTrades folder',r'D:\Strategy\dependency_data\OrderFlow\um\BTCUSDT\aggTrades')
    fee=st.number_input('Fee per side (bps)',min_value=0.,value=5.); slip=st.number_input('Slippage per side (bps)',min_value=0.,value=2.)
    start=pd.Timestamp(start_date,tz='UTC');end=pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1); settings=(folder,str(start),str(end),fee,slip)
    if st.button('Run Phase 3.06.9 (66 configurations)',type='primary'):
        st.session_state.pop('phase3069_result',None)
        st.session_state.pop('phase3069_validation',None)
        try:
            bar=st.progress(0); result=execute(load(),folder,Path(__file__).with_name('Phase1_Phase2_19_recognition.zip'),start,end,fee,slip,lambda n,t:bar.progress(n/t,text=f'{n}/{t} '+('days processed' if t!=66 else 'configurations'))); st.session_state['phase3069_result']=(settings,result)
        except ValidationError as e:
            st.session_state['phase3069_validation']=(settings,e.counts,e.audit,e.mismatches)
        except Exception as e:
            st.error(f"{type(e).__name__}: {e}")
            st.exception(e)
    if 'phase3069_validation' in st.session_state:
        saved,counts,audit,mismatches=st.session_state['phase3069_validation']
        if saved==settings and 'phase3069_result' not in st.session_state:
            st.error('Validation failed within the selected dates. No backtest was run.')
            st.json(counts); st.dataframe(mismatches.head(200)); st.dataframe(audit)
            out=io.BytesIO()
            with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
                z.writestr('validation.json',json.dumps(counts)); z.writestr('data_audit.csv',audit.to_csv(index=False)); z.writestr('mismatches.csv',mismatches.to_csv(index=False))
            st.download_button('Download validation report',out.getvalue(),'Phase3_06_9_validation.zip','application/zip')
    if 'phase3069_result' not in st.session_state:return
    saved,result=st.session_state['phase3069_result']
    if saved!=settings:st.warning('Settings changed; rerun.');return
    quarantined=result[-1].loc[result[-1]['price_quarantined']]
    if len(quarantined):
        st.warning(f'{len(quarantined)} price-only discrepancies quarantined; dependent order-flow signals suppressed. Candle execution unchanged.')
        st.dataframe(quarantined)
    names=['summary','trades','skips','comparison','data_audit','signal_diagnostics','features']
    for tab,frame in zip(st.tabs(names),result):
        with tab:st.dataframe(frame)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,frame in zip(names,result):z.writestr(name+'.csv',frame.to_csv(index=False))
        z.writestr('metadata.json',json.dumps(dict(phase='3.06.9 pilot',settings=settings,funding=False,price_quarantine_policy='price-only <= $1 and <= 0.1% of bars; suppress dependent signals',price_bin=10,profile='developing UTC session contiguous 70% area',imbalance='diagonal adjacent $10 bins, three stacked levels',absorption='proxy',unseen_validation=False)))
    st.download_button('Download Phase 3.06.9 results',out.getvalue(),'Phase3_06_9_results.zip','application/zip')
