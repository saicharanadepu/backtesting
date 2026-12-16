"""Experimental closed-bar SMC rules, not validated trading models."""
import numpy as np
import pandas as pd

def advanced(d, side, sid, name):
    wait={"Direction":"Long" if side==1 else "Short","Stage":"WAIT","Model":name,"Strategy ID":sid,"Strategy version":"2.0"}
    if len(d)<65: return wait
    h=(d.high if side==1 else -d.low).to_numpy()
    l=(d.low if side==1 else -d.high).to_numpy()
    c=(side*d.close).to_numpy(); o=(side*d.open).to_numpy()
    i=len(d)-1
    a=float(np.mean(h[i-14:i]-l[i-14:i]))
    if not np.isfinite(a) or a<=0: return wait
    bullish=c[i]>o[i]
    if not bullish: return wait
    def pivots(x,low,k,end):
        return [j for j in range(k,end-k) if (x[j]<=min(x[j-k:j+k+1]) if low else x[j]>=max(x[j-k:j+k+1]))]
    lows=pivots(l,True,3,i); highs=pivots(h,False,3,i)
    if not lows or not highs: return wait
    pl=l[lows[-1]]; ph=h[highs[-1]]
    stop=None; level=None
    def reject(lo,hi):
        return l[i]<=hi and h[i]>=lo and c[i]>hi
    if sid=="SMC08":
        major=pivots(h,False,6,i)
        if major and c[i-1]<=h[major[-1]]<c[i] and min(l[i-12:i])<min(l[i-32:i-12]):
            level=h[major[-1]]; stop=min(l[i-12:i+1])
    elif sid=="SMC09":
        if len(lows)>=2 and len(highs)>=2 and pl>l[lows[-2]] and ph>h[highs[-2]] and c[i-1]<=ph<c[i]:
            level=ph; stop=pl
    elif sid=="SMC10":
        if len(lows)>=2 and abs(pl-l[lows[-2]])<=.2*a and l[i]<min(pl,l[lows[-2]]) and c[i]>max(pl,l[lows[-2]]):
            level=pl; stop=l[i]
    elif sid=="SMC11":
        if len(lows)>=2 and pl>l[lows[-2]] and l[lows[-2]]<l[i]<pl<c[i] and c[i]>h[i-1]:
            level=pl; stop=l[lows[-2]]
    elif sid in ("SMC12","SMC13"):
        for j in range(i-2,max(2,i-30),-1):
            if sid=="SMC12":
                # Failed bullish block reclaimed, then retested.
                ok=c[j]<o[j] and min(c[j+1:i])<l[j] and c[i-1]>h[j]
            else:
                # Last opposing candle before a displacement; no prior close through zone.
                ok=c[j]<o[j] and c[j+1]>h[j] and c[j+1]-o[j+1]>.7*a and min(c[j+1:i])>=l[j]
            if ok and reject(l[j],h[j]):
                level=h[j]; stop=min(l[j],l[i]); break
    elif sid=="SMC14":
        for j in range(i-2,max(2,i-30),-1):
            if h[j]<l[j-2] and c[i-1]>l[j-2] and reject(h[j],l[j-2]):
                level=l[j-2]; stop=min(h[j],l[i]); break
    elif sid=="SMC15":
        if lows[-1]<highs[-1] and ph>pl:
            lo=ph-.79*(ph-pl); hi=ph-.62*(ph-pl)
            if reject(lo,hi) and l[i]>pl:
                level=hi; stop=pl
    elif sid=="SMC16":
        ts=pd.to_datetime(d.timestamp,unit="s",utc=True)
        step=float(d.timestamp.iloc[-1]-d.timestamp.iloc[-2])
        # UTC fixed windows, only completed Asia session on intraday bars.
        mask=(ts.dt.date==ts.iloc[-1].date()) & (ts.dt.hour<8)
        idx=np.flatnonzero(mask.to_numpy())
        if step<=3600 and ts.iloc[-1].hour>=8 and len(idx)>=8*3600/step:
            floor=min(l[idx])
            if l[i]<floor<c[i]: level=floor; stop=l[i]
    elif sid=="SMC17":
        j=i-1
        while j>i-12 and c[j]<o[j]: j-=1
        if j<i-1 and c[i-1]<o[j+1]<c[i] and min(l[j+1:i+1])<min(l[j-10:j+1]):
            level=o[j+1]; stop=min(l[j+1:i+1])
    elif sid=="SMC18":
        gaps=[]
        for j in range(i-30,i):
            if l[j]>h[j-2]: gaps.append((1,h[j-2],l[j]))
            if h[j]<l[j-2]: gaps.append((-1,h[j],l[j-2]))
        for k,(direction,lo,hi) in enumerate(gaps):
            for other,x,y in gaps[k+1:]:
                if direction!=other and max(lo,x)<min(hi,y) and reject(max(lo,x),min(hi,y)):
                    level=min(hi,y); stop=min(l[i],max(lo,x))
    if stop is None: return wait
    stop-=.2*a; risk=c[i]-stop
    if risk<=0 or not np.isfinite(risk): return wait
    return {**wait,"Stage":"RETEST","Sweep price":side*level,"Events":name,"Age (candles)":0,"Invalidation":side*stop,"Reference entry":side*c[i],"Stop":side*stop,"TP1":side*(c[i]+risk),"TP2":side*(c[i]+2*risk),"TP3":side*(c[i]+3*risk),"Signal UTC":str(pd.to_datetime(d.timestamp.iloc[i],unit="s",utc=True))}
