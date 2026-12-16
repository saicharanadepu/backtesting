import io,zipfile
import pandas as pd
from phase3087 import run

def render(st,load,start_date,end_date):
    st.subheader('Phase 3.08.7 · Unified Double Top research')
    st.warning('Experimental recognition gate and independent SELL tests. No strategy promotion. Requires complete 1-minute candles for replay.')
    folder=st.text_input('Optional order-flow folder',r'D:\Strategy\dependency_data\OrderFlow\um\BTCUSDT\aggTrades')
    start=pd.Timestamp(start_date,tz='UTC'); end=pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1)
    if st.button('Run unified research'):
        st.session_state.pop('p387',None); bar=st.progress(0)
        try:
            result=run(load(),start,end,folder,lambda n,t,label:bar.progress(min(1.,n/max(t,1)),text=label)); st.session_state['p387']=(start,end,folder,result); bar.progress(1.)
        except Exception as e: st.exception(e)
    saved=st.session_state.get('p387')
    if not saved or saved[:3]!=(start,end,folder): return
    result=saved[3]; st.dataframe(result['run_status']); st.dataframe(result['summary']); out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,frame in result.items(): z.writestr(name+'.csv',frame.to_csv(index=False))
    st.download_button('Download complete research',out.getvalue(),'Phase3_08_7_results.zip')
    for stage,names in [('Recognition',('refined','alternatives','manual_review')),('Replay',('summary','trades','decisions','run_status'))]:
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
            for name in names: z.writestr(name+'.csv',result[name].to_csv(index=False))
        st.download_button('Download '+stage,buf.getvalue(),stage+'.zip')
