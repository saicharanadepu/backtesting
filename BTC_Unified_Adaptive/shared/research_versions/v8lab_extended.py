"""V7 extension: bounded training-ledger research; no live approval."""
from pathlib import Path
import numpy as np
import pandas as pd
from research_versions.v39_multi import stats
from local_geometry_entries import simulate_entries,swing_structure_context
from trade_execution_policy import enforce

LABELS={7:'Trade failure analysis',8:'Missed opportunities',9:'Geometry sensitivity',10:'RSI divergence',11:'Higher timeframe',12:'Lower timeframe',13:'Learned weights',14:'Trailing stop',15:'Rolling evaluation',16:'Portfolio prioritization'}

def write(df,path):
    tmp=path.with_suffix('.tmp'); df.to_csv(tmp,index=False); tmp.replace(path)

def run(stage,frame,found,step,start,end,tf,path,check_cancel):
    import streamlit as st
    path=Path(path)
    base=pd.read_csv(path/'v8lab_stage_6_comparison.csv')
    train=base[(base.stage=='training')&(base.closed>0)].copy()
    train=train.sort_values(['net_r','closed'],ascending=False).drop_duplicates(['pattern','side'])
    cutoff=int(start+.6*(end-start))
    t=frame.timestamp.to_numpy(); h=frame.high.to_numpy(); l=frame.low.to_numpy()
    c=frame.close.to_numpy(); o=frame.open.to_numpy()
    rows=[]; portfolio=[]
    progress=st.progress(0.)
    if stage==10:
        close=pd.Series(c); delta=close.diff()
        gain=delta.clip(lower=0).rolling(14).mean(); loss=-delta.clip(upper=0).rolling(14).mean()
        rsi=(100-100/(1+gain/loss.replace(0,np.nan))).mask(loss.eq(0),100).mask(gain.eq(0)&loss.eq(0),50).to_numpy()
        div=np.zeros(len(t),dtype=np.int8); last={}
        for i in range(6,len(t)):
            j=i-3
            for side,arr in ((1,l),(-1,-h)):
                if arr[j]<min(arr[j-3:j]) and arr[j]<min(arr[j+1:i+1]):
                    if side in last:
                        k=last[side]
                        if arr[j]<arr[k] and side*(rsi[j]-rsi[k])>0: div[i]=side
                        elif arr[j]>arr[k] and side*(rsi[j]-rsi[k])<0: div[i]=side
                    last[side]=j
        bull=pd.Series(div==1).rolling(5,min_periods=1).max().to_numpy().astype(bool)
        bear=pd.Series(div==-1).rolling(5,min_periods=1).max().to_numpy().astype(bool)
    if stage==11:
        from research_versions.v39_multi import context
        seconds=next((x for x in (300,900,3600,14400,86400,604800) if x>step and x%step==0),None)
        ctx=context(frame,step,seconds) if seconds else None
    for n,r in enumerate(train.itertuples()):
        check_cancel()
        d=pd.read_csv(path/'checkpoints'/r.configuration_id/'trades.csv')
        d=d[d.net_r.notna() & (d.exit_at+step<=cutoff)].copy()
        if d.empty: continue
        side=1 if r.side=='BUY' else -1
        prefix=dict(pattern=r.pattern,side=r.side,timeframe=tf,baseline_id=r.configuration_id)
        def record(label,q,**extra):
            rows.append(dict(prefix,experiment=label,**stats(q),**extra))
        record('baseline',d)
        if stage==7:
            mfe=[]; mae=[]; post=[]
            for x in d.itertuples():
                i=np.searchsorted(t,x.entry_at); j=np.searchsorted(t,x.exit_at); risk=abs(x.entry-x.sl)
                mfe.append(max(0,(max(h[i:j])-x.entry) if side==1 else (x.entry-min(l[i:j])))/risk if j>i and risk else np.nan)
                mae.append(max(0,(x.entry-min(l[i:j])) if side==1 else (max(h[i:j])-x.entry))/risk if j>i and risk else np.nan)
                k=min(np.searchsorted(t,cutoff),j+51)
                post.append(bool((h[j+1:k]>=x.tp).any() if side==1 else (l[j+1:k]<=x.tp).any()) if x.status=='SL' and k>j+1 else None)
            d['mfe_before_exit_r']=mfe; d['mae_before_exit_r']=mae; d['post_sl_target_50_bars']=post
            write(d,path/f'v8lab_stage_7_trade_audit_{r.configuration_id}.csv')
            for label,q in d.groupby('status'): record(str(label),q)
        elif stage==8:
            f=found[found.pattern.eq(r.pattern)]
            q=simulate_entries(frame,f,buffer=float(r.buffer_atr),rr=float(r.rr),horizon=int(r.horizon),nearest=True)
            q=q[(q.side==side)&q.method.eq(r.method)&(q.signal_at>=start)&(q.exit_at+step<=cutoff)&q.net_r.notna()]
            keys=['signal_at','entry_at','side']
            missing=q.merge(d[keys].drop_duplicates(),on=keys,how='left',indicator=True)
            missing=missing[missing._merge.eq('left_only')].drop(columns='_merge').drop_duplicates(keys)
            record('unexecuted raw events; hypothetical, overlapping',missing)
            write(missing,path/f'v8lab_stage_8_missed_{r.configuration_id}.csv')
        elif stage==9:
            for threshold in (50,65,75,85,90):
                record('geometry score >= '+str(threshold),d[d.geometry_score>=threshold])
        elif stage==10:
            idx=np.searchsorted(t,d.signal_at.to_numpy()).clip(0,len(t)-1)
            record('confirmed pivot RSI divergence',d[(bull if side==1 else bear)[idx]])
        elif stage==11:
            if ctx is not None and len(ctx):
                q=pd.merge_asof(d.assign(known_at=d.signal_at+step).sort_values('known_at'),ctx[['available','swing_structure']].sort_values('available'),left_on='known_at',right_on='available',direction='backward')
                record('closed higher timeframe aligned',q[q.swing_structure.eq('BULL' if side==1 else 'BEAR')],higher_seconds=seconds)
            else: rows.append(dict(prefix,experiment='higher timeframe unavailable'))
        elif stage==12:
            rows.append(dict(prefix,experiment='See stage 12 candidate replay report for lower timeframe experiments'))
        elif stage==13:
            cols=[x for x in d if x.startswith('confirm_')]
            mid=int(start+.3*(end-start))
            a=d[d.exit_at+step<=mid]; b=d[d.entry_at>=mid]
            if len(a)>=10 and len(b) and cols:
                weights=np.array([(a.loc[a[x].eq(True),'net_r'].sum()+1)/(a[x].eq(True).sum()+5) for x in cols]).clip(0)
                if weights.sum()>0:
                    scores=b[cols].eq(True).to_numpy()@weights/weights.sum()
                    for threshold in (.4,.6,.8): record('learned score >= '+str(threshold),b[scores>=threshold],weights=str(dict(zip(cols,weights.tolist()))))
        elif stage==14:
            for trigger in (1.,1.5):
                q=d.copy()
                for ix,x in q.iterrows():
                    i=np.searchsorted(t,x.entry_at); j=np.searchsorted(t,x.exit_at); risk=abs(x.entry-x.sl); stop=x.sl
                    for k in range(i,j+1):
                        if (l[k]<=stop if side==1 else h[k]>=stop):
                            raw=min(o[k],stop) if side==1 else max(o[k],stop)
                            price=raw*(1-side*.0005)
                            q.loc[ix,['exit_at','exit_price','net_r','status']]=[t[k],price,(side*(price-x.entry)-.001*(price+x.entry))/risk,'SL']; break
                        if (h[k]>=x.tp if side==1 else l[k]<=x.tp): break
                        favorable=(h[k]-x.entry if side==1 else x.entry-l[k])/risk
                        if favorable>=trigger: stop=max(stop,c[k]-risk) if side==1 else min(stop,c[k]+risk)
                record('next-bar trailing '+str(trigger)+'R',q)
        elif stage==15:
            # Fixed historical candidate ledger evaluation, not a fresh rolling refit.
            for year,g in d.groupby(pd.to_datetime(d.entry_at,unit='s',utc=True).dt.year): record('historical year '+str(year),g)
        elif stage==16:
            d['priority']=float(r.net_r)/max(1,int(r.closed))
            d['pattern']=r.pattern
            portfolio.append(d[['pattern','side','signal_at','entry_at','exit_at','entry','sl','tp','exit_price','status','net_r','formation_id','priority']])
        progress.progress((n+1)/max(1,len(train)))
    if stage==16 and portfolio:
        q=pd.concat(portfolio,ignore_index=True).sort_values(['entry_at','priority'],ascending=[True,False])
        q=q.drop_duplicates('entry_at')
        e,_=enforce(q)
        rows.append(dict(pattern='PORTFOLIO',side='BOTH',timeframe=tf,experiment='training-only priority replay',**stats(e)))
        write(e,path/'v8lab_stage_16_portfolio_trades.csv')
    report=pd.DataFrame(rows)
    write(report,path/f'v8lab_stage_{stage}_comparison.csv')
    st.dataframe(report,hide_index=True)
    return True
