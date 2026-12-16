"""Independent causal OHLCV confirmations; no outcome-dependent entry rules."""
import numpy as np
import pandas as pd
VARIANTS=('baseline','rejection','structure','relative_volume','acceleration','rsi_recovery','displacement','htf_context','retest_support','bottom_divergence')
def confirmation(b, atr, rsi, mom, variant):
    if '+' in variant:
        checks=[confirmation(b,atr,rsi,mom,v) for v in dict.fromkeys(variant.split('+'))]
        return lambda k,r,mode: all(check(k,r,mode) for check in checks)
    span=(b.high-b.low).replace(0,np.nan)
    masks={'baseline':b.close.notna(),'rejection':(b.close>b.open)&((np.minimum(b.open,b.close)-b.low)/span>=.35),'structure':b.close>b.high.shift().rolling(5).max(),'relative_volume':b.volume>=1.5*b.volume.shift().rolling(20).mean(),'acceleration':(mom>0)&(mom.diff()>0),'rsi_recovery':(rsi>45)&(rsi.diff()>0),'displacement':(b.close-b.open>=.6*atr)&((b.close-b.low)/span>=.75)}
    hourly=b.close.resample('1h',label='right',closed='right').last(); masks['htf_context']=(hourly>hourly.ewm(span=20,min_periods=20).mean()).reindex(b.index,method='ffill')
    masks['atr_expansion']=atr>atr.shift().rolling(20).mean()
    masks['break_strength']=(b.close>b.high.shift().rolling(5).max()) & (b.close-b.open>.4*atr)
    masks['engulfing']=(b.close>b.open)&(b.close>=b.open.shift())&(b.open<=b.close.shift())&(b.close.shift()<b.open.shift())
    if variant not in masks and variant not in ('sweep_reclaim','engulfing','retest_support','bottom_divergence'): raise ValueError(variant)
    mask=masks.get(variant,masks['baseline']).fillna(False).to_numpy(dtype=bool)
    def check(k,r,mode):
        if variant=='sweep_reclaim':
            j=max(0,k-8); prior=b.low.shift().rolling(5).min(); return bool(((b.low<prior)&(b.close>prior)).iloc[j:k+1].any())
        if variant=='retest_support': return mode!="retest" or b.close.iloc[k]>r.neckline and b.close.iloc[k]>b.open.iloc[k] and b.low.iloc[k]>=r.neckline-.25*r.atr
        if variant=='bottom_divergence': return bool(b.low.loc[r.second_bottom]<b.low.loc[r.first_bottom] and rsi.loc[r.second_bottom]>rsi.loc[r.first_bottom])
        return bool(mask[k])
    return check
