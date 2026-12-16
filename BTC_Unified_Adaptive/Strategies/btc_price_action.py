"""BTC price-action research: 12 scenarios x 3 entry modes.
Input: chronological, fully closed OHLCV candles. Signals at close, execution
must occur no earlier than next open. No production trading.
"""
import numpy as np
import pandas as pd

SCENARIOS = ("sweep_reversal","rejection","consolidation_fakeout","bull_trap",
             "bear_trap","support_resistance_flip","resistance_support_flip",
             "bull_flag","bear_flag","accumulation_breakout","distribution_breakdown",
             "compression_expansion")
MODES = ("early","breakout","retest")
CONFIGS = {f"PA{i:02d}:{mode}":(name,mode) for i,name in enumerate(SCENARIOS,1) for mode in MODES}

def signals(candles, config, atr_buffer=0.25, max_stop_pct=3.0, rr=2.0):
    if config not in CONFIGS or atr_buffer not in (0.1,0.25,0.5) or max_stop_pct<=0 or rr<=0:
        raise ValueError("Invalid configuration")
    d=candles.copy().reset_index(drop=True)
    o,h,l,c,v=(pd.to_numeric(d[k],errors="raise") for k in ("open","high","low","close","volume"))
    if not np.isfinite(d[["open","high","low","close","volume"]].astype(float)).all().all():
        raise ValueError("Nonfinite OHLCV")
    if ((l<=0)|(h<np.maximum(o,c))|(l>np.minimum(o,c))|(v<0)).any():
        raise ValueError("Invalid OHLCV")
    if "timestamp" in d and (not d.timestamp.is_monotonic_increasing or d.timestamp.duplicated().any()):
        raise ValueError("Candles must be sorted and unique")
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    atr=tr.rolling(14).mean()
    hi=h.shift().rolling(20).max(); lo=l.shift().rolling(20).min()
    rng=(h-l).replace(0,np.nan)
    bull=(c>o); bear=(c<o)
    lower=(np.minimum(o,c)-l)/rng; upper=(h-np.maximum(o,c))/rng
    tight=(hi-lo)<4*atr.shift()
    trend=c.shift()>c.shift(20)
    rvol=v/v.shift().rolling(20).mean().replace(0,np.nan)
    up=(c>hi); down=(c<lo)
    sweepbuy=(l<lo)&(c>lo)&bull
    sweepsell=(h>hi)&(c<hi)&bear
    false=pd.Series(False,index=d.index)
    name,mode=CONFIGS[config]
    setups={
      "sweep_reversal":(sweepbuy,sweepsell),
      "rejection":((l>=lo)&(l<=lo+0.5*atr)&(lower>0.5)&bull,(h<=hi)&(h>=hi-0.5*atr)&(upper>0.5)&bear),
      "consolidation_fakeout":(tight&sweepbuy,tight&sweepsell),
      "bull_trap":(false,up.shift(1,fill_value=False)&(c<hi.shift())&bear),
      "bear_trap":(down.shift(1,fill_value=False)&(c>lo.shift())&bull,false),
      "support_resistance_flip":(false,down.shift(1,fill_value=False)&(h>=lo.shift()-0.25*atr)&(c<lo.shift())&bear),
      "resistance_support_flip":(up.shift(1,fill_value=False)&(l<=hi.shift()+0.25*atr)&(c>hi.shift())&bull,false),
      "bull_flag":(trend&tight&up,false),
      "bear_flag":(false,~trend&tight&down),
      "accumulation_breakout":(tight&up&(rvol>=1.5),false),
      "distribution_breakdown":(false,tight&down&(rvol>=1.5)),
      "compression_expansion":(tight&up&(tr>1.5*atr.shift()),tight&down&(tr>1.5*atr.shift())),
    }
    buy,sell=setups[name]
    out=[]
    pending=None
    for i in range(21,len(d)):
        if not np.isfinite(atr[i]): continue
        if pending:
            j,side,level,anchor=pending
            if i-j>5 or (side==1 and l[i]<anchor) or (side==-1 and h[i]>anchor):
                pending=None
            else:
                hit=(c[i]>level if side==1 else c[i]<level)
                if mode=="retest":
                    hit=hit and (l[i]<=level+0.25*atr[i] if side==1 else h[i]>=level-0.25*atr[i])
                if hit:
                    stop=anchor-side*atr_buffer*atr[i]
                    risk=side*(c[i]-stop)
                    if 0<risk<=c[i]*max_stop_pct/100:
                        out.append(dict(index=i,side="BUY" if side==1 else "SELL",reference=c[i],stop=stop,target=c[i]+side*rr*risk,configuration=config))
                    pending=None
                    continue
        if pending or bool(buy[i])==bool(sell[i]): continue
        side=1 if buy[i] else -1
        anchor=min(l[i],lo[i]) if side==1 else max(h[i],hi[i])
        if mode!="early":
            pending=(i,side,h[i] if side==1 else l[i],anchor)
            continue
        stop=anchor-side*atr_buffer*atr[i]
        risk=side*(c[i]-stop)
        if 0<risk<=c[i]*max_stop_pct/100:
            out.append(dict(index=i,side="BUY" if side==1 else "SELL",reference=c[i],stop=stop,target=c[i]+side*rr*risk,configuration=config))
    return pd.DataFrame(out,columns=["index","side","reference","stop","target","configuration"])
