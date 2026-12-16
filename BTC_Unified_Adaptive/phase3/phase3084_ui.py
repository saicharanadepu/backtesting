import io,zipfile,json
import pandas as pd
from phase3084 import execute

def render(st,load,start_date,end_date):
    st.subheader('Phase 3.08.4 · Double Top lifecycle pilot')
    st.caption('Independent candle discovery; SELL only; fixed 5 bps fee and 2 bps slippage per side. No funding or order-flow validation yet.')
    start=pd.Timestamp(start_date,tz='UTC'); end=pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1)
    if st.button('Run lifecycle research'):
        bar=st.progress(0)
        try:
            result=execute(load(),start,end,lambda n,t,label:bar.progress(n/t,text=label)); bar.progress(1.); st.session_state['p384']=(start,end,result)
        except Exception as e: st.exception(e)
    saved=st.session_state.get('p384')
    if not saved or saved[:2]!=(start,end): return
    result=saved[2]; out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,frame in result.items():
            with st.expander(name): st.dataframe(frame)
            z.writestr(name+'.csv',frame.to_csv(index=False))
        z.writestr('metadata.json',json.dumps(dict(phase='3.08.4 pilot',start=str(start),end=str(end),funding=False,unseen_validation=False)))
    st.download_button('Download results',out.getvalue(),'Phase3_08_4_results.zip')
