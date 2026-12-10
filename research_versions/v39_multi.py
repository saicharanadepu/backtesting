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
    import hashlib
    check_cancel()
    frame=frame[frame.timestamp+step<=end].reset_index(drop=True)
    indexed=found.reset_index(drop=True).copy()
    names=indexed.pattern.to_dict()
    indexed['pattern']=indexed.index.astype(str)
    path=Path(report_dir); path.mkdir(parents=True,exist_ok=True)
    summaries=[]; details=[]; audits=[]; rejected=[]
    progress=st.progress(0.)
    baseline_keys=None
    o,h,l,c=[frame[k].astype(float) for k in ('open','high','low','close')]
    prev=c.shift(); atr=pd.concat([h-l,(h-prev).abs(),(l-prev).abs()],axis=1).max(axis=1).rolling(14).mean()
    prior_low=l.shift().rolling(10).min(); prior_high=h.shift().rolling(10).max()
    features=pd.DataFrame({'signal_at':frame.timestamp})
    for side in (1,-1):
        features['momentum_'+str(side)]=side*(c-c.shift(3))>=.5*atr
        features['displacement_'+str(side)]=(side*(c-o)>=.7*atr)&(side*(c-c.shift())>0)
        sweep=(l<prior_low)&(c>prior_low) if side==1 else (h>prior_high)&(c<prior_high)
        features['sweep_'+str(side)]=sweep.rolling(3,min_periods=1).max().fillna(0).astype(bool)
    originals={}
    for b in (.25,.1):
        check_cancel()
        originals[b]=simulate_entries(frame,indexed,buffer=b).merge(features,on='signal_at',how='left',validate='many_to_one')
    if step<=14400 and 14400%step==0:
        ctx=context(frame,step,14400)
        ctx['mixed']=ctx.swing_structure.eq('MIXED') & ~ctx.recent_event.astype(str).str.contains('CHOCH',case=False,na=False)
        for b in originals:
            q=originals[b].assign(known_at=lambda x:x.signal_at+step).sort_values('known_at')
            originals[b]=pd.merge_asof(q,ctx[['available','mixed']].sort_values('available'),left_on='known_at',right_on='available',direction='backward',tolerance=14399)
    rules=[('V3.0 Baseline','none',.25),('V3.9 Displacement + momentum','both',.25),('V3.9 Displacement + 0.1 ATR','displacement',.1),('V3.9 Momentum + 0.1 ATR','momentum',.1)]
    if step<=14400 and 14400%step==0: rules.append(('V3.9 Displacement + 4H mixed','mixed',.25))
    for n,(version,rule,buffer) in enumerate(rules):
        check_cancel()
        base=originals[buffer].copy()
        def match(name):
            return ((base.side==1)&base[name+'_1'].fillna(False))|((base.side==-1)&base[name+'_-1'].fillna(False))
        if rule=='both': base=base[match('momentum')&match('displacement')].copy()
        elif rule=='mixed': base=base[match('displacement')&base.mixed.fillna(False)].copy()
        elif rule!='none': base=base[match(rule)].copy()
        base['formation_id']=base.pattern.astype(int)
        base['pattern']=base.formation_id.map(names)
        base=base[(base.signal_at>=start)&(base.entry_at<end)].copy()
        base.loc[base.exit_at>=end,'status']='CENSORED'
        base.loc[base.status.eq('CENSORED'),'net_r']=np.nan
        keys=['formation_id','method','side','signal_at']
        if baseline_keys is None: baseline_keys=base[keys].drop_duplicates()
        missing=baseline_keys.merge(base[keys].drop_duplicates(),on=keys,how='left',indicator=True)
        rejected.append(missing[missing._merge.eq('left_only')].drop(columns='_merge').assign(version=version,reason='entry_confirmation_not_met'))
        ordered=base.sort_values(['entry_at','signal_at','formation_id','method'],kind='stable')
        dup=ordered.duplicated(['entry_at','side'])
        executed,audit=enforce(ordered.loc[~dup])
        executed['version']=version; executed['buffer_atr']=buffer; audit['version']=version
        details.append(executed); audits.append(audit)
        for side in ('ALL',1,-1):
            g=executed if side=='ALL' else executed[executed.side==side]
            raw=ordered if side=='ALL' else ordered[ordered.side==side]
            dups=ordered.loc[dup] if side=='ALL' else ordered.loc[dup&ordered.side.eq(side)]
            summaries.append(dict(version=version,scope='portfolio',side=side,buffer_atr=buffer,raw_signals=len(raw),duplicate_signals=len(dups),execution_rejections=len(raw)-len(dups)-len(g),**stats(g)))
        for key,g in executed.groupby(['pattern','method','side']):
            summaries.append(dict(version=version,scope='executed_pattern',pattern=key[0],method=key[1],side=key[2],buffer_atr=buffer,**stats(g)))
        progress.progress((n+1)/len(rules))
    report=pd.DataFrame(summaries); evidence=pd.concat(details,ignore_index=True)
    t=frame.timestamp.to_numpy(); h=frame.high.to_numpy(); l=frame.low.to_numpy()
    mfe=[]; mae=[]; post=[]
    for n,row in enumerate(evidence.itertuples()):
        if n%500==0: check_cancel()
        i=np.searchsorted(t,row.entry_at); k=np.searchsorted(t,row.exit_at); risk=abs(row.entry-row.sl)
        mfe.append(max(0,max(h[i:k])-row.entry if row.side==1 else row.entry-min(l[i:k]))/risk if k>i and risk>0 else np.nan)
        mae.append(max(0,row.entry-min(l[i:k]) if row.side==1 else max(h[i:k])-row.entry)/risk if k>i and risk>0 else np.nan)
        z=min(len(t),k+51)
        post.append(bool((h[k+1:z]>=row.tp).any() if row.side==1 else (l[k+1:z]<=row.tp).any()) if row.status=='SL' and z>k+1 else None)
    evidence['mfe_r_before_exit_bar']=mfe; evidence['mae_r_before_exit_bar']=mae; evidence['target_hit_within_50_bars_after_sl']=post
    report.to_csv(path/f'v39_comparison_{tf}.csv',index=False)
    evidence.to_csv(path/f'v39_trade_evidence_{tf}.csv',index=False)
    pd.concat(audits,ignore_index=True).to_csv(path/f'v39_execution_audit_{tf}.csv',index=False)
    pd.concat(rejected,ignore_index=True).to_csv(path/f'v39_rejections_{tf}.csv',index=False)
    st.dataframe(report[report.scope.eq('portfolio')],hide_index=True)
    st.download_button('Download comparison',report.to_csv(index=False),f'v39_comparison_{tf}.csv',key='v39_multi_'+tf)
