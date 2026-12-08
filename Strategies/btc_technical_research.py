"""Experimental causal technical setups, not validated trading systems."""
import numpy as np
import pandas as pd

CONFIGS=("TECH_ENGULFING","TECH_PINBAR","TECH_FIB_RETRACE","TECH_WAVE_PROXY","TECH_PITCHFORK","TECH_GANN_GRID")

def signals(candles, config, atr_buffer=.25, max_stop_pct=3., rr=2.):
    if config not in CONFIGS or atr_buffer not in (.1,.25,.5) or min(max_stop_pct,rr)<=0:
        raise ValueError("Invalid settings")
    d=candles.reset_index(drop=True)
    o,h,l,c=[pd.to_numeric(d[k],errors="raise") for k in ("open","high","low","close")]
    if not np.isfinite(np.column_stack([o,h,l,c])).all() or ((l<=0)|(h<np.maximum(o,c))|(l>np.minimum(o,c))).any():
        raise ValueError("Invalid candles")
    if "timestamp" in d and (not d.timestamp.is_monotonic_increasing or d.timestamp.duplicated().any()):
        raise ValueError("Invalid timestamps")
    atr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    # Pivots become known only after two subsequent closed bars.
    piv=[]
    rows=[]
    for i in range(20,len(d)):
        for j in ([i-2] if i>20 else range(2,i-1)):
            if h[j]>max(h[j-2:j]) and h[j]>max(h[j+1:j+3]): piv.append((j,1,h[j]))
            elif l[j]<min(l[j-2:j]) and l[j]<min(l[j+1:j+3]): piv.append((j,-1,l[j]))
        if not np.isfinite(atr[i]) or atr[i]<=0: continue
        side=0; anchor=None
        if config=="TECH_ENGULFING":
            if c[i]>o[i] and c[i-1]<o[i-1] and o[i]<=c[i-1] and c[i]>=o[i-1]: side=1
            elif c[i]<o[i] and c[i-1]>o[i-1] and o[i]>=c[i-1] and c[i]<=o[i-1]: side=-1
        elif config=="TECH_PINBAR":
            span=h[i]-l[i]
            if span>0:
                if min(o[i],c[i])-l[i]>.6*span and c[i]>o[i]: side=1
                elif h[i]-max(o[i],c[i])>.6*span and c[i]<o[i]: side=-1
        elif len(piv)>=3:
            a,b,z=piv[-3:]
            if a[1]!=z[1] or a[1]==b[1]: continue
            trend=-a[1]
            if config=="TECH_FIB_RETRACE":
                width=abs(b[2]-a[2])
                if width<=0: continue
                level=b[2]-trend*.618*width
                if trend==1 and l[i]<=level<=c[i] and c[i]>o[i] and l[i]>a[2]: side=1
                elif trend==-1 and h[i]>=level>=c[i] and c[i]<o[i] and h[i]<a[2]: side=-1
                anchor=a[2]
            elif config=="TECH_WAVE_PROXY":
                # Three-pivot impulse continuation proxy, not full Elliott count.
                if trend==1 and a[2]<z[2]<b[2] and c[i-1]<=b[2]<c[i]: side=1
                elif trend==-1 and a[2]>z[2]>b[2] and c[i-1]>=b[2]>c[i]: side=-1
                anchor=z[2]
            elif config=="TECH_PITCHFORK":
                midx=(b[0]+z[0])/2; midy=(b[2]+z[2])/2
                slope=(midy-a[2])/(midx-a[0])
                rail=z[2]+slope*(i-z[0])
                if slope>0 and z[1]==-1 and l[i]<=rail<=c[i] and c[i]>o[i]: side=1
                elif slope<0 and z[1]==1 and h[i]>=rail>=c[i] and c[i]<o[i]: side=-1
            elif config=="TECH_GANN_GRID":
                # Normalized price/time grid proxy, not a chart-angle claim.
                width=abs(b[2]-a[2]); duration=b[0]-a[0]
                if width<=0 or duration<=0: continue
                level=z[2]+trend*width/duration*(i-z[0])
                prev=level-trend*width/duration
                if trend==1 and c[i-1]<=prev and c[i]>level: side=1
                elif trend==-1 and c[i-1]>=prev and c[i]<level: side=-1
                anchor=z[2]
        if not side: continue
        if anchor is None: anchor=min(l[i-1:i+1]) if side==1 else max(h[i-1:i+1])
        stop=min(anchor,l[i])-atr_buffer*atr[i] if side==1 else max(anchor,h[i])+atr_buffer*atr[i]
        risk=side*(c[i]-stop)
        if 0<risk<=c[i]*max_stop_pct/100 and c[i]+side*rr*risk>0:
            rows.append(dict(index=i,side="BUY" if side==1 else "SELL",reference=c[i],stop=stop,target=c[i]+side*rr*risk,configuration=config))
    return pd.DataFrame(rows,columns=["index","side","reference","stop","target","configuration"])
