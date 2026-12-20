"""R011 first execution-timeframe boundary-cross challenger.

Event and candle timestamps must be CLOSE times. Entry logic is timeframe
independent; current input adapter is BTC 15m setup/5m execution only.
"""
from pathlib import Path
import argparse
import numpy as np
import pandas as pd
from rectangle_trade_replay import Config,load,features,signal
from rectangle_textbook_replay import execute

def earlier_signals(x,e,cfg):
    records=[];eligible={}
    for rid,g in e.groupby('rectangle_id',sort=False):
        g=g.sort_values('at');first=g.iloc[0]
        if first.event!='rectangle_confirmed':continue
        lower,upper=first.lower,first.upper;width=upper-lower
        if width<=0:continue
        matured=g[g.event=='rectangle_matured']
        maturity_at=matured['at'].iloc[0] if len(matured) else None
        # At runtime, the first terminal/breakout event ends the developing-range watch.
        # Never require a subsequent 15m breakout as a condition of an earlier 5m signal.
        end=g[~g.event.isin(['rectangle_confirmed','rectangle_matured'])]
        cutoff=end['at'].iloc[0] if len(end) else x.index[-1]+pd.Timedelta(nanoseconds=1)
        lo=x.index.searchsorted(first['at'],side='right');hi=x.index.searchsorted(cutoff,side='right')
        for model in ('context','full'):
            key=('breakout','developing',model);eligible[key]=eligible.get(key,0)+1
            if maturity_at is not None:
                key=('breakout','mature',model);eligible[key]=eligible.get(key,0)+1
            for i in range(lo,min(hi,len(x)-1)):
                t=x.index[i];q=x.iloc[i];prev=x.close.iat[i-1]
                if not np.isfinite(q.atr) or q.atr<=0:continue
                margin=cfg.atr_buffer*q.atr
                side=1 if q.close>upper+margin and prev<=upper+margin else -1 if q.close<lower-margin and prev>=lower-margin else 0
                if not side:continue
                # At exactly the setup lifecycle close, only a matching close breakout is eligible.
                if t==cutoff and len(end) and (end.iloc[0].event!='breakout' or end.iloc[0].side!=side):break
                if not signal(q,side,'breakout',lower,upper,model,cfg):break
                level=upper if side==1 else lower
                stop=min(level,q.low)-cfg.atr_buffer*q.atr if side==1 else max(level,q.high)+cfg.atr_buffer*q.atr
                target=level+side*width
                # Remaining measured move calculation at decision close; executor rechecks next-open fill.
                if side*(target-q.close)<cfg.reward_risk*side*(q.close-stop):break
                maturity='mature' if maturity_at is not None and maturity_at<=t else 'developing'
                records.append(dict(rectangle_id=rid,stage='breakout',maturity=maturity,model=model,side=side,decision=t,entry_index=i+1,stop=stop,lower=lower,upper=upper))
                break
    return pd.DataFrame(records,columns=['rectangle_id','stage','maturity','model','side','decision','entry_index','stop','lower','upper']),eligible

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('events',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    b,e,ctx=load(a.report,a.events);cfg=Config();x=features(b,ctx)
    s,n=earlier_signals(x,e,cfg);r,t=execute(x,s,n,cfg)
    a.out.mkdir(exist_ok=False,parents=True);r.to_csv(a.out/'summary.csv',index=False);t.to_csv(a.out/'trades.csv',index=False);s.to_csv(a.out/'signals.csv',index=False)
    print(r.to_string(index=False))
