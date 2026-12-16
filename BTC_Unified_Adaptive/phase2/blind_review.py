from pathlib import Path
import json,hashlib
import pandas as pd
import streamlit as st
import plotly.graph_objects as go

def score(f,pattern,day,labels):
    start=pd.Timestamp(day,tz='UTC')
    end=start+pd.Timedelta(days=1)
    q=f.loc[(f.pattern==pattern)&(f.end>=start)&(f.end<end)].sort_values('detected_at')
    expected=set(pd.to_datetime(labels,utc=True))
    hits=[];details=[]
    for r in q.itertuples():
        hit=r.end in expected
        if hit:
            expected.remove(r.end)
            hits.append(r.confirmation_bars)
        details.append([r.end,r.detected_at,'match' if hit else 'extra',r.reason,r.review_id])
    for t in sorted(expected):details.append([t,None,'missed','',None])
    return dict(pattern=pattern,date=day,tp=len(hits),fp=len(q)-len(hits),fn=len(expected),delay_bars=sum(hits)),pd.DataFrame(details,columns=['anchor','detection','result','context','id'])

def render(root):
    base=root/'results'
    if not all((base/f'latest{i}.txt').exists() for i in [1,2]):return st.info('Run Phase 1 + 2 first.')
    a,b=[base/(base/f'latest{i}.txt').read_text() for i in [1,2]]
    if json.loads((b/'manifest.json').read_text())['parent']!=a.name:return st.warning('Run Phase 2 on the latest replay.')
    for folder,name in [(a,'price15.csv'),(b,'patterns.csv')]:
        if hashlib.sha256((folder/name).read_bytes()).hexdigest()!=json.loads((folder/'manifest.json').read_text())['files'][name]:return st.error('Result changed. Rerun the phases.')
    x=pd.read_csv(a/'price15.csv')
    x.index=pd.to_datetime(x.utc_close,utc=True)
    days=[str(k) for k,v in x.groupby(x.index.date) if len(v)==96]
    if not days:return st.info('No complete UTC day.')
    pattern=st.selectbox('Pattern',Path(__file__).with_name('catalog.txt').read_text().splitlines())
    day=st.selectbox('UTC day to review',days)
    key=pattern+'_'+day
    folder=b/'labels';folder.mkdir(exist_ok=True)
    file=folder/(key+'.json')
    start=pd.Timestamp(day,tz='UTC')
    view=x.loc[(x.index>=start-pd.Timedelta(days=2))&(x.index<start+pd.Timedelta(days=1))]
    fig=go.Figure(go.Candlestick(x=view.index,open=view.open,high=view.high,low=view.low,close=view.close))
    fig.add_vline(x=start.to_pydatetime())
    fig.update_layout(template='plotly_white',height=510,xaxis_rangeslider_visible=False)
    st.plotly_chart(fig)
    st.caption('Review the entire UTC day to the right of the line. Mark each final formation anchor at candle close, e.g. the second peak of a Double Top or breakout close of a flag. Earlier candles are context. One event per pattern per anchor. Exact matching. Leave empty only for a verified negative day.')
    if not file.exists():
        with st.form(key+b.name):
            labels=st.multiselect('Anchor closes • UTC',x.loc[day].index.astype(str).tolist())
            done=st.checkbox('I reviewed the entire day without seeing detections for this window.')
            if st.form_submit_button('Save and reveal'):
                if not done:return st.warning('Confirm complete review first.')
                with file.open('x') as h:json.dump(dict(pattern=pattern,day=day,labels=labels),h)
                st.rerun()
        return
    f=pd.read_csv(b/'patterns.csv')
    for col in ('end','detected_at'):f[col]=pd.to_datetime(f[col],utc=True)
    setups=pd.read_csv(b/'setups.csv')
    accepted=f.merge(setups[['review_id','setup_at']],on='review_id',validate='one_to_one')
    accepted.detected_at=pd.to_datetime(accepted.setup_at,utc=True)
    accepted.confirmation_bars=(accepted.detected_at-accepted.end).dt.total_seconds()/900
    rows=[]
    for p in sorted(folder.glob('*.json')):
        rec=json.loads(p.read_text())
        stats,details=score(f,**rec)
        rows.append(dict(stats,stage='Recognition'))
        after,filtered=score(accepted,**rec)
        rows.append(dict(after,stage='Setup'))
        if p==file:
            st.write('All candidates')
            st.dataframe(details)
            st.write('After context and confirmation')
            st.dataframe(filtered)
    report=pd.DataFrame(rows).groupby(['pattern','stage']).agg(days=('date','size'),tp=('tp','sum'),fp=('fp','sum'),fn=('fn','sum'),delay_bars=('delay_bars','sum'))
    report['precision']=report.tp/(report.tp+report.fp)
    report['recall']=report.tp/(report.tp+report.fn)
    report['mean_delay_min']=15*report.delay_bars/report.tp
    st.caption('Reviewed days only. Compare raw recognition with setups. Recent pending breaks can remain unmatched. Duplicates count as extras. Undefined metrics are blank. Review labels are locked for this run.')
    st.dataframe(report)
    st.download_button('Export reviewed metrics',report.to_csv(),'review.csv')
