"""Integrated frozen-report baseline; no live orders."""
import io,json,zipfile
from pathlib import Path
import numpy as np
import pandas as pd
from phase2_recognition import bars15
from phase301 import run

def execute(data,report,start,end,fee,slip,progress=lambda n,t:None,textbook=False,momentum=False):
    with zipfile.ZipFile(report) as z:
        meta=json.loads(z.read('metadata.json')); f=pd.read_csv(z.open('independent_flags.csv'))
    if meta['version']!='2.19' or pd.Timestamp(meta['start'])!=start or pd.Timestamp(meta['end'])!=end:
        raise ValueError('Select the exact date range of the frozen V2.19 report.')
    f['detected_at']=pd.to_datetime(f.detected_at,utc=True)
    b=bars15(data,int(start.timestamp()),int(end.timestamp()))
    b.index-=pd.Timedelta(minutes=15)
    tr=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1)
    b['atr']=tr.rolling(14).mean()
    summary=[]; trades=[]; skips=[]
    if textbook:
        from phase302 import RULES, make_rule
        v=data[['timestamp','volume']].copy()
        v.index=pd.to_datetime(v.timestamp,unit='s',utc=True)
        b['volume']=v.volume.resample('15min').sum().reindex(b.index)
        if b.volume.isna().any() or not np.isfinite(b.volume).all() or (b.volume<0).any():
            raise ValueError('Missing or invalid candle volume')
    else:
        RULES=()
    if momentum:
        from phase303 import RULES as RSI_RULES, features, make_rule as rsi_rule
        x=features(b)
        RULES=tuple(RULES)+tuple('R:'+r+suffix for r in RSI_RULES for suffix in ('',':regime'))
    total=198 if momentum else 78 if textbook else 18
    for side in (1,-1):
        for mode in ('early','breakout','retest'):
            for buffer in (.1,.25,.5):
                for rule in (None,*RULES) if mode=='breakout' else (None,):
                    key=f'{side}_{mode}_{buffer}'+(':'+rule if rule else '')
                    t,s=run(b,f,side,mode,2,buffer,fee/10000,slip/10000,.01,10000,(rsi_rule(x,rule.split(":")[1],rule.endswith(":regime")) if rule.startswith("R:") else make_rule(b,rule)) if rule else None)
                    if momentum and not t.empty:
                        for label,stamp in [('signal',pd.to_datetime(t.entry_time)-pd.Timedelta(minutes=15)),('exit_close',pd.to_datetime(t.exit_bar))]:
                            for col in ('rsi','slope','momentum','htf_rsi'):
                                t[label+'_'+col]=x[col].reindex(stamp).to_numpy()
                        for idx,row in t.iterrows():
                            path=b.loc[row.entry_time:row.exit_bar]; side0=row.side
                            favorable=path.high.max()-row.entry if side0==1 else row.entry-path.low.min()
                            adverse=row.entry-path.low.min() if side0==1 else path.high.max()-row.entry
                            dist=abs(row.entry-row.stop)
                            t.loc[idx,'mfe_bar_bound_r']=max(0,favorable)/dist
                            t.loc[idx,'mae_bar_bound_r']=max(0,adverse)/dist
                    t['config']=key;s['config']=key;trades.append(t);skips.append(s)
                    eq=np.r_[10000,t.equity.to_numpy(dtype=float)]; loss=-t.loc[t.pnl<0,'pnl'].sum(); gain=t.loc[t.pnl>0,'pnl'].sum(); resolved=t.reason.isin(['target','stop']).sum()
                    summary.append(dict(config=key,rule=rule or 'baseline',side='BUY' if side==1 else 'SELL',entry=mode,atr_buffer=buffer,trades=len(t),resolved=resolved,win_rate_pct=100*(t.pnl>0).mean() if len(t) else np.nan,target_rate_pct=100*t.reason.eq('target').sum()/resolved if resolved else np.nan,net_pnl=t.pnl.sum(),expectancy=t.pnl.mean(),profit_factor=gain/loss if loss else np.nan,drawdown_pct=100*max(1-eq/np.maximum.accumulate(eq)),skipped=len(s),screen='INSUFFICIENT' if resolved<500 else 'REJECT' if t.reason.eq('target').sum()/resolved<.2 else 'PASS_SCREEN_ONLY'))
                    progress(len(summary),total)
    return pd.DataFrame(summary),pd.concat(trades,ignore_index=True),pd.concat(skips,ignore_index=True)

def render(st,load,start_date,end_date,textbook=False,momentum=False):
    phase="3.03" if momentum else "3.02" if textbook else "3.01"
    state="phase303_result" if momentum else "phase302_result" if textbook else "phase301_result"
    st.subheader('Phase '+phase+' · '+('RSI and momentum intelligence' if momentum else 'Textbook rules validation' if textbook else 'Frozen flag baseline'))
    st.info('198 configurations: 78 historical controls plus 120 new tests; no live orders.' if momentum else 'Experimental textbook thresholds; 18 original controls plus 60 breakout tests. No live orders.' if textbook else 'Experimental baseline only. No indicator filters or live orders. Independent recognition accuracy remains unverified.')
    start=pd.Timestamp(start_date,tz='UTC');end=pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1)
    upload=st.file_uploader('V2.19 recognition report (optional; bundled report used by default)',type=['zip'])
    report=io.BytesIO(upload.getvalue()) if upload else Path(__file__).with_name('Phase1_Phase2_19_recognition.zip')
    fee=st.number_input('Fee per side (basis points)',min_value=0.,value=5.);slip=st.number_input('Slippage per side (basis points)',min_value=0.,value=2.)
    if st.button('Run all 198 configurations' if momentum else 'Run all 78 configurations' if textbook else 'Run all 18 baseline configurations',type='primary'):
        st.session_state.pop(state,None)
        try:
            bar=st.progress(0); result=execute(load(),report,start,end,fee,slip,lambda n,t:bar.progress(n/t,text=f'{n}/{t} configurations complete'),textbook=textbook,momentum=momentum)
            st.session_state[state]=(result,str(start),str(end),fee,slip)
        except Exception as e:st.exception(e)
    if state not in st.session_state:return
    (summary,trades,skips),a,z,f,s=st.session_state[state]
    if (a,z,f,s)!=(str(start),str(end),fee,slip):st.warning('Settings changed; rerun to update results.');return
    t1,t2,t3=st.tabs(['Configuration results','Trade evidence','Skipped signals'])
    with t1:
        st.dataframe(summary);st.bar_chart(summary.set_index('config').net_pnl)
    with t2:
        key=st.selectbox('Configuration',summary.config.tolist());q=trades[trades.config.eq(key)];st.dataframe(q)
        if not q.empty:st.line_chart(q.set_index('entry_time').equity)
    with t3:st.dataframe(skips)
    if momentum:
        from phase303 import decisions
        screening=decisions(summary)
        st.subheader('Research screening (not unseen validation)');st.dataframe(screening)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as zf:
        for name,frame in [('summary',summary),('trades',trades),('skips',skips)]:zf.writestr(name+'.csv',frame.to_csv(index=False))
        if momentum: zf.writestr('research_decisions.csv',screening.to_csv(index=False))
        zf.writestr('metadata.json',json.dumps(dict(phase=phase,start=a,end=z,fee_bps=f,slippage_bps=s,rr=2,risk=.01,capital=10000,boundaries='fixed at recognition',funding=False,independent_accuracy=None)))
    st.download_button('Download Phase '+phase+' results',out.getvalue(),'Phase'+phase.replace('.','_')+'_results.zip','application/zip')
