import numpy as np

def confirmed_sweep(h,l,c,atr,i,side,lookback=30,age=5,pivot=2):
    series=l if side==1 else -h
    for k in range(i,max(-1,i-age),-1):
        if k<2*pivot+1 or not np.isfinite(atr[k]) or atr[k]<=0: continue
        anchors=[j for j in range(max(pivot,k-lookback),k-pivot) if series[j]<min(series[j-pivot:j]) and series[j]<min(series[j+1:j+pivot+1])]
        for j in reversed(anchors):
            level=series[j]
            if np.any(series[j+pivot+1:k]<level): continue
            penetration=(level-series[k])/atr[k]
            reclaim=(side*c[k]-level)/atr[k]
            if .05<=penetration<=1.5 and reclaim>=.1 and side*(c[i]-side*level)>=0:
                return dict(sweep_index=k,anchor_index=j,level=float(side*level),extreme=float(side*min(series[k:i+1])),depth_atr=float(penetration),reclaim_atr=float(reclaim))
    return None
