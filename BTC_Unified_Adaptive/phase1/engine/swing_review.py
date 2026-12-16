"""Independent manual swing review; does not change baseline detection."""
import pandas as pd
import io, zipfile, json

def evidence(frame):
    rows=[]
    for t,r in frame[frame.event.ne('')].iterrows():
        for label in r.event.split():
            side='high' if label in ('H','HH','LH','EH') else 'low'
            rows.append(dict(confirmed_at=t,pivot_close=r.pivot_close,label=label,side=side,price=r['last_'+side],delay_minutes=(t-r.pivot_close).total_seconds()/60))
    return pd.DataFrame(rows,columns=['confirmed_at','pivot_close','label','side','price','delay_minutes'])

def render_review(st,s,r,blob):
    import plotly.graph_objects as go
    st.subheader('Gate 1.1 · Independent swing review')
    role=st.selectbox('Review timeframe',list(s),index=2,key='swing_role')
    f=s[role]; f=f.loc[(f.index>pd.Timestamp(r['start'],unit='s',tz='UTC'))&(f.index<=pd.Timestamp(r['end_exclusive'],unit='s',tz='UTC'))]
    if f.empty: st.warning('No candles for review'); return
    size=min(150,len(f)); offset=st.number_input('First candle index',0,max(0,len(f)-size),0,key='swing_offset_'+role); q=f.iloc[offset:offset+size]; ev=evidence(s[role]); ev=ev[(ev.pivot_close>=q.index[0])&(ev.pivot_close<=q.index[-1])&(ev.confirmed_at<=q.index[-1])]
    fig=go.Figure(go.Candlestick(x=q.index,open=q.open,high=q.high,low=q.low,close=q.close,name='Candles'))
    reveal=st.checkbox('Reveal engine swing labels',False,key='swing_reveal')
    if reveal:
        fig.add_scatter(x=ev.pivot_close,y=ev.price,text=ev.label,mode='markers+text',textposition='top center',name='Confirmed pivots (at pivot close)')
    fig.update_layout(xaxis_rangeslider_visible=False,height=550); st.plotly_chart(fig,use_container_width=True)
    st.caption('Chart uses candle close timestamps. Annotate independently before revealing engine labels. Only pivots confirmed by the window end are shown.')
    template=pd.DataFrame({'pivot_close':q.index.astype(str),'expected_high_label':'','expected_low_label':'','notes':''})
    st.download_button('Download blank annotation CSV',template.to_csv(index=False),'annotations.csv')
    uploaded=st.file_uploader('Upload completed independent annotations CSV',type='csv',key='swing_annotations')
    if uploaded is not None:
        try:
            labels=pd.read_csv(uploaded).fillna(''); labels['pivot_close']=pd.to_datetime(labels.pivot_close,utc=True); assert not labels.pivot_close.duplicated().any(); assert labels.pivot_close.isin(q.index).all()
            rows=[]
            for _,row in labels.iterrows():
                for side in ('high','low'):
                    expected=str(row['expected_'+side+'_label']).strip().upper()
                    if not expected: continue
                    allowed={'H','HH','LH','EH','NONE'} if side=='high' else {'L','HL','LL','EL','NONE'}
                    if expected not in allowed: raise ValueError('Invalid annotation: '+expected)
                    matches=ev[(ev.pivot_close==row.pivot_close)&(ev.side==side)]; actual=matches.label.iloc[0] if len(matches) else 'NONE'
                    rows.append({'pivot_close':row.pivot_close,'side':side,'expected':expected,'actual':actual,'match':expected==actual,'notes':row.get('notes','')})
            comparison=pd.DataFrame(rows)
            if comparison.empty: st.warning('No explicit annotations. Use NONE for reviewed non-pivots.'); return
            st.dataframe(comparison); st.write('Agreement on annotated sides:',float(comparison.match.mean())); st.caption('Partial manual review only; not an acceptance decision.')
            buf=io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(blob)) as original, zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
                for name in original.namelist(): z.writestr(name,original.read(name))
                z.writestr('swing_review.csv',comparison.to_csv(index=False)); z.writestr('swing_evidence.csv',ev.to_csv(index=False)); z.writestr('swing_review_scope.json',json.dumps({'role':role,'first':str(q.index[0]),'last':str(q.index[-1]),'annotated_sides':len(comparison),'status':'PARTIAL_MANUAL_REVIEW'}))
            st.download_button('Download swing review report ZIP',buf.getvalue(),'Phase1_Swing_Review.zip','application/zip')
        except Exception as e: st.error('Annotation error: '+str(e))
    if reveal: st.dataframe(ev)
