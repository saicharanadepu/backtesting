"""Diagnostic-only causal reversal study. No exit policy selection or entry changes."""
import json, zipfile
import numpy as np
import pandas as pd
from phase2_recognition import bars15
from phase303 import features

RULES=('structure_break','failed_breakout','opposing_body','rsi_weak','momentum_weak','volume_pressure','multiple')

def signals(b):
    x=features(b); span=(b.high-b.low).replace(0,np.nan)
    for s in (1,-1):
        x[f'structure_break_{s}']=b.close.lt(b.low.shift().rolling(3).min()) if s==1 else b.close.gt(b.high.shift().rolling(3).max())
        x[f'opposing_body_{s}']=s*(b.close-b.open)/span<=-.6
        x[f'rsi_weak_{s}']=s*x.slope<0
        x[f'momentum_weak_{s}']=s*x.momentum<0
        x[f'volume_pressure_{s}']=x[f'opposing_body_{s}'] & (b.volume>=1.5*b.volume.shift().rolling(20).mean())
    return x

def resolve_edge(f, review_id, side):
    if review_id not in f.index:
        return None, 'missing_reference'
    rows=f.loc[[review_id]]
    rows=rows[rows.side.eq(side)]
    values=pd.to_numeric(rows['upper' if side==1 else 'lower'],errors='coerce')
    if values.empty or not np.isfinite(values).all():
        return None, 'invalid_reference'
    if values.nunique()!=1:
        return None, 'ambiguous_reference'
    return float(values.iloc[0]), 'resolved'

def execute(data, report, baseline, start,end,progress=lambda n,t:None):
    with zipfile.ZipFile(baseline) as z:
        meta=json.loads(z.read('metadata.json')); t=pd.read_csv(z.open('trades.csv'))
    if pd.Timestamp(meta['settings'][0])!=start or pd.Timestamp(meta['settings'][1])!=end: raise ValueError('Dates must match Phase 3.04 baseline')
    with zipfile.ZipFile(report) as z: f=pd.read_csv(z.open('independent_flags.csv')).set_index('review_id')
    t=t[t.config.isin(['1:minute_fixed','-1:minute_fixed'])].copy()
    b=bars15(data,int(start.timestamp()),int(end.timestamp())); b.index-=pd.Timedelta(minutes=15)
    v=data[['timestamp','volume']].copy(); v.index=pd.to_datetime(v.timestamp,unit='s',utc=True); b['volume']=v.volume.resample('15min').sum().reindex(b.index)
    if b.volume.isna().any() or not np.isfinite(b.volume).all() or (b.volume<0).any(): raise ValueError('Invalid volume')
    x=signals(b); m=data[['timestamp','open','high','low','close']].copy(); m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True); m=m.sort_index()
    fee,slip=[float(a)/10000 for a in meta['settings'][2:4]]; events=[]; audit=[]
    for i,r in enumerate(t.itertuples()):
        a=pd.Timestamp(r.entry_time); e=pd.Timestamp(r.exit_minute); s=int(r.side); dist=abs(r.entry-r.stop); edge, reference_status=resolve_edge(f,r.review_id,s)
        # Exclude exit minute and only consider signals executable strictly before original exit.
        w=b.loc[(b.index>=a)&(b.index+pd.Timedelta(minutes=15)<e)]
        q=x.loc[w.index]; tests={k:q[f'{k}_{s}'] for k in RULES if k not in ('failed_breakout','multiple')}; tests['failed_breakout']=s*(w.close-edge)<0 if edge is not None else pd.Series(False,index=w.index)
        # Count independent families, not RSI and momentum as separate votes.
        tests['multiple']=(tests['structure_break'].astype(int)+tests['failed_breakout'].astype(int)+tests['opposing_body'].astype(int)+(tests['rsi_weak']|tests['momentum_weak']).astype(int)>=3)
        path=m.loc[(m.index>=a)&(m.index<e)]; peak=max(0,float((s*((path.high if s==1 else path.low)-r.entry)/dist).max())) if len(path) else 0
        audit.append(dict(review_id=r.review_id,side=s,entry_time=a,exit_minute=e,reason=r.reason,pnl=r.pnl,mfe_r=peak,net_r=r.pnl/(r.qty*dist),giveback_r=peak-r.pnl/(r.qty*dist),eligible_bars=len(w),reference_status=reference_status))
        for name,mask in tests.items():
            available=edge is not None or name not in ('failed_breakout','multiple')
            hits=mask[mask.fillna(False)].index if available else mask.index[:0]; triggered=len(hits)>0; delta=np.nan; signal_time=None; next_open=np.nan; peak_before=np.nan
            if triggered:
                signal_time=hits[0]+pd.Timedelta(minutes=15); next_open=float(m.loc[signal_time,'open']); price=next_open*(1-s*slip); net=s*(price-r.entry)-fee*(price+r.entry); delta=(net-r.pnl/r.qty)*r.qty
                prior=path[path.index<signal_time]; peak_before=max(0,float((s*((prior.high if s==1 else prior.low)-r.entry)/dist).max())) if len(prior) else 0
            events.append(dict(review_id=r.review_id,side=s,rule=name,reason=r.reason,pnl=r.pnl,triggered=triggered,signal_time=signal_time,next_open=next_open,delta_pnl=delta,peak_before_r=peak_before,eligible_bars=len(w) if available else 0,reference_status=reference_status,diagnostic_available=available))
        progress(i+1,len(t))
    ev=pd.DataFrame(events); au=pd.DataFrame(audit); rows=[]
    for (s,k),g in ev.groupby(['side','rule']):
        eligible=g[g.eligible_bars>0]; h=eligible[eligible.triggered]; loss=eligible[eligible.pnl<0]; win=eligible[eligible.pnl>0]
        rows.append(dict(side=s,rule=k,eligible=len(eligible),unavailable=int((~g.diagnostic_available).sum()),triggered=len(h),loss_trigger_rate=loss.triggered.mean(),winner_trigger_rate=win.triggered.mean(),improved_losses=((h.pnl<0)&(h.delta_pnl>0)).sum(),reduced_winners=((h.pnl>0)&(h.delta_pnl<0)).sum(),delta_pnl=h.delta_pnl.sum(),status='DIAGNOSTIC_ONLY'))
    return pd.DataFrame(rows),au,ev
