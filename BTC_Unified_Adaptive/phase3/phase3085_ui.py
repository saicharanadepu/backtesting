import io,zipfile,json
import pandas as pd
from phase3085 import execute

def render(st,load,start_date,end_date):
    st.subheader('Phase 3.08.5 · Trend significance and textbook Double Top gate')
    st.info('Recognition first. No trade optimization until independent chart review. Numerical thresholds are research hypotheses, not textbook prescriptions.')
    start=pd.Timestamp(start_date,tz='UTC'); end=pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1)
    if st.button('Scan complete historical period'):
        bar=st.progress(0)
        try:
            result=execute(load(),start,end,lambda n,t,label:bar.progress(n/t,text=label)); bar.progress(1.); st.session_state['p385']=(start,end,result)
        except Exception as e: st.exception(e)
    saved=st.session_state.get('p385')
    if not saved or saved[:2]!=(start,end): return
    result=saved[2]; p=result['patterns']; st.write('Pattern reviews:',len(p))
    if len(p):
        import plotly.graph_objects as go
        st.dataframe(p.groupby(['significance','status']).size().rename('count'))
        rid=st.selectbox('Review actual pattern',p.review_id.tolist()); r=p[p.review_id==rid].iloc[0]; b=result['candles']; b=b[(b.time>=r.first_peak-pd.Timedelta(hours=12))&(b.time<=r.detected_at+pd.Timedelta(hours=12))]
        fig=go.Figure(go.Candlestick(x=b.time,open=b.open,high=b.high,low=b.low,close=b.close)); fig.add_hline(y=r.upper); fig.add_hline(y=r.neckline); fig.add_vline(x=r.detected_at.timestamp()*1000); st.plotly_chart(fig); st.write(r.to_dict())
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,frame in result.items(): z.writestr(name+'.csv',frame.to_csv(index=False))
        z.writestr('metadata.json',json.dumps(dict(phase='3.08.5',start=str(start),end=str(end),trade_gate='BLOCKED_PENDING_INDEPENDENT_REVIEW',thresholds='experimental',unseen_validation=False)))
    st.download_button('Download recognition results',out.getvalue(),'Phase3_08_5_results.zip')
