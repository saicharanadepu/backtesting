import hashlib,json,io,zipfile
from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
from phase2_recognition import bars15,review_windows
from phase2_all_recognition import scan,summary,SCENARIOS

def render(st,load,start_date,end_date,combined=False,tuned=False):
    import time,queue
    from concurrent.futures import ThreadPoolExecutor
    from phase2_combined_recognition import run
    if tuned:
        from phase2_independent_lifecycle import run
    st.subheader('Phase 2.19 · Tuned contextual recognition' if tuned else 'Phase 2.07 · Combined recognition baseline' if combined else 'Phase 2.06 · All-pattern recognition audit')
    st.info('All 39 legacy models plus two flag challengers. No trades. Accuracy requires independent labels. Liquidity sweep is catalog audit only; trading research remains Phase 3.')
    start=pd.Timestamp(start_date,tz='UTC'); end=pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1)
    session='recognition219' if tuned else 'recognition207' if combined else 'recognition206'
    if st.button('Run Phase 1 + Phase 2 recognition' if combined else 'Scan all 39 patterns',type='primary'):
        try:
            if combined:
                messages=queue.Queue(); status=st.empty(); bar=st.progress(0); started=time.monotonic(); data=load()
                with ThreadPoolExecutor(max_workers=1) as pool:
                    future=pool.submit(run,data,start,end,messages.put); msg='Starting'
                    while not future.done():
                        try:
                            while True: msg=messages.get_nowait()
                        except queue.Empty: pass
                        status.info(f'{msg} · {time.monotonic()-started:.0f}s elapsed')
                        import re
                        m=re.search(r'(\d+)/(\d+)',msg)
                        if m and int(m[2]): bar.progress(min(1.,int(m[1])/int(m[2])),text='Current substage')
                        time.sleep(.5)
                    result=future.result(); b,d,states,groups,meta=result[:5]
                    if tuned: st.session_state[session+'_discovery']=result[5]
                del data
                bar.progress(1.); status.success('Combined scan complete')
            else:
                b=bars15(load(),int(start.timestamp()),int(end.timestamp())); bar=st.progress(0)
                d=scan(b,lambda n,t:bar.progress(min(1.,n/max(1,t)),text=f'Current scan pass: {n}/{t} candles'))
                cut=len(b)//2; p=scan(b.iloc[:cut]); cols=['pattern','model','detected_at','start','end','side']; a=d[d.detected_at<=b.index[cut-1]][cols].reset_index(drop=True); pd.testing.assert_frame_equal(a,p[cols].reset_index(drop=True),check_dtype=False)
                d=d[d.detected_at.between(start+pd.Timedelta(seconds=1),end)].reset_index(drop=True); bar.progress(1.)
            digest=hashlib.sha256(pd.util.hash_pandas_object(b,index=True).values.tobytes()+str(start).encode()+str(end).encode()+b''.join(Path(__file__).with_name(n).read_bytes() for n in ['phase2_all_recognition.py','local_pattern_geometry.py','phase2_recognition.py','phase2_tuned_recognition.py','phase2_mtf_recognition.py','phase2_structural_recognition.py','phase2_complete_recognition.py','phase2_correctness_recognition.py','phase2_geometry_recognition.py','phase2_integrated_geometry.py','phase2_shape_expansion.py','phase2_robust_shapes.py','phase2_pattern_correction.py','phase2_independent_discovery.py','phase2_independent_lifecycle.py'])).hexdigest()
            st.session_state[session]=(b,d,digest,start,end)
            if combined: st.session_state[session+'_extra']=(states,groups,meta)
        except Exception as e: st.exception(e)
    if session not in st.session_state:return
    b,d,digest,a,z=st.session_state[session]
    if (a,z)!=(start,end):st.warning('Dates changed: scan again.');return
    root=Path.home()/'.btc_backtesting'/session;root.mkdir(parents=True,exist_ok=True);path=root/(digest+'.json'); saved=json.loads(path.read_text()) if path.exists() else {}
    cols=['pattern','model','window_id','tp','fp','fn','note','complete']; labels=pd.DataFrame(saved.values(),columns=cols)
    if combined:
        states,groups,meta=st.session_state[session+'_extra']; st.dataframe(groups);
        if tuned:
            new=st.session_state[session+'_discovery']; st.subheader('Independent flag lifecycle'); st.dataframe(new); st.dataframe(new.groupby(['pattern','context_status','lifecycle'],dropna=False).size().reset_index(name='count'))
            if not new.empty:
                j=st.number_input('Independent candidate chart',0,len(new)-1,0); r=new.iloc[j]; chart=b.loc[r.pole_start:r.detected_at+pd.Timedelta(minutes=750)]; fig=go.Figure(go.Candlestick(x=chart.index,open=chart.open,high=chart.high,low=chart.low,close=chart.close)); fig.add_vrect(x0=r.start,x1=r.detected_at,fillcolor='blue',opacity=.1,line_width=0); fig.update_layout(xaxis_rangeslider_visible=False); st.plotly_chart(fig,use_container_width=True)

        if tuned: st.dataframe(d.groupby(['pattern','baseline_context_status','context_status_208','context_status','routing_reason']).size().reset_index(name='count')); st.dataframe(d.groupby(['pattern','lifecycle_status']).size().reset_index(name='count'))
        st.dataframe(d.groupby(['pattern','model','context_status']).size().reset_index(name='count'))
    st.dataframe(summary(d,labels)); pattern=st.selectbox('Pattern to review',SCENARIOS); model=st.selectbox('Detector',['Legacy geometry']+(['Flag challenger'] if pattern in ('Bull Flag Continuation','Bear Flag Continuation') else [])); q=d[(d.pattern==pattern)&(d.model==model)]; w=review_windows(b,q,start,end)
    if w.empty:return
    i=st.number_input('Review window',0,len(w)-1,0); r=w.iloc[i]; key=f'{pattern}|{model}|{r.window_id}'; old=saved.get(key,{}); chart=b.loc[r.start-pd.Timedelta(days=6):r.end]; candidates=q[q.detected_at.between(r.start,r.end)]
    fig=go.Figure(go.Candlestick(x=chart.index,open=chart.open,high=chart.high,low=chart.low,close=chart.close)); fig.add_vrect(x0=r.start,x1=r.end,fillcolor='gray',opacity=.1,line_width=0)
    if st.checkbox('Reveal candidates',key=key+'reveal'):
        for p in candidates.itertuples():
            fig.add_vrect(x0=p.start,x1=p.end,fillcolor='blue',opacity=.08,line_width=1);fig.add_trace(go.Scatter(x=[p.detected_at],y=[b.loc[p.detected_at,'close']],mode='markers',showlegend=False))
        st.dataframe(candidates)
    fig.update_layout(height=550,xaxis_rangeslider_visible=False);st.plotly_chart(fig,use_container_width=True)
    st.caption('Review the entire shaded core blind, including zero-detection windows. Count events at first recognizable closed candle; match one-to-one. Duplicate detections are false positives. Left context is not scored.')
    tp=st.number_input('Matched genuine events',0,int(r.detected),int(old.get('tp',0)),key=key+'tp');fn=st.number_input('Missed genuine events',0,1000,int(old.get('fn',0)),key=key+'fn');note=st.text_area('Reference timestamps and reasons',old.get('note',''),key=key+'note');complete=st.checkbox('Entire core independently reviewed and matched',bool(old.get('complete',False)),key=key+'done')
    if st.button('Save review'):
        saved[key]=dict(pattern=pattern,model=model,window_id=r.window_id,tp=int(tp),fp=int(r.detected-tp),fn=int(fn),note=note,complete=complete);tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(saved,indent=2));tmp.replace(path);labels=pd.DataFrame(saved.values(),columns=cols)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as f:
        for name,frame in [('candidates',d),('pattern_summary',summary(d,labels)),('manual_labels',labels)]:f.writestr(name+'.csv',frame.to_csv(index=False))
        if combined:
            for name,frame in [('phase1_states',states),('context_summary',groups)]:
                with f.open(name+'.csv','w') as dest: frame.to_csv(dest,index=False,chunksize=10000)
            f.writestr('combined_metadata.json',json.dumps(meta))
            if tuned: f.writestr('independent_flags.csv',new.to_csv(index=False))
        f.writestr('metadata.json',json.dumps(dict(version='2.19' if tuned else '2.07' if combined else '2.06',digest=digest,prefix_check='detection fields passed',start=str(start),end=str(end),total_windows=len(w),accuracy_scope='completed review windows only')))
    st.download_button('Download all-pattern recognition report',out.getvalue(),'Phase1_Phase2_19_recognition.zip' if tuned else 'Phase1_Phase2_07_recognition.zip' if combined else 'Phase2_06_recognition.zip','application/zip')
