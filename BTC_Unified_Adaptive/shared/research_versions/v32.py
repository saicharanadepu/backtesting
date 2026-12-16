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
    frame=frame[frame.timestamp+step<=end].reset_index(drop=True)
    indexed=found.reset_index(drop=True).copy()
    names=indexed.pattern.to_dict()
    indexed['pattern']=indexed.index.astype(str)
    base=simulate_entries(frame,indexed)
    if base.empty: return
    base['formation_id']=base.pattern.astype(int)
    base['pattern']=base.formation_id.map(names)
    base=base[(base.signal_at>=start)&(base.entry_at<end)].copy()
    base.loc[base.exit_at>=end,'status']='CENSORED'
    base.loc[base.status.eq('CENSORED'),'net_r']=np.nan
    t=frame.timestamp.to_numpy()
    o,h,l,c=[frame[k].to_numpy(float) for k in ('open','high','low','close')]
    path=Path(report_dir); path.mkdir(parents=True,exist_ok=True)
    summaries=[]; details=[]; audits=[]; rejected=[]
    progress=st.progress(0.)
    for delay in range(5):
        check_cancel()
        version='V3.0 Baseline' if delay==0 else f'V3.2 Delay {delay}'
        if delay==0:
            ledger=base.copy()
            ledger['original_signal_at']=ledger.signal_at
            ledger['delay_bars']=0
        else:
            rows=[]
            for n,row in enumerate(base.to_dict('records')):
                if n%500==0:
                    check_cancel()
                    progress.progress((delay-1+n/max(1,len(base)))/4)
                i=int(np.searchsorted(t,row['signal_at']))
                j=i+delay; e=j+1; side=int(row['side']); stop=float(row['sl'])
                reason=None
                if e>=len(t): reason='outside_test_window'
                elif (l[i+1:e]<=stop).any() if side==1 else (h[i+1:e]>=stop).any(): reason='structure_invalidated'
                if reason is None:
                    entry=o[e]*(1+side*.0005)
                    risk=side*(entry-stop)
                    if not np.isfinite(risk) or risk<=0: reason='invalid_entry_risk'
                if reason:
                    rejected.append(dict(version=version,formation_id=row['formation_id'],pattern=row['pattern'],method=row['method'],side=side,signal_at=row['signal_at'],reason=reason))
                    continue
                target=entry+side*2*risk
                limit=min(len(t),e+80); k=limit-1; raw=c[k]
                status='TIMEOUT' if limit-e==80 else 'CENSORED'
                for z in range(e,limit):
                    if (l[z]<=stop if side==1 else h[z]>=stop):
                        k=z; raw=min(o[z],stop) if side==1 else max(o[z],stop); status='SL'; break
                    if (h[z]>=target if side==1 else l[z]<=target):
                        k=z; raw=target; status='TP'; break
                exit_price=raw*(1-side*.0005)
                net=(side*(exit_price-entry)-.001*(entry+exit_price))/risk
                oldrisk=abs(row['entry']-stop)
                rows.append(dict(row,original_signal_at=row['signal_at'],signal_at=int(t[j]),entry_at=int(t[e]),entry=entry,tp=target,exit_at=int(t[k]),exit_price=exit_price,status=status,net_r=net if status!='CENSORED' else np.nan,delay_bars=delay,risk_atr=row['risk_atr']*risk/oldrisk if oldrisk else np.nan))
            ledger=pd.DataFrame(rows) if rows else base.iloc[:0].copy()
        ordered=ledger.sort_values(['entry_at','signal_at','formation_id','method'],kind='stable')
        dup=ordered.duplicated(['entry_at','side'])
        executed,audit=enforce(ordered.loc[~dup])
        executed['version']=version; audit['version']=version
        details.append(executed); audits.append(audit)
        for side in ('ALL',1,-1):
            g=executed if side=='ALL' else executed[executed.side==side]
            raw=ordered if side=='ALL' else ordered[ordered.side==side]
            original=base if side=='ALL' else base[base.side==side]
            dups=ordered.loc[dup] if side=='ALL' else ordered.loc[dup&ordered.side.eq(side)]
            summaries.append(dict(version=version,scope='portfolio',side=side,delay_bars=delay,raw_signals=len(original),invalidated_or_unavailable=len(original)-len(raw),duplicate_signals=len(dups),execution_rejections=len(raw)-len(dups)-len(g),**stats(g)))
        for key,g in executed.groupby(['pattern','method','side']):
            summaries.append(dict(version=version,scope='executed_pattern',pattern=key[0],method=key[1],side=key[2],delay_bars=delay,**stats(g)))
    progress.progress(1.)
    report=pd.DataFrame(summaries); evidence=pd.concat(details,ignore_index=True)
    mfe=[]; mae=[]; post=[]
    for n,row in enumerate(evidence.itertuples()):
        if n%500==0: check_cancel()
        i=np.searchsorted(t,row.entry_at); k=np.searchsorted(t,row.exit_at); risk=abs(row.entry-row.sl)
        mfe.append(max(0,max(h[i:k])-row.entry if row.side==1 else row.entry-min(l[i:k]))/risk if k>i and risk>0 else np.nan)
        mae.append(max(0,row.entry-min(l[i:k]) if row.side==1 else max(h[i:k])-row.entry)/risk if k>i and risk>0 else np.nan)
        z=min(len(t),k+51)
        post.append(bool((h[k+1:z]>=row.tp).any() if row.side==1 else (l[k+1:z]<=row.tp).any()) if row.status=='SL' and z>k+1 else None)
    evidence['mfe_r_before_exit_bar']=mfe; evidence['mae_r_before_exit_bar']=mae; evidence['target_hit_within_50_bars_after_sl']=post
    report.to_csv(path/f'v32_comparison_{tf}.csv',index=False)
    evidence.to_csv(path/f'v32_trade_evidence_{tf}.csv',index=False)
    pd.concat(audits,ignore_index=True).to_csv(path/f'v32_execution_audit_{tf}.csv',index=False)
    pd.DataFrame(rejected,columns=['version','formation_id','pattern','method','side','signal_at','reason']).to_csv(path/f'v32_rejections_{tf}.csv',index=False)
    st.subheader('V3.2 · isolated entry timing')
    st.caption('Fixed delays 0–4 candles; original stop price, recalculated 2R target, no candle or HTF filters. Risk ATR uses original signal ATR.')
    st.dataframe(report[report.scope.eq('portfolio')],hide_index=True)
    st.dataframe(report[report.scope.eq('executed_pattern')],hide_index=True)
    st.download_button('Download V3.2 comparison',report.to_csv(index=False),'v32_comparison_15M.csv',key='v32_comparison_'+tf)
    st.download_button('Download V3.2 trades',evidence.to_csv(index=False),'v32_trade_evidence_15M.csv',key='v32_evidence_'+tf)
