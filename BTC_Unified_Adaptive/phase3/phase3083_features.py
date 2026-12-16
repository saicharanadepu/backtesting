"""Causal closed-bar market behavior proxies; not resting order-book observations."""
import pandas as pd
import numpy as np

def behavior(b,o):
    span=(b.high-b.low).replace(0,np.nan)
    hi=b.high.shift().rolling(20).max(); lo=b.low.shift().rolling(20).min()
    valid=o.volume.notna() & o.delta.notna() & o.rvol.notna() & o.cvd_change.notna() & ~o.price_quarantined.rolling(21,min_periods=21).max().fillna(1).astype(bool)
    out=pd.DataFrame(index=b.index)
    for side in (1,-1):
        edge=lo if side==1 else hi; extreme=b.low if side==1 else b.high
        recovery=side*(b.close-extreme)/span
        sweep=(side*(extreme-edge)<0)&(side*(b.close-edge)>0)
        runedge=hi if side==1 else lo
        run=(side*(b.close-runedge)>0)&(side*(b.close-b.open)>0)&(side*o.delta>0)&(o.rvol>1.5)
        absorption=(recovery>.65)&(side*o.delta<-.1)&(o.rvol>1.5)
        exhaustion=(recovery>.5)&(side*(extreme-extreme.shift())<0)&(o.volume<o.volume.shift())&(o.volume.shift()<o.volume.shift(2))
        silent=(side*(b.close-b.close.shift(3))>0)&(side*o.cvd_change<0)
        footprint=o['diagonal_up' if side==1 else 'diagonal_down'].gt(0)
        for name,flag in dict(sweep=sweep,run=run,absorption=absorption,exhaustion=exhaustion,silent=silent,footprint=footprint,delta=side*o.delta>.1,cvd=side*o.cvd_change>0).items():
            out[f'{side}_{name}']=(flag&valid).fillna(False)
    out['available']=valid
    bull=out['1_sweep']|out['1_run']|out['1_absorption']; bear=out['-1_sweep']|out['-1_run']|out['-1_absorption']
    out['decision']=np.select([bull&~bear,bear&~bull],['BUY','SELL'],default='WAIT')
    return out
