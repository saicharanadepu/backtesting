"""Causal MSS experiment. Sweep is a prior wick/reclaim proxy, not order flow."""
import pandas as pd
import numpy as np

def annotate_mss(b,x):
    x=x.copy(); x['mss_displacement']=False; x['mss_sweep']=False; x['mss_bos_time']=pd.NaT
    x['mss_bos_time']=pd.to_datetime(x['mss_bos_time'],utc=True)
    for mode,q in x.groupby('mode'):
        last_sweep={}; pending={}
        sweep_rows=x[(x["mode"]=="wick") & x.choch_class.eq("wick_only")].sort_values("time")
        sweep_iter=iter(sweep_rows.itertuples()); sweep=next(sweep_iter,None)
        for t,g in q.sort_values('time').groupby('time',sort=True):
            i=b.index.get_loc(t)
            while sweep is not None and sweep.time<t:
                last_sweep[sweep.side]=b.index.get_loc(sweep.time); sweep=next(sweep_iter,None)
            for r in g.itertuples():
                side=r.side; opposite='low' if side=='high' else 'high'
                if r.choch_class=='major_invalidation_candidate':
                    x.at[r.Index,'mss_displacement']=bool(r.body_atr>=1 and abs(r.close-r.level)>=.1*r.atr)
                    x.at[r.Index,'mss_sweep']=i-last_sweep.get(opposite,-100000)<=10
                    pending.setdefault(side,[]).append((r.Index,i,r.level,r.pivot_close))
                elif r.event=='BOS' and r.choch_class=='continuation':
                    for idx,j,level,pivot in pending.get(side,[]):
                        if 0<i-j<=10 and r.pivot_close>pivot and r.confirmed_at> x.at[idx,'time']:
                            closes=b.close.iloc[j+1:i+1]; valid=(closes>=level).all() if side=='high' else (closes<=level).all()
                            if valid and pd.isna(x.at[idx,'mss_bos_time']): x.at[idx,'mss_bos_time']=t
            for r in g.itertuples():
                if r.choch_class=='wick_only': last_sweep[r.side]=i
            for side in list(pending): pending[side]=[(idx,j,l,p) for idx,j,l,p in pending[side] if i-j<=10 and pd.isna(x.at[idx,'mss_bos_time'])]
    return x

def report(x):
    base=x.choch_class.eq('major_invalidation_candidate'); d=x.mss_displacement; s=x.mss_sweep; b=x.mss_bos_time.notna(); rows=[]
    for name,mask in [('A',base),('B',base&d),('C',base&s),('D',base&b),('E',base&d&s),('F',base&d&b),('G',base&d&s&b)]:
        q=x[mask].copy(); q['configuration']=name
        q['confirmation_time']=q.mss_bos_time if name in ('D','F','G') else q.time
        q['delay_minutes']=(q.confirmation_time-q.time).dt.total_seconds()/60
        rows.append(q)
    return pd.concat(rows,ignore_index=True)
