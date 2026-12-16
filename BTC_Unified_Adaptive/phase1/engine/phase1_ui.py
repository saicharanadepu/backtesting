"""Phase 1 only: closed candle structure audit, no strategy execution."""
import pandas as pd
import numpy as np
import io, zipfile, json, hashlib
from pathlib import Path
MAP={'15M':(5,15,60,240),'30M':(5,30,60,240),'1H':(15,60,240,1440),'4H':(60,240,1440,10080),'6H':(60,360,1440,10080),'1D':(240,1440,10080,40320),'1W':(1440,10080,40320,120960)}
ROLES=('entry','setup','direction','context')
def structure(b,n,progress=None):
    h=b.high.to_numpy(); l=b.low.to_numpy(); hs=[]; ls=[]; rows=[]
    for i in range(len(b)):
        if progress and (i%2000==0 or i==len(b)-1): progress(i+1,len(b))
        j=i-n; ev=[]
        if j>=n:
            a=h[j-n:i+1]; z=l[j-n:i+1]
            if h[j]==a.max() and (a==h[j]).sum()==1:
                ev.append('H' if not hs else 'HH' if h[j]>hs[-1] else 'LH' if h[j]<hs[-1] else 'EH'); hs.append(h[j])
            if l[j]==z.min() and (z==l[j]).sum()==1:
                ev.append('L' if not ls else 'HL' if l[j]>ls[-1] else 'LL' if l[j]<ls[-1] else 'EL'); ls.append(l[j])
        state='UNKNOWN'
        if len(hs)>=2 and len(ls)>=2:
            state='UP' if hs[-1]>hs[-2] and ls[-1]>ls[-2] else 'DOWN' if hs[-1]<hs[-2] and ls[-1]<ls[-2] else 'UNCERTAIN'
        rows.append((state,' '.join(ev),b.index[j] if ev else pd.NaT,hs[-1] if hs else np.nan,ls[-1] if ls else np.nan))
    return pd.DataFrame(rows,index=b.index,columns=['trend','event','pivot_close','last_high','last_low']).join(b)
