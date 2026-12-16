"""Independent reference scoring; never generates ground truth from predictions."""
import io, json, zipfile, hashlib
import pandas as pd
import numpy as np
VERSIONS=['v112','v113','v114','v115','v116']
LABELS=['UP','DOWN','UNCERTAIN','SIDEWAYS']
KEY=['role','confirmed_at']

def read(raw):
    return pd.read_csv(io.BytesIO(raw) if isinstance(raw,bytes) else io.StringIO(raw))

def predictions(extra,frames,report):
    d=read(extra['v116_states.csv']); d.confirmed_at=pd.to_datetime(d.confirmed_at,utc=True)
    d=d.rename(columns={'market_direction':'v116'})
    # Original closed-candle direction is a baseline, not independent truth.
    base=pd.concat([f[['trend']].assign(role=k).reset_index(names='confirmed_at') for k,f in frames.items()])
    d=d.merge(base.rename(columns={'trend':'v112'}),on=KEY,how='left',validate='one_to_one')
    return d.sort_values(KEY).reset_index(drop=True)

def template(d):
    t=d[KEY].copy(); t['expected_direction']=''; t['notes']=''; return t

def score(d,labels):
    d=d.copy(); d.confirmed_at=pd.to_datetime(d.confirmed_at,utc=True)
    l=labels.copy(); l.confirmed_at=pd.to_datetime(l.confirmed_at,utc=True); l.expected_direction=l.expected_direction.fillna('').str.strip().str.upper()
    if l.duplicated(KEY).any() or not l.expected_direction.isin(['']+LABELS).all(): raise ValueError('Duplicate keys or invalid reference labels')
    if len(l.merge(d[KEY],on=KEY,how='left',indicator=True).query('_merge != "both"')): raise ValueError('Reference contains out-of-scope candles')
    q=d.merge(l[KEY+['expected_direction']],on=KEY,how='left',validate='one_to_one'); q.expected_direction=q.expected_direction.fillna(''); rows=[]; errors=[]; confusion=[]
    for role,g in [('ALL',q),*q.groupby('role')]:
        reviewed=g[g.expected_direction.ne('')]
        for v in VERSIONS:
            actual=reviewed[v].fillna('MISSING'); correct=actual.eq(reviewed.expected_direction); n=len(reviewed)
            rows.append(dict(role=role,version=v,total=len(g),reviewed=n,correct=int(correct.sum()),accuracy=float(correct.mean()) if n else None,missing=int(actual.eq('MISSING').sum())))
            for label in LABELS:
                tp=int((actual.eq(label)&reviewed.expected_direction.eq(label)).sum()); fp=int((actual.eq(label)&reviewed.expected_direction.ne(label)).sum()); fn=int((actual.ne(label)&reviewed.expected_direction.eq(label)).sum())
                confusion.append(dict(role=role,version=v,label=label,tp=tp,fp=fp,fn=fn,precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None))
            if role!='ALL': errors.append(reviewed.loc[~correct,KEY+['expected_direction',v]].rename(columns={v:'actual'}).assign(version=v))
    return pd.DataFrame(rows),pd.DataFrame(confusion),pd.concat(errors,ignore_index=True)

def build(frames,report,extra,progress):
    progress('Phase 1.17 version alignment'); d=predictions(extra,frames,report)
    progress('Phase 1.17 event review queue'); queue=d[d.external_event.fillna('').ne('')][KEY+['external_event','close','protected_price']].copy(); queue['review']=''; queue['notes']=''
    progress('Phase 1.17 independent scoring setup'); t=template(d); m,c,e=score(d,t)
    return {'v117_predictions.csv':d.to_csv(index=False),'v117_reference.csv':t.to_csv(index=False),'v117_event_review.csv':queue.to_csv(index=False),'v117_metrics.csv':m.to_csv(index=False),'v117_class_metrics.csv':c.to_csv(index=False),'v117_errors.csv':e.to_csv(index=False),'v117_status.json':json.dumps({'phase2_allowed':False,'independent_accuracy':None,'baseline':'v112 original closed candle trend, not full hierarchy','status':'AWAITING_REFERENCE'})}

