"""Experimental liquidity pool detection, separate from baseline strategy."""
import numpy as np
import pandas as pd

def detect_pools(candles, pivot=3, lookback=100, tolerance=.2, min_penetration=.05, min_reclaim=.05, equal_only=False):
    if pivot<1 or lookback<2*pivot or min(tolerance,min_penetration,min_reclaim)<0:
        raise ValueError("Invalid detector parameters")
    d=candles.reset_index(drop=True)
    h,l,c=(d[k].to_numpy(float) for k in ("high","low","close"))
    t=d.timestamp.to_numpy()
    if len(t)==0: return pd.DataFrame()
    if np.any(np.diff(t)<=0) or not np.isfinite(np.column_stack((h,l,c))).all() or np.any(h<l):
        raise ValueError("Invalid chronological candles")
    prev=np.r_[c[0],c[:-1]]
    atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14).mean().shift(1).to_numpy()
    rows=[]; active={1:[],-1:[]}
    for i in range(2*pivot+1,len(d)):
        j=i-pivot-1
        for side,price in ((1,l),(-1,-h)):
            # Confirmed before the sweep candle opens.
            window=price[j-pivot:j+pivot+1]
            if price[j]==window.min() and (window==price[j]).sum()==1:
                if not np.any(price[j+1:i]<price[j]): active[side].append(j)
            anchors=[k for k in active[side] if k>=i-lookback]
            a=atr[i]
            if not np.isfinite(a) or a<=0:
                active[side]=[k for k in anchors if price[i]>=price[k]]
                continue
            swept=[k for k in anchors if price[i]<price[k]]
            candidates=[]
            for k in swept:
                cluster=[q for q in anchors if abs(price[q]-price[k])<=tolerance*a]
                level=min(price[q] for q in cluster)
                penetration=(level-price[i])/a
                reclaim=(side*c[i]-level)/a
                if penetration>=min_penetration and reclaim>=min_reclaim and (not equal_only or len(cluster)>=2):
                    candidates.append((len(cluster),k,cluster,level,penetration,reclaim))
            if candidates:
                count,k,cluster,level,penetration,reclaim=max(candidates,key=lambda x:(x[0],x[1]))
                rows.append(dict(pattern="Liquidity Sweep Reversal - Pool V1",side=side,detected_at=int(t[i]),
                    pool_type="equal_pivots" if count>=2 else "single_pivot",pool_level=float(side*level),
                    touches=count,anchor_indices=cluster,sweep_index=i,penetration_atr=float(penetration),
                    reclaim_atr=float(reclaim),close_location=float((side*c[i]-price[i])/max(h[i]-l[i],1e-12))))
            # Consumed levels cannot produce repeated signals.
            active[side]=[k for k in anchors if k not in swept]
    return pd.DataFrame(rows)

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("csv"); p.add_argument("--output",default="liquidity_pool_candidates.csv")
    p.add_argument("--pivot",type=int,default=3); p.add_argument("--lookback",type=int,default=100)
    p.add_argument("--tolerance",type=float,default=.2); p.add_argument("--min-penetration",type=float,default=.05)
    p.add_argument("--min-reclaim",type=float,default=.05); p.add_argument("--equal-only",action="store_true")
    a=p.parse_args()
    result=detect_pools(pd.read_csv(a.csv),a.pivot,a.lookback,a.tolerance,a.min_penetration,a.min_reclaim,a.equal_only)
    result.to_csv(a.output,index=False)
    print(f"Detected {len(result)} candidate events; no trade performance calculated.")
