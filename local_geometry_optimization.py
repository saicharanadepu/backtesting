"""Training-only event studies; not portfolio returns or validated strategies."""
import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries
from local_geometry_validation import metrics

def optimize(candles,formations,start,end,progress=None):
    # Restrict both inputs to training cutoff; preserve pre-period warmup.
    frame=candles[candles.timestamp<end].reset_index(drop=True)
    found=formations[(formations.detected_at>=start)&(formations.detected_at<end)]
    c=frame.close.astype(float)
    movement=c.diff().abs().rolling(20).sum()
    eff=(c-c.shift(20))/movement.where(movement>0)
    regime=pd.Series(np.select([eff>=.25,eff<=-.25],["UP","DOWN"],default="SIDEWAYS"),index=frame.timestamp.to_numpy())
    regime=regime.where(eff.notna().to_numpy(),"UNKNOWN")
    # One-factor experiments around V8 baseline, not a Cartesian grid.
    settings=[("baseline",.25,False,2.)]
    settings += [("stop",b,n,2.) for n in (False,True) for b in (.1,.25,.5,.75,1.) if (b,n)!=(.25,False)]
    settings += [("target",.25,False,rr) for rr in (1.,1.5,3.,4.)]
    rows=[]
    for k,(experiment,buffer,nearest,rr) in enumerate(settings):
        if progress: progress(k,len(settings))
        trades=simulate_entries(frame,found,buffer=buffer,nearest=nearest,rr=rr)
        trades=trades[(trades.signal_at>=start)&(trades.exit_at<end)]
        trades["regime"]=trades.signal_at.map(regime)
        for cap in ((2.,3.,4.,6.,np.inf) if experiment=="stop" else (np.inf,)):
            subset=trades[trades.risk_atr<=cap]
            for market in ("ALL","UP","DOWN","SIDEWAYS","UNKNOWN"):
                selected=subset if market=="ALL" else subset[subset.regime==market]
                for (pattern,method,side),g in selected.groupby(["pattern","method","side"]):
                    m=metrics(g)
                    reason="INSUFFICIENT_TRADES" if m["closed"]<100 else "NONPOSITIVE_NET" if m["net_r"]<=0 else "LOW_PROFIT_FACTOR" if m["profit_factor"]<1.2 else "TRAINING_PASS"
                    rows.append(dict(pattern=pattern,method=method,side=side,market=market,experiment=experiment,buffer_atr=buffer,nearest=nearest,rr=rr,max_risk_atr=cap,**m,qualification=reason))
    if progress: progress(len(settings),len(settings))
    return pd.DataFrame(rows)
