"""Exploratory causal filters on frozen baseline pivots; never auto-promote."""
import pandas as pd
from swing_review import evidence
from swing_accuracy import score

def compare(frame,q,labels,pivot):
    events=evidence(frame)
    tr=pd.concat([frame.high-frame.low,(frame.high-frame.close.shift()).abs(),(frame.low-frame.close.shift()).abs()],axis=1).max(axis=1)
    atr=tr.rolling(14,min_periods=14).mean()
    configs=[('baseline',0,0,0)]+[(f'atr_{x}',x,0,0) for x in (.25,.5,.75,1.)]+[(f'separation_{x}',0,x,0) for x in (3,5,8)]+[(f'structure_{x}',0,0,x) for x in (10,20)]+[('combined_exploratory',.5,5,10)]
    positions={t:i for i,t in enumerate(frame.index)}; summaries=[]; details=[]
    for name,strength,gap,lookback in configs:
        last={}; accepted=[]
        for e in events.itertuples(index=False):
            i=positions[e.pivot_close]; prev=last.get(e.side); other=last.get('low' if e.side=='high' else 'high'); reason='accepted'
            if strength and (pd.isna(atr.iloc[i]) or (other is not None and abs(e.price-other.price)<strength*atr.iloc[i])): reason='ATR_strength_or_warmup'
            elif gap and prev is not None and i-positions[prev.pivot_close]<gap: reason='same_side_separation'
            elif lookback and (i<lookback or (e.price<frame.high.iloc[i-lookback:i].max() if e.side=='high' else e.price>frame.low.iloc[i-lookback:i].min())): reason='not_trailing_structural_extreme'
            if reason=='accepted':
                label=e.label if name=='baseline' else ('H' if e.side=='high' else 'L') if prev is None else ('HH' if e.price>prev.price else 'LH' if e.price<prev.price else 'EH') if e.side=='high' else ('HL' if e.price>prev.price else 'LL' if e.price<prev.price else 'EL')
                accepted.append(dict(confirmed_at=e.confirmed_at,pivot_close=e.pivot_close,label=label,side=e.side,price=e.price,delay_minutes=e.delay_minutes)); last[e.side]=e
            if e.pivot_close in q.index: details.append(dict(configuration=name,pivot_close=e.pivot_close,confirmed_at=e.confirmed_at,side=e.side,price=e.price,decision=reason))
        a=pd.DataFrame(accepted,columns=events.columns); a=a[a.pivot_close.isin(q.index)]
        _,m=score(labels,q,a); summaries.append(dict(configuration=name,atr_threshold=strength,separation=gap,lookback=lookback,detected=len(a),**m))
    return pd.DataFrame(summaries),pd.DataFrame(details)
