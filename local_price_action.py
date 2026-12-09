"""Experimental closed-candle price action detectors for local research only."""
import pandas as pd
import math

SCENARIOS=("Liquidity Sweep Reversal","Rejection Without Sweep","Consolidation Fakeout","Bull Trap","Bear Trap","Support to Resistance Flip","Resistance to Support Flip","Bull Flag Continuation","Bear Flag Continuation","Accumulation Breakout","Distribution Breakdown","Volatility Compression and Expansion")
ENTRIES=("Early","Breakout","Retest")
MODELS={f"PA{i+1:02d}-V":(name,"Adaptive volume") for i,name in enumerate(SCENARIOS)}

def detect_price_action(d, side, sid, atr_buffer=.25):
    out={"Direction":"Long" if side==1 else "Short","Stage":"WAIT"}
    if len(d)<50 or side not in (1,-1): return out
    name,entry=MODELS[sid]
    if name in ("Bull Trap","Support to Resistance Flip","Bear Flag Continuation","Distribution Breakdown") and side!= -1: return out
    if name in ("Bear Trap","Resistance to Support Flip","Bull Flag Continuation","Accumulation Breakout") and side!=1: return out
    h=d.high if side==1 else -d.low
    l=d.low if side==1 else -d.high
    c=side*d.close
    o=side*d.open
    atr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    baseline=d.volume.shift(1).rolling(20).median()
    rv=d.volume.div(baseline.where(baseline>0))
    def setup(i):
        a=float(atr.iloc[i]); floor=float(l.iloc[i-20:i].min()); ceiling=float(h.iloc[i-20:i].max())
        if not math.isfinite(a) or a<=0:return None
        sweep=l.iloc[i]<floor<c.iloc[i]
        rejection=l.iloc[i]>=floor and l.iloc[i]<=floor+.3*a and c.iloc[i]>o.iloc[i] and min(c.iloc[i],o.iloc[i])-l.iloc[i]>.5*a
        narrow=ceiling-floor<5*a
        breakout=c.iloc[i]>ceiling and c.iloc[i]-o.iloc[i]>.5*a
        trend=c.iloc[i-6]-c.iloc[i-25]>2*a
        flag=h.iloc[i-5:i].max()-l.iloc[i-5:i].min()<3*a
        compressed=atr.iloc[i-1]<.75*atr.iloc[i-25:i-1].median()
        if name=="Liquidity Sweep Reversal": ok=sweep
        elif name=="Rejection Without Sweep": ok=rejection
        elif name=="Consolidation Fakeout": ok=narrow and sweep
        elif name in ("Bull Trap","Bear Trap"): ok=sweep and c.iloc[i-1]<l.iloc[i-21:i-1].min()
        elif name in ("Support to Resistance Flip","Resistance to Support Flip"): ok=breakout and c.iloc[i-20]<c.iloc[i-30]
        elif name in ("Bull Flag Continuation","Bear Flag Continuation"): ok=trend and flag and c.iloc[i]>h.iloc[i-5:i].max()
        elif name in ("Accumulation Breakout","Distribution Breakdown"): ok=narrow and breakout
        else: ok=compressed and breakout
        if not ok:return None
        return float(l.iloc[i]),float(h.iloc[i]),a
    k=len(d)-1
    for i in range(k,max(30,k-12)-1,-1):
        z=setup(i)
        if z is None:continue
        low,level,a=z
        if i<k and l.iloc[i+1:k+1].min()<low:continue
        breaks=[j for j in range(i+1,k+1) if c.iloc[j]>level and c.iloc[j-1]<=level]
        # Replay the first eligible entry for this setup, using only closed bars.
        chosen=None
        for j in range(i,k+1):
            if j>i and l.iloc[j]<low: break
            v=float(rv.iloc[j])
            if not math.isfinite(v): continue
            method=None
            if j==i and v>=1.8 and c.iloc[j]-o.iloc[j]>=.5*a:
                method="Early"
            elif breaks and j==breaks[0] and v>=1.5 and c.iloc[j]-o.iloc[j]>=.5*a:
                method="Breakout"
            elif breaks and j>breaks[0] and l.iloc[j]<=level+.15*a and c.iloc[j]>level and c.iloc[j]>o.iloc[j] and v>=1.1:
                method="Retest"
            if method is None: continue
            price=float(c.iloc[j]); stop=low-atr_buffer*a; risk=price-stop
            if not 0<risk<=4*a: continue
            chosen=(j,method,price,stop,risk,v)
            break
        if chosen is None or chosen[0]!=k: continue
        _,method,price,stop,risk,v=chosen
        out.update({"Stage":"RETEST","Entry method":method,"RVOL":v,"Reason":f"{name}: {method}, RVOL={v:.2f}","Setup timestamp":int(d.timestamp.iloc[i]),"Reference entry":side*price,"Stop":side*stop,"TP2":side*(price+2*risk),"Signal UTC":str(pd.to_datetime(d.timestamp.iloc[k],unit="s",utc=True))})
        return out
    return out