def audit(data,start,end,roles,n,progress=lambda name: None):
    progress("Validate candle coverage and OHLC")
    if len(roles)!=4 or any(a>=b for a,b in zip(roles,roles[1:])) or min(roles)<1 or n<1: raise ValueError('Timeframes must increase from entry to context')
    b=data[['timestamp','open','high','low','close']].copy().sort_values('timestamp'); b=b[b.timestamp<end]; b=b[b.timestamp>=start-max(180*86400,roles[-1]*60*(2*n+10))]
    if b.empty or b.timestamp.iloc[-1]!=end-60 or b.timestamp.iloc[0]>start or not b.timestamp.diff().dropna().eq(60).all() or not b.timestamp.mod(60).eq(0).all(): raise ValueError('Missing or misaligned 1M candles in selected window/warmup')
    if not np.isfinite(b.to_numpy()).all() or not ((b.low>0)&(b.high>=b[['open','close','low']].max(axis=1))&(b.low<=b[['open','close','high']].min(axis=1))).all(): raise ValueError('Invalid OHLC')
    digest=hashlib.sha256(pd.util.hash_pandas_object(b,index=False).values.tobytes()).hexdigest(); b.index=pd.to_datetime(b.pop('timestamp'),unit='s',utc=True); results={}
    for role,m in zip(ROLES,roles):
        progress("Validate "+role+" structure and causal prefixes")
        g=b.resample(f'{m}min',origin=pd.Timestamp('1970-01-05',tz='UTC'),closed='left',label='right'); bars=g.agg({'open':'first','high':'max','low':'min','close':'last'}); bars=bars[g.size()==m]
        if len(bars)<2*n+3: raise ValueError('Insufficient complete candles for '+role)
        s=structure(bars,n,lambda i,t: progress(f"Audit {role} full {i}/{t}"))
        for k in (len(bars)//3,2*len(bars)//3): pd.testing.assert_frame_equal(s.iloc[:k],structure(bars.iloc[:k],n,lambda i,t: progress(f"Audit {role} prefix {k} {i}/{t}")),check_dtype=False)
        results[role]=s
    progress("Align closed higher-timeframe candles")
    aligned=results['entry'].add_prefix('entry_')
    for role,m in zip(ROLES[1:],roles[1:]):
        s=results[role].copy(); s['source_close']=s.index
        aligned=aligned.join(s.add_prefix(role+'_').reindex(aligned.index,method='ffill',tolerance=pd.Timedelta(minutes=m)-pd.Timedelta(seconds=1)))
        t=aligned[role+'_source_close'].dropna(); assert (t<=t.index).all()
    aligned=aligned[(aligned.index>pd.Timestamp(start,unit='s',tz='UTC'))&(aligned.index<=pd.Timestamp(end,unit='s',tz='UTC'))].copy()
    if aligned.empty: raise ValueError('No complete entry candles in test period')
    aligned['allowed_side']=aligned.direction_trend.map({'UP':'BUY','DOWN':'SELL'}).fillna('WAIT')
    report={'version':'Phase1.13','status':'AWAITING_MANUAL_VALIDATION','roles_minutes':dict(zip(ROLES,roles)),'pivot':n,'data_sha256':digest,'code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'start':start,'end_exclusive':end,'prefix_checks':'passed','permissions':aligned.allowed_side.value_counts().to_dict(),'direction_counts':aligned.direction_trend.fillna('UNKNOWN').value_counts().to_dict()}
    return results,aligned,report

def render(st,load,start_date,end_date):
    st.subheader('Phase 1 · Market direction validation'); st.info('No patterns or trades execute in this mode. Mixed structure is uncertain, not confirmed consolidation.')
    tf=st.selectbox('Setup timeframe',list(MAP)); cols=st.columns(4); roles=tuple(int(c.number_input(r+' minutes',min_value=1,value=v,key=f'p1_{tf}_{r}')) for c,r,v in zip(cols,ROLES,MAP[tf])); n=int(st.number_input('Pivot confirmation bars each side',1,10,2)); st.caption('Weekly and longer presets use fixed Monday-aligned durations, not calendar months.')
    st.caption('Phase 1.13 · unified swing accuracy export · UTC dates inclusive')
    st.write('Selected period: '+str(start_date)+' to '+str(end_date))
    valid=0 <= (end_date-start_date).days
    if not valid: st.warning('End date must not precede start date.')
    if st.button('Run Phase 1 only',type='primary',disabled=not valid):
        st.session_state.pop('phase1_result',None)
        import time
        names = ["Load historical candles", "Validate candle coverage and OHLC"] + ["Validate "+role+" structure and causal prefixes" for role in ROLES] + ["Align closed higher-timeframe candles"] + ['Baseline validation', 'Structure hierarchy', 'Structure refinement', 'Trend validation', 'Market state validation', 'Swing accuracy', 'Phase 1.12 final checks', 'Phase 1.13 active swing validation', 'Package reports', 'Save report']
        status = {name: "Pending" for name in names}; durations = {}; active = None; started = time.monotonic()
        bar = st.progress(0, text="Starting Phase 1.13")
        table = st.empty()
        def refresh():
            table.dataframe(pd.DataFrame([{"Stage": k, "Status": v, "Seconds": durations.get(k)} for k,v in status.items()]), hide_index=True, use_container_width=True)
            bar.progress(sum(v=="Completed" for v in status.values())/len(names), text=active or "Phase 1.13 complete")
        def progress(name):
            nonlocal active, started
            if active is not None:
                status[active] = "Completed"; durations[active] = round(time.monotonic()-started,2)
            active=name; started=time.monotonic()
            if name is not None: status[name]="Running"
            refresh()
        refresh()
        try:
            start=int(pd.Timestamp(start_date,tz='UTC').timestamp()); end=int((pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1)).timestamp()); progress("Load historical candles"); result=audit(load(),start,end,roles,n,progress)
            s,a,r=result; buf=io.BytesIO()
            progress('Baseline validation')
            from phase1_validation import build
            extra=build(s,a,r,structure)
            progress('Structure hierarchy')
            from phase1_hierarchy import build as hierarchy_build
            extra.update(hierarchy_build(s,r))
            progress('Structure refinement')
            from phase1_refinement import refine
            extra.update(refine(extra))
            progress('Trend validation')
            from phase1_trend import build as trend_build
            extra.update(trend_build(s,r))
            progress('Market state validation')
            from phase1_market import build as market_build
            extra.update(market_build(s,r))
            progress('Swing accuracy')
            from phase1_accuracy_v111 import build as accuracy_build
            extra.update(accuracy_build(s,r,extra))
            progress('Phase 1.12 final checks')
            from phase1_final import build as final_build
            extra.update(final_build(s,r,extra))
            progress('Phase 1.13 active swing validation')
            from phase1_v113 import build as v113_build
            extra.update(v113_build(s,r,extra))
            progress('Package reports')
            with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
                for role,frame in s.items(): z.writestr(role+'.csv',frame.to_csv())
                for name,content in extra.items(): z.writestr(name,content)
                z.writestr('alignment.csv',a.to_csv()); z.writestr('report.json',json.dumps(r,indent=2))
            progress('Save report')
            from datetime import datetime,timezone
            dest=Path.home()/'.btc_intelligence_v1'/'phase1_reports'; dest.mkdir(parents=True,exist_ok=True); path=dest/('phase1_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.zip'); path.write_bytes(buf.getvalue()); st.session_state.phase1_result=(s,a,r,buf.getvalue(),str(path))
            progress(None)
        except Exception as e:
            if active is not None: status[active]="Failed"; durations[active]=round(time.monotonic()-started,2)
            refresh(); st.error(f"Failed at {active}: {e}"); st.exception(e)
    if 'phase1_result' in st.session_state:
        s,a,r,blob,path=st.session_state.phase1_result; st.caption('Last completed audit (settings recorded below) · '+path); st.json(r); st.bar_chart(a.allowed_side.value_counts()); role=st.selectbox('Structure chart role',ROLES,index=2); q=s[role].loc[pd.Timestamp(r['start'],unit='s',tz='UTC'):pd.Timestamp(r['end_exclusive'],unit='s',tz='UTC')].tail(1000); st.line_chart(q[['close','last_high','last_low']]); st.dataframe(q[q.event.ne('')]); st.caption('Complete report is available below the independent review.')
        st.download_button("Download raw validation report ZIP",blob,"Phase1.13_Raw_Report.zip","application/zip")
        from swing_accuracy import render as render_review
        if (r['start'],r['end_exclusive'],tuple(r['roles_minutes'].values()),r['pivot']) != (int(pd.Timestamp(start_date,tz='UTC').timestamp()),int((pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1)).timestamp()),roles,n):
            st.warning('Settings changed. Run again before exporting.'); return
        try:
            unified=render_review(st,s,r,blob)
            target=Path(path).with_name(Path(path).stem+'_complete.zip'); target.write_bytes(unified)
            st.download_button('Download complete Phase 1 report ZIP',unified,'Phase1.13_Report.zip','application/zip')
        except Exception as exc: st.error('Unified export unavailable: '+str(exc))
