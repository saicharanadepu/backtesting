"""Chronological candidate scoring; only closed historical labels are used."""
import numpy as np
import pandas as pd
from trade_execution_policy import enforce
from research_versions.v39_multi import stats

FEATURES=('trend','slope','momentum','rsi','volume','body','volatility','geometry_score','delta_ratio','ltf_momentum','htf3600','htf14400','htf86400')
def predict(train, query, boundary, step, mode='logistic'):
    train=train[(train.exit_at+step<=boundary)&train.net_r.notna()].copy()
    cols=[c for c in FEATURES if c in train and c in query and train[c].notna().any()]
    if len(train)<30 or not cols or train.net_r.gt(0).nunique()<2:return np.full(len(query),np.nan)
    a=train[cols].to_numpy(float); b=query[cols].to_numpy(float)
    med=np.nanmedian(a,axis=0); a=np.where(np.isfinite(a),a,med); b=np.where(np.isfinite(b),b,med)
    scale=np.std(a,axis=0); scale[scale<1e-9]=1; a=np.clip((a-med)/scale,-8,8); b=np.clip((b-med)/scale,-8,8); y=train.net_r.gt(0).to_numpy(float)
    if mode=='similarity':
        return np.array([(y[np.argsort(np.sum((a-x)**2,axis=1))[:30]].sum()+2)/(min(30,len(y))+4) for x in b])
    a=np.c_[np.ones(len(a)),a]; b=np.c_[np.ones(len(b)),b]; w=np.zeros(a.shape[1]);
    for _ in range(250):
        p=1/(1+np.exp(-np.clip(a@w,-30,30))); reg=w.copy(); reg[0]=0; w-=.1*(a.T@(p-y)/len(y)+.02*reg)
    return 1/(1+np.exp(-np.clip(b@w,-30,30)))

def trailing(q,frame,trigger=1.0,fee=.001,slippage=.0005):
    q=q.copy(); t=frame.timestamp.to_numpy(); o,h,l,c=[frame[k].to_numpy() for k in ('open','high','low','close')]
    for ix,x in q.iterrows():
        if pd.isna(x.exit_at) or x.status=="CENSORED":continue
        risk=abs(x.entry-x.sl); stop=x.sl; side=x.side
        if risk<=0:continue
        for k in range(np.searchsorted(t,x.entry_at),min(len(t),np.searchsorted(t,x.exit_at)+1)):
            if (l[k]<=stop if side==1 else h[k]>=stop):
                price=(min(o[k],stop) if side==1 else max(o[k],stop))*(1-side*slippage)
                q.loc[ix,['exit_at','exit_price','net_r','status']]=[t[k],price,(side*(price-x.entry)-fee*(price+x.entry))/risk,'SL'];break
            if (h[k]>=x.tp if side==1 else l[k]<=x.tp):break
            if side*((h[k] if side==1 else l[k])-x.entry)>=trigger*risk:
                stop=max(stop,c[k]-risk) if side==1 else min(stop,c[k]+risk)
    return q
