"""Causal research features. No trade filters or changes to baseline."""
import numpy as np
import pandas as pd

def pattern_context(candles, formations, pivot=3, lookback=250):
    t=candles.timestamp.to_numpy()
    h,l,c,o,v=(candles[k].to_numpy(dtype=float) for k in ("high","low","close","open","volume"))
    prev=pd.Series(c).shift()
    atr=pd.concat([pd.Series(h-l),(pd.Series(h)-prev).abs(),(pd.Series(l)-prev).abs()],axis=1).max(axis=1).rolling(14).mean().to_numpy()
    rv=(pd.Series(v)/pd.Series(v).shift().rolling(20).median().replace(0,np.nan)).to_numpy()
    highs=[]; lows=[]; cursor=-1; active={}; rows=[]
    for row in formations.sort_values(["detected_at","start"],kind="stable").to_dict("records"):
        i=int(np.searchsorted(t,row["detected_at"]))
        if i>=len(t) or t[i]!=row["detected_at"] or not np.isfinite(atr[i]) or atr[i]<=0: continue
        while cursor<i:
            cursor+=1; j=cursor-pivot
            if j<pivot: continue
            a=h[j-pivot:j+pivot+1]; b=l[j-pivot:j+pivot+1]
            if h[j]==max(a) and np.sum(a==h[j])==1: highs.append(j)
            if l[j]==min(b) and np.sum(b==l[j])==1: lows.append(j)
        scale=atr[i]; start=int(np.searchsorted(t,row["start"])); end=int(np.searchsorted(t,row["end"]))
        key=(row["pattern"],row["side"])
        recent=active.setdefault(key,[])
        recent[:]=[x for x in recent if x[1]>=i-500]
        match=next((x for x in recent if max(0,min(end,x[1])-max(start,x[0])+1)/max(1,max(end,x[1])-min(start,x[0])+1)>=.8),None)
        if match is None: recent.append((start,end))
        levels=sorted([(h[j],j) for j in highs if j>=i-lookback]+[(l[j],j) for j in lows if j>=i-lookback])
        zones=[]
        for price,j in levels:
            if zones and price-zones[-1][0][0]<=.5*scale: zones[-1].append((price,j))
            else: zones.append([(price,j)])
        candidates=[]
        for z in zones:
            center=float(np.median([x[0] for x in z]))
            touches=len(set(x[1] for x in z))
            candidates.append((center,touches))
        support=max((z for z in candidates if z[0]<c[i]),default=(np.nan,0))
        resistance=min((z for z in candidates if z[0]>c[i]),default=(np.nan,0))
        rows.append(dict(pattern=row["pattern"],side=row["side"],detected_at=row["detected_at"],start=row["start"],end=row["end"],causal_overlap=match is not None,geometry_score=row.get("geometry_score"),support=support[0],support_touches=support[1],resistance=resistance[0],resistance_touches=resistance[1],support_distance_atr=(c[i]-support[0])/scale,resistance_distance_atr=(resistance[0]-c[i])/scale,rvol=rv[i],body_atr=abs(c[i]-o[i])/scale))
    return pd.DataFrame(rows)
