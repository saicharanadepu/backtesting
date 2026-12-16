"""Post-execution evidence audit. Counterfactuals are diagnostic, never entry features."""
import numpy as np
import pandas as pd
from research_versions.v39_multi import stats

def evidence(frame, trades, step, horizon, cuts):
    t=frame.timestamp.to_numpy(); h=frame.high.to_numpy(); l=frame.low.to_numpy()
    out=[]
    for r in trades.to_dict('records'):
        a=np.searchsorted(t,r['entry_at']); b=np.searchsorted(t,r['exit_at']); risk=abs(r['entry']-r['sl']); side=r['side']
        if a>=len(t) or b>=len(t) or b<a or risk<=0: continue
        favorable=h[a:b+1]-r['entry'] if side==1 else r['entry']-l[a:b+1]
        adverse=r['entry']-l[a:b+1] if side==1 else h[a:b+1]-r['entry']
        end=min(a+horizon,len(t),np.searchsorted(t,cuts[{'train':1,'validation':2,'holdout':3}[r['fold']]]))
        later=h[b+1:end] if side==1 else l[b+1:end]
        r.update(mfe_r=max(0,float(max(favorable)))/risk,mae_r=max(0,float(max(adverse)))/risk,exit_bar_ambiguous=bool(favorable[-1]>=abs(r['tp']-r['entry']) and adverse[-1]>=risk),target_after_stop=bool((later>=r['tp']).any() if side==1 else (later<=r['tp']).any()) if r['status']=='SL' and end==a+horizon else None)
        out.append(r)
    return pd.DataFrame(out)

def save(path,frame,bt,step,horizon,cuts):
    e=evidence(frame,bt,step,horizon,cuts); e.to_csv(path/'deep_trade_evidence.csv',index=False)
    if e.empty:return
    e[e.net_r.lt(0)].to_csv(path/'deep_loss_evidence.csv',index=False)
    rows=[]
    for key,g in e.groupby(['pattern','side','method','fold','regime'],dropna=False):
        rows.append(dict(zip(['pattern','side','method','fold','regime'],key),**stats(g),mean_mae_r=g.mae_r.mean(),mean_mfe_r=g.mfe_r.mean(),target_after_stop_count=int(g.target_after_stop.eq(True).sum())))
    pd.DataFrame(rows).to_csv(path/'deep_regime_summary.csv',index=False)
