import io,zipfile
import pandas as pd
from phase30812 import run

def render(st,load,start_date,end_date):
    st.subheader('Phase 3.08.12 · Double Top pattern and opportunity recovery')
    st.warning('Experimental recognition gate and independent SELL tests. No strategy promotion. Requires complete 1-minute candles for replay.')
    folder=st.text_input('Optional order-flow folder',r'D:\Strategy\dependency_data\OrderFlow\um\BTCUSDT\aggTrades')
    start=pd.Timestamp(start_date,tz='UTC'); end=pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1)
    if st.button('Run unified research'):
        st.session_state.pop('p3812',None); bar=st.progress(0)
        try:
            result=run(load(),start,end,folder,lambda n,t,label:bar.progress(min(1.,n/max(t,1)),text=label)); st.session_state['p3812']=(start,end,folder,result); bar.progress(1.)
        except Exception as e: st.exception(e)
    saved=st.session_state.get('p3812')
    if not saved or saved[:3]!=(start,end,folder): return
    result=saved[3]; st.dataframe(result['run_status']); st.dataframe(result['cohort_stats']); st.dataframe(result['summary']); out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,frame in result.items(): z.writestr(name+'.csv',frame.to_csv(index=False))
    st.download_button('Download complete research',out.getvalue(),'Phase3_08_12_results.zip')
    for stage,names in [('Recognition',('refined','alternatives','alternative_audit','manual_review','recognition_audit','recovered_patterns','rejected_pattern_audit')),('Behavior',('candidate_features','baseline_failure_detail','failure_feature_summary')),('Replay',('summary','trades','decisions','run_status','cohort_stats','flow_mismatches','flow_daily','missed_opportunities','recovery_comparison'))]:
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
            for name in names: z.writestr(name+'.csv',result[name].to_csv(index=False))
        st.download_button('Download '+stage,buf.getvalue(),stage+'.zip')

    st.subheader('Pattern chart review')
    import plotly.graph_objects as go
    patterns=pd.concat([result['patterns'],result['alternatives']],ignore_index=True)
    if not patterns.empty:
        selected=st.selectbox('Pattern ID',patterns.review_id.tolist())
        r=patterns[patterns.review_id==selected].iloc[0]; c=result['candles']; w=c[(c.time>=r.first_peak-pd.Timedelta(hours=6))&(c.time<=r.detected_at+pd.Timedelta(hours=12))]
        fig=go.Figure(go.Candlestick(x=w.time,open=w.open,high=w.high,low=w.low,close=w.close))
        fig.add_hline(y=r.upper); fig.add_hline(y=r.neckline)
        for t in (r.first_peak,r.second_peak,r.detected_at): fig.add_shape(type='line',x0=t,x1=t,y0=0,y1=1,yref='paper',line=dict(dash='dot'))
        st.plotly_chart(fig,use_container_width=True); st.write(r.to_dict())
        st.caption('Chart review includes future candles for manual assessment only; no automatic validation.')