def render(st,blob,report):
    import plotly.graph_objects as go
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        d=read(z.read('v117_predictions.csv')); queue=read(z.read('v117_event_review.csv'))
    d.confirmed_at=pd.to_datetime(d.confirmed_at,utc=True)
    st.subheader('Phase 1.17 · Independent market structure accuracy lab')
    st.caption('Blind mode hides predictions. Review only candles available at the selected close. SIDEWAYS is a distinct reference class; older engines may not emit it.')
    role=st.selectbox('Review role',d.role.unique(),key='v117_role'); q=d[d.role.eq(role)].reset_index(drop=True)
    i=int(st.number_input('Candle to review',0,len(q)-1,0,key='v117_i_'+role)); w=q.iloc[max(0,i-149):i+1]; row=q.iloc[i]
    reveal=st.checkbox('Reveal engine predictions after independent labeling',key='v117_reveal')
    fig=go.Figure(go.Candlestick(x=w.confirmed_at,open=w.open,high=w.high,low=w.low,close=w.close))
    if reveal:
        for col in ['protected_price','external_high','external_low']:
            fig.add_scatter(x=w.confirmed_at,y=w[col],name=col,mode='lines',connectgaps=False)
        events=w[w.external_event.fillna('').ne('')]; fig.add_scatter(x=events.confirmed_at,y=events.close,text=events.external_event,mode='markers',name='External events')
        st.dataframe(row[VERSIONS+['external_event','condition']].to_frame('value'))
    fig.update_layout(height=520,xaxis_rangeslider_visible=False); st.plotly_chart(fig,use_container_width=True)
    identity=hashlib.sha256((report['data_sha256']+str(report['roles_minutes'])+str(report['pivot'])).encode()).hexdigest(); store=st.session_state.setdefault('v117_labels',{}).setdefault(identity,{})
    key=(role,str(row.confirmed_at)); label=st.selectbox('Independent direction',['']+LABELS,key='v117_label_'+identity+str(key)); notes=st.text_input('Reference notes',key='v117_notes_'+identity+str(key))
    if st.button('Save reference label',key='v117_save'): store[key]=(label,notes)
    t=template(d); t['expected_direction']=[store.get((r,str(t)),('',''))[0] for r,t in zip(d.role,d.confirmed_at)]; t['notes']=[store.get((r,str(t)),('',''))[1] for r,t in zip(d.role,d.confirmed_at)]
    st.download_button('Download reference CSV (save your work)',t.to_csv(index=False),'v117_reference.csv')
    up=st.file_uploader('Import independently completed reference CSV',type='csv',key='v117_upload_'+identity)
    if up: t=read(up.getvalue())
    try: m,c,e=score(d,t)
    except Exception as exc: st.error(str(exc)); return blob
    st.dataframe(m); st.dataframe(c); st.dataframe(e); st.caption('Partial labels are exploratory; no automatic promotion. Reference labels must be independent.')
    st.download_button('Download event review queue',queue.to_csv(index=False),'v117_event_review.csv'); st.dataframe(queue[queue.role.eq(role)])
    out=io.BytesIO(); updates={'v117_reference.csv':t.to_csv(index=False),'v117_metrics.csv':m.to_csv(index=False),'v117_class_metrics.csv':c.to_csv(index=False),'v117_errors.csv':e.to_csv(index=False),'v117_status.json':json.dumps({'phase2_allowed':False,'reviewed':int(m.iloc[0].reviewed),'status':'EXPLORATORY_REFERENCE_SCORES','reference_sha256':hashlib.sha256(t.to_csv(index=False).encode()).hexdigest()})}
    with zipfile.ZipFile(io.BytesIO(blob)) as old,zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name in old.namelist():
            if name not in updates: z.writestr(name,old.read(name))
        for name,value in updates.items(): z.writestr(name,value)
    return out.getvalue()
