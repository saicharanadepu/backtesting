import io,zipfile,pandas as pd
from phase308_bottom_v3 import run_study as run
from db_recovery_study import run as recover
from db_recovery import VARIANTS

def render(st,load,start_date,end_date):
    st.subheader('Phase 3.08.4 · Double Bottom frozen profitable candidates')
    st.caption('BUY only · 15m closed candles · experimental research')
    start=pd.Timestamp(start_date,tz='UTC'); end=pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1)
    if st.button('Run 135 profitable configurations only'):
        bar=st.progress(0)
        try:
            st.session_state['db3084']=(start,end,run(load(),start,end,lambda n,t,s:bar.progress(min(n/max(t,1),1.),text=s))); bar.progress(1.)
        except Exception as e: st.exception(e)
    variants=st.multiselect('Independent recovery confirmations',list(VARIANTS[1:]),default=list(VARIANTS[1:]),key='db_recovery_variants')
    if st.button('Run Phase 3.08.5 failure recovery'):
        bar=st.progress(0)
        try:
            st.session_state['db3085']=(start,end,recover(load(),start,end,lambda n,t,s:bar.progress(min(n/max(t,1),1.),text=s),variants)); bar.progress(1.)
        except Exception as e: st.exception(e)
    rec=st.session_state.get('db3085')
    if rec and rec[:2]==(start,end):
        for k in ('summary','trade_comparison'): st.dataframe(rec[2][k])
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in rec[2].items(): z.writestr(k+'.csv',v.to_csv(index=False))
        st.download_button('Download recovery report',buf.getvalue(),'Phase3_08_5_DoubleBottom_recovery.zip')
    from db3086 import run as improve, ADDITIONS
    st.subheader('Phase 3.08.6 · Frozen parent confirmation combinations')
    additions=st.multiselect('Additional independent confirmations',list(ADDITIONS),default=list(ADDITIONS),key='db3086_additions')
    if st.button('Run Phase 3.08.6'):
        bar=st.progress(0)
        try:
            st.session_state['db3086']=(start,end,improve(load(),start,end,lambda n,t,s:bar.progress(min(n/max(t,1),1.),text=s),additions)); bar.progress(1.)
        except Exception as e: st.exception(e)
    improved=st.session_state.get('db3086')
    if improved and improved[:2]==(start,end):
        result=improved[2]
        for k in ('summary','trade_comparison','remaining_losses'):
            st.dataframe(result[k]); st.download_button('Download 3086 '+k,result[k].to_csv(index=False),'3086_'+k+'.csv')
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in result.items(): z.writestr(k+'.csv',v.to_csv(index=False))
        st.download_button('Download Phase 3.08.6 report',buf.getvalue(),'Phase3_08_6_DoubleBottom_results.zip')
    saved=st.session_state.get('db3084')
    if not saved or saved[:2]!=(start,end): return
    result=saved[2]
    for k in ('status','summary','selected','rejected','decisions','entry_confirmation_audit'): st.dataframe(result[k]); st.download_button('Download '+k,result[k].to_csv(index=False),k+'.csv')
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for k,v in result.items(): z.writestr(k+'.csv',v.to_csv(index=False))
    st.download_button('Download complete report',out.getvalue(),'Phase3_08_4_DoubleBottom_profitable_results.zip')
