import io,zipfile,json
import pandas as pd
from pathlib import Path
from phase1_ui import audit,MAP
from phase2_engine import run

def render(st,load,start_date,end_date):
    st.subheader('Phase 2.01 · Price Action Pattern Intelligence'); st.info('PA01 Bull Flag only. Frozen V1.13 context is provisional. Independent research, not live trading.')
    tf=st.selectbox('Pattern timeframe',list(MAP),index=0,key='p2tf'); fee=st.number_input('Fee per side (%)',0.,1.,.04,key='p2fee'); slip=st.number_input('Slippage per side (%)',0.,1.,.02,key='p2slip'); minimum=st.number_input('Minimum completed trades',1,100000,500,key='p2min')
    if st.button('Run PA01 research',type='primary'):
        st.session_state.pop('p2_result',None); bar=st.progress(0); log=st.empty(); steps=[]
        def progress(name):
            steps.append(name); log.write(' → '.join(steps)); bar.progress(min(.95,len(steps)/12))
        try:
            start=pd.Timestamp(start_date,tz='UTC'); end=pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1); frames,_,meta=audit(load(),int(start.timestamp()),int(end.timestamp()),MAP[tf],2,progress); result=run(frames,start,end,fee/100,slip/100,int(minimum),progress); buf=io.BytesIO()
            with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
                for k,v in result.items(): z.writestr(k+'.csv',v.to_csv(index=False))
                z.writestr('metadata.json',json.dumps(dict(meta,phase='2.01',pattern='PA01',fee=fee/100,slippage=slip/100,minimum=int(minimum),limitations='BUY only; fixed heuristic; no independent labels; holdout is chronological, not independently certified; setup candle execution; conservative stop-first ambiguity'),indent=2))
            path=Path.home()/'.btc_backtesting'/'phase2_reports'; path.mkdir(parents=True,exist_ok=True); (path/('Phase2.01_'+pd.Timestamp.now(tz='UTC').strftime('%Y%m%d_%H%M%S')+'.zip')).write_bytes(buf.getvalue()); st.session_state['p2_result']=(result,buf.getvalue()); bar.progress(1.)
        except Exception as exc: st.exception(exc)
    if 'p2_result' in st.session_state:
        result,blob=st.session_state['p2_result']; st.download_button('Download Phase2.01 report',blob,'Phase2.01_Report.zip','application/zip'); st.caption('Each method is an independent experiment; do not sum them as a portfolio.')
        for k,v in result.items():
            st.write(k.title()); st.dataframe(v,use_container_width=True); st.download_button('Download '+k,v.to_csv(index=False),k+'.csv',key='p2dl'+k)
