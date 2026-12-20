"""R012 causal execution-timeframe breakout acceptance, research only.

Uses known range boundaries; no requirement that a future setup breakout occur.
Closed-candle structural proxy (cross/retest high-low), not a 5m Phase 1 BOS.
"""
import argparse,sys
from pathlib import Path
import numpy as np
import pandas as pd
from rectangle_trade_replay import Config,load
from rectangle_textbook_replay import features,signal,execute

def acceptance_signals(x,e,cfg):
    records=[];eligible={}
    for rid,g in e.groupby('rectangle_id',sort=False):
        g=g.sort_values('at');first=g.iloc[0]
        if first.event!='rectangle_confirmed':continue
        lower,upper=first.lower,first.upper;width=upper-lower
        if width<=0:continue
        maturity=g[g.event=='rectangle_matured']
        maturity_at=maturity['at'].iloc[0] if len(maturity) else None
        # Known terminal events invalidate the watch at their own close.
        end=g[g.event.isin(['false_breakout','retest_expired','ambiguous_sweep'])]
        cutoff=end['at'].iloc[0] if len(end) else x.index[-1]+pd.Timedelta(nanoseconds=1)
        # A retest is an event, not a terminal failure; do not scan indefinitely after lifecycle ends.
        retest=g[g.event=='retest']
        if len(retest):
            # allow the first execution candle after known retest (signal confirmation)
            j=x.index.searchsorted(retest['at'].iloc[0],side='right')
            if j<len(x):cutoff=min(cutoff,x.index[j]+pd.Timedelta(nanoseconds=1))
        lo=x.index.searchsorted(first['at'],side='right')
        hi=x.index.searchsorted(cutoff,side='left')
        for path in ('acceptance','retest_acceptance'):
            for model in ('textbook','st','st_all'):
                eligible[(path,'developing',model)]=eligible.get((path,'developing',model),0)+1
                if maturity_at is not None:eligible[(path,'mature',model)]=eligible.get((path,'mature',model),0)+1
                side=0;cross_extreme=None;retest_extreme=None
                for i in range(lo,min(hi,len(x)-1)):
                    q=x.iloc[i];t=x.index[i]
                    if not np.isfinite(q.atr) or q.atr<=0:continue
                    a=q.atr;gap=cfg.atr_buffer*a;prev=x.iloc[i-1]
                    if not side:
                        side=1 if q.close>upper+gap and prev.close<=upper+gap else -1 if q.close<lower-gap and prev.close>=lower-gap else 0
                        if side:
                            # initial impulse must actually close outside with directional body
                            if side*(q.close-q.open)<.2*a:break
                            cross_extreme=q.high if side==1 else q.low
                        continue
                    level=upper if side==1 else lower
                    if side*(q.close-level)<-gap:break
                    touch=q.low<=level+gap if side==1 else q.high>=level-gap
                    if path=='acceptance':
                        # hold outside and then clear the first breakout candle extreme
                        if touch:break # separate retest cohort
                        if side*(q.close-cross_extreme)<=0 or side*(q.close-q.open)<.2*a:continue
                        stop=min(level,prev.low,q.low)-gap if side==1 else max(level,prev.high,q.high)+gap
                    else:
                        if touch:
                            extreme=q.low if side==1 else q.high
                            retest_extreme=extreme if retest_extreme is None else (min(retest_extreme,extreme) if side==1 else max(retest_extreme,extreme))
                        if retest_extreme is None:continue
                        prior_extreme=prev.high if side==1 else prev.low
                        if side*(q.close-level)<=gap or side*(q.close-prior_extreme)<=0 or side*(q.close-q.open)<.2*a:continue
                        stop=min(level,retest_extreme,q.low)-gap if side==1 else max(level,retest_extreme,q.high)+gap
                    if not signal(q,side,'retest',lower,upper,model,cfg):continue
                    target=level+side*width
                    # Refuse exhausted setups; current decision close and next-open execution both checked.
                    if side*(target-q.close)<cfg.reward_risk*side*(q.close-stop):break
                    stage='mature' if maturity_at is not None and maturity_at<=t else 'developing'
                    records.append(dict(rectangle_id=rid,stage=path,maturity=stage,model=model,side=side,decision=t,entry_index=i+1,stop=stop,lower=lower,upper=upper))
                    break
    return pd.DataFrame(records,columns=['rectangle_id','stage','maturity','model','side','decision','entry_index','stop','lower','upper']),eligible

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('events',type=Path);p.add_argument('out',type=Path);p.add_argument('--engine',type=Path,required=True);a=p.parse_args()
    sys.path.insert(0,str(a.engine.resolve()))
    b,e,ctx=load(a.report,a.events);cfg=Config();x=features(b,ctx,a.report,a.engine)
    s,n=acceptance_signals(x,e,cfg);r,t=execute(x,s,n,cfg)
    a.out.mkdir(exist_ok=False,parents=True);r.to_csv(a.out/'summary.csv',index=False);t.to_csv(a.out/'trades.csv',index=False);s.to_csv(a.out/'signals.csv',index=False)
    print(r.to_string(index=False))
