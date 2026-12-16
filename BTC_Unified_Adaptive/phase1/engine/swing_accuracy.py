"""Exact candle, same-side independent swing scoring. Blank means unreviewed."""
import pandas as pd
import json, io, zipfile, hashlib
from swing_review import evidence

def score(labels, candles, events):
    labels=labels.fillna('').copy(); labels['pivot_close']=pd.to_datetime(labels.pivot_close,utc=True)
    if labels.pivot_close.duplicated().any() or not labels.pivot_close.isin(candles.index).all(): raise ValueError('Duplicate or out-of-scope candle timestamps')
    rows=[]
    for t in candles.index:
        for side,allowed in [('high',{'H','HH','LH','EH','NONE'}),('low',{'L','HL','LL','EL','NONE'})]:
            x=labels.loc[labels.pivot_close.eq(t),'expected_'+side+'_label']; expected=str(x.iloc[0]).strip().upper() if len(x) else ''
            if expected and expected not in allowed: raise ValueError('Invalid label '+expected)
            e=events[(events.pivot_close==t)&(events.side==side)]
            actual=e.label.iloc[0] if len(e) else 'NONE'
            outcome='UNREVIEWED' if not expected else 'TN' if expected==actual=='NONE' else 'FP' if expected=='NONE' else 'FN' if actual=='NONE' else 'TP'
            rows.append(dict(pivot_close=t,side=side,expected=expected,actual=actual,outcome=outcome,label_correct=expected==actual if outcome=='TP' else None,delay_minutes=float(e.delay_minutes.iloc[0]) if len(e) else None))
    d=pd.DataFrame(rows); c=d.outcome.value_counts(); tp,fp,fn=[int(c.get(k,0)) for k in ('TP','FP','FN')]; complete=not c.get('UNREVIEWED',0)
    ratio=lambda a,b: a/b if b else None
    return d,dict(status='SCORED_NOT_VALIDATED' if complete else 'AWAITING_COMPLETE_LABELS',reviewed=int(len(d)-c.get('UNREVIEWED',0)),total=len(d),correct=tp,false=fp,missed=fn,precision=ratio(tp,tp+fp) if complete else None,recall=ratio(tp,tp+fn) if complete else None,classification_accuracy=ratio(int(d.loc[d.outcome.eq('TP'),'label_correct'].sum()),tp) if complete else None,mean_confirmation_delay_minutes=float(d.loc[d.outcome.eq('TP'),'delay_minutes'].mean()) if tp else None)

def render(st,s,r,blob):
    import plotly.graph_objects as go
    st.subheader('Gate 1.1 · Focused swing accuracy')
    role=st.selectbox('Accuracy timeframe',list(s),index=2,key='accuracy_role'); f=s[role]; start=pd.Timestamp(r['start'],unit='s',tz='UTC'); end=pd.Timestamp(r['end_exclusive'],unit='s',tz='UTC'); q=f[(f.index>start)&(f.index<=end)]
    if q.empty: raise ValueError('No review candles')
    # Exclude final n bars whose pivots cannot yet be confirmed.
    q=q.iloc[:-int(r['pivot'])]
    if len(q)>1000:
        offset=int(st.number_input('Review window start candle',0,len(q)-1,0,key='review_offset_'+role)); q=q.iloc[offset:offset+1000]
    ev=evidence(f); ev=ev[ev.pivot_close.isin(q.index)&(pd.to_datetime(ev.confirmed_at,utc=True)<=end)]
    if q.empty: raise ValueError('Insufficient review candles')
    chart=go.Figure(go.Candlestick(x=q.index,open=q.open,high=q.high,low=q.low,close=q.close)); chart.update_layout(height=550,xaxis_rangeslider_visible=False)
    st.plotly_chart(chart,use_container_width=True); st.caption('Blind chart. Label both sides of every candle, using NONE for no meaningful swing. Final pivot-width candles excluded. Exact timestamp matching; labels must be independent.')
    template=pd.DataFrame({'pivot_close':q.index.astype(str),'expected_high_label':'','expected_low_label':''}); st.download_button('Download blind annotation template',template.to_csv(index=False),'swing_annotations.csv')
    up=st.file_uploader('Upload independently completed labels',type='csv',key='accuracy_upload'); raw=up.getvalue() if up else template.to_csv(index=False).encode()
    try: d,m=score(pd.read_csv(io.BytesIO(raw)),q,ev)
    except Exception as exc:
        st.error('Invalid annotations: '+str(exc)); raw=template.to_csv(index=False).encode(); d,m=score(template,q,ev); m['annotation_error']=str(exc)
    m.update(role=role,matching='exact candle and side',reference_sha256=hashlib.sha256(raw).hexdigest(),baseline_pivot=r['pivot']); st.json(m)
    if up and 'annotation_error' not in m: st.dataframe(d)
    from swing_tuning import compare
    tuning, decisions=compare(f,q,pd.read_csv(io.BytesIO(raw)),r['pivot'])
    st.dataframe(tuning)
    out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(blob)) as old,zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name in old.namelist():
            if name not in ('report.json','validation_gates.json'): z.writestr(name,old.read(name))
        report=dict(r,swing_accuracy_status=m['status'],review_role=role)
        gates=json.loads(old.read('validation_gates.json')); gates['1.1']=m['status']; gates['phase2_allowed']=False
        z.writestr('report.json',json.dumps(report,indent=2)); z.writestr('validation_gates.json',json.dumps(gates,indent=2))
        z.writestr('swing_tuning_summary.csv',tuning.to_csv(index=False)); z.writestr('swing_tuning_decisions.csv',decisions.to_csv(index=False))
        z.writestr('accuracy_reference.csv',raw); z.writestr('accuracy_comparison.csv',d.to_csv(index=False)); z.writestr('accuracy_metrics.json',json.dumps(m,indent=2)); z.writestr('accuracy_candles.csv',q[['open','high','low','close']].to_csv()); z.writestr('accuracy_engine_swings.csv',ev.to_csv(index=False))
    return out.getvalue()
