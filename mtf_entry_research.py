import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries,swing_structure_context

def context(frame,step,seconds):
    d=frame.assign(bucket=frame.timestamp//seconds*seconds)
    g=d.groupby('bucket').agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),count=('timestamp','size')).reset_index().rename(columns={'bucket':'timestamp'})
    g=g[g['count']==seconds//step].reset_index(drop=True)
    s=swing_structure_context(g).reset_index(drop=True)
    s['available']=g.timestamp+seconds
    for side in (1,-1):
        level=g.low.shift().rolling(10).min() if side==1 else g.high.shift().rolling(10).max()
        extreme=g.low if side==1 else g.high
        s['sweep_'+str(side)]=((side*(extreme-level)<0)&(side*(g.close-level)>0)).rolling(3,min_periods=1).max().astype(bool)
    s['recent_event']=s.structure_event.replace('NONE',np.nan).ffill(limit=3).fillna('NONE')
    return s

def candles(frame):
    o,h,l,c=[frame[k] for k in ('open','high','low','close')]
    span=(h-l).replace(0,np.nan); body=(c-o).abs()
    out=pd.DataFrame({'signal_at':frame.timestamp})
    for side in (1,-1):
        direction=side*(c-o)>0
        engulf=direction&(side*(c.shift()-o.shift())<0)&(np.minimum(o,c)<=np.minimum(o.shift(),c.shift()))&(np.maximum(o,c)>=np.maximum(o.shift(),c.shift()))
        wick=np.minimum(o,c)-l if side==1 else h-np.maximum(o,c)
        opposite=h-np.maximum(o,c) if side==1 else np.minimum(o,c)-l
        pin=direction&(wick>=2*body)&(wick>=.5*span)&(opposite<=.25*span)
        star=direction&(side*(c.shift(2)-o.shift(2))<0)&(body.shift()<.35*span.shift())&(side*(c-(o.shift(2)+c.shift(2))/2)>0)
        impulse=direction&(body>=.7*span)&(side*(c-c.shift())>0)
        out['candle_'+str(side)]=np.select([engulf,pin,star,impulse],['Engulfing','Rejection wick','Star','Displacement body'],default='NONE')
    return out

def stats(g):
    closed=g[g.status.ne('CENSORED')&g.net_r.notna()]
    x=closed.net_r; n=len(x); w=int((x>0).sum()); l=int((x<0).sum())
    gain=x.clip(lower=0).sum(); loss=-x.clip(upper=0).sum()
    eq=closed.groupby('exit_at').net_r.sum().sort_index().cumsum()
    return dict(trades=len(g),closed=n,wins=w,losses=l,flat=n-w-l,win_pct=100*w/n if n else np.nan,loss_pct=100*l/n if n else np.nan,net_r=x.sum(),profit_factor=gain/loss if loss else (np.inf if gain else np.nan),drawdown_r=(eq.cummax().clip(lower=0)-eq).max() if len(eq) else 0)

def run(frame,found,step,start,end,tf,report_dir,check_cancel):
    import streamlit as st
    from pathlib import Path
    from trade_execution_policy import enforce
    if step!=900: return
    check_cancel()
    indexed=found.reset_index(drop=True).copy()
    names=indexed.pattern.to_dict()
    indexed['pattern']=indexed.index.astype(str)
    base=simulate_entries(frame[frame.timestamp+step<=end].reset_index(drop=True),indexed)
    if base.empty: return
    base['formation_id']=base.pattern.astype(int)
    base['pattern']=base.formation_id.map(names)
    base=base[(base.signal_at>=start)&(base.entry_at<end)].copy()
    base.loc[base.exit_at>=end,'status']='CENSORED'
    base.loc[base.status.eq('CENSORED'),'net_r']=np.nan
    base=base.merge(candles(frame),on='signal_at',how='left',validate='many_to_one')
    base['candle']=np.where(base.side.eq(1),base['candle_1'],base['candle_-1'])
    confirmed=base.candle.notna()&base.candle.ne('NONE')
    path=Path(report_dir); path.mkdir(parents=True,exist_ok=True)
    summaries=[]; details=[]; audits=[]
    for version,ledger in [('V3.0 Baseline',base),('V3.1 Candle only',base.loc[confirmed])]:
        check_cancel()
        ordered=ledger.sort_values(['entry_at','signal_at','formation_id','method'],kind='stable')
        dup=ordered.duplicated(['entry_at','side'])
        executed,audit=enforce(ordered.loc[~dup])
        executed['version']=version
        details.append(executed)
        audit['version']=version
        audits.append(audit)
        ordered.loc[dup].to_csv(path/f'v31_duplicates_{version.split()[0]}_{tf}.csv',index=False)
        for side in ('ALL',1,-1):
            g=executed if side=='ALL' else executed[executed.side==side]
            raw=ordered if side=='ALL' else ordered[ordered.side==side]
            original=base if side=='ALL' else base[base.side==side]
            dups=ordered.loc[dup] if side=='ALL' else ordered.loc[dup&ordered.side.eq(side)]
            summaries.append(dict(version=version,scope='portfolio',side=side,raw_signals=len(original),confirmation_rejections=len(original)-len(raw),duplicate_signals=len(dups),execution_rejections=len(raw)-len(dups)-len(g),**stats(g)))
        for key,g in executed.groupby(['pattern','method','side']):
            summaries.append(dict(version=version,scope='executed_pattern',pattern=key[0],method=key[1],side=key[2],**stats(g)))
    report=pd.DataFrame(summaries)
    evidence=pd.concat(details,ignore_index=True)
    # Excursions exclude the exit candle because intrabar ordering is unknown.
    t=frame.timestamp.to_numpy(); h=frame.high.to_numpy(); l=frame.low.to_numpy()
    mfe=[]; mae=[]; post=[]
    for n,row in enumerate(evidence.itertuples()):
        if n%500==0: check_cancel()
        i=np.searchsorted(t,row.entry_at); k=np.searchsorted(t,row.exit_at)
        risk=abs(row.entry-row.sl)
        if k>i and risk>0:
            mfe.append(max(0,(max(h[i:k])-row.entry) if row.side==1 else (row.entry-min(l[i:k])))/risk)
            mae.append(max(0,(row.entry-min(l[i:k])) if row.side==1 else (max(h[i:k])-row.entry))/risk)
        else: mfe.append(np.nan); mae.append(np.nan)
        z=min(len(t),k+51,np.searchsorted(t,end))
        post.append(bool((h[k+1:z]>=row.tp).any() if row.side==1 else (l[k+1:z]<=row.tp).any()) if row.status=='SL' and z>k+1 else None)
    evidence['mfe_r_before_exit_bar']=mfe; evidence['mae_r_before_exit_bar']=mae; evidence['target_hit_within_50_bars_after_sl']=post
    report.to_csv(path/f'v31_comparison_{tf}.csv',index=False)
    evidence.to_csv(path/f'v31_trade_evidence_{tf}.csv',index=False)
    pd.concat(audits,ignore_index=True).to_csv(path/f'v31_execution_audit_{tf}.csv',index=False)
    base.loc[~confirmed].assign(reason='no_directional_candle').to_csv(path/f'v31_confirmation_rejections_{tf}.csv',index=False)
    st.subheader('V3.1 · isolated candlestick confirmation')
    st.caption('Same original entry, SL, TP and costs; one active position per version. No delayed entry or HTF filter.')
    st.dataframe(report[report.scope.eq('portfolio')],hide_index=True)
    st.dataframe(report[report.scope.eq('executed_pattern')],hide_index=True)
    st.download_button('Download V3.1 comparison',report.to_csv(index=False),'v31_comparison_15M.csv',key='v31_comparison_'+tf)
    st.download_button('Download V3.1 trades',evidence.to_csv(index=False),'v31_trade_evidence_15M.csv',key='v31_evidence_'+tf)
