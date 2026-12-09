"""Experimental geometry-only detector. All indices refer to closed candles."""
import numpy as np
import pandas as pd

def scan_geometry(data, windows=(24,50,100,200,500), pivot=3, progress=None):
    d=data.reset_index(drop=True)
    h,l,c=(d[k].to_numpy(dtype=float) for k in ("high","low","close"))
    t=d.timestamp.to_numpy()
    if len(t)>1 and np.any(np.diff(t)<=0): raise ValueError("Candles must be chronological and unique")
    if not np.isfinite(np.column_stack((h,l,c))).all() or np.any(h<l): raise ValueError("Invalid OHLC")
    prev=np.r_[c[0],c[:-1]] if len(c) else c
    atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14).mean().to_numpy()
    highs=[]; lows=[]; seen=set(); results=[]
    for i in range(2*pivot,len(d)):
        j=i-pivot
        new_h=h[j]==max(h[j-pivot:i+1]) and np.sum(h[j-pivot:i+1]==h[j])==1
        new_l=l[j]==min(l[j-pivot:i+1]) and np.sum(l[j-pivot:i+1]==l[j])==1
        if new_h: highs.append(j)
        if new_l: lows.append(j)
        if progress and (i%1000==0 or i==len(d)-1): progress(i+1,len(d))
        if not (new_h or new_l) or not np.isfinite(atr[i]) or atr[i]<=0: continue
        a=atr[i]
        def emit(name,side,points,window):
            key=(name,side,tuple(points))
            if key in seen: return
            seen.add(key)
            results.append(dict(pattern=name,side=side,detected_at=int(t[i]),window=window,
                start=int(t[min(points)]),end=int(t[max(points)]),duration_bars=max(points)-min(points)+1,
                swing_indices=list(points),swing_timestamps=[int(t[x]) for x in points]))
        for w in windows:
            for side,peaks,troughs,price,opposite in ((1,lows,highs,-l,h),(-1,highs,lows,h,-l)):
                p=[x for x in peaks[-100:] if x>=i-w]
                q=[x for x in troughs[-100:] if x>=i-w]
                if len(p)>=2 and p[-1]==j:
                    x,y=p[-2:]
                    middle=[z for z in q if x<z<y]
                    if middle and abs(price[x]-price[y])<=.6*a:
                        z=max(middle,key=lambda z:opposite[z])
                        if opposite[z]+min(price[x],price[y])>=a:
                            emit("Double Bottom" if side==1 else "Double Top",side,[x,z,y],w)
                if len(p)>=3 and p[-1]==j:
                    x,y,z=p[-3:]
                    left=[k for k in q if x<k<y]; right=[k for k in q if y<k<z]
                    if left and right:
                        u=max(left,key=lambda k:opposite[k]); v=max(right,key=lambda k:opposite[k])
                        if min(opposite[u],opposite[v])+min(price[x],price[y],price[z])>=a:
                            if max(price[x],price[y],price[z])-min(price[x],price[y],price[z])<=.6*a:
                                emit("Triple Bottom" if side==1 else "Triple Top",side,[x,u,y,v,z],w)
                            if abs(price[x]-price[z])<=.6*a and price[y]>max(price[x],price[z])+.7*a:
                                emit("Inverse Head and Shoulders" if side==1 else "Head and Shoulders",side,[x,u,y,v,z],w)
    return pd.DataFrame(results,columns=["pattern","side","detected_at","window","start","end","duration_bars","swing_indices","swing_timestamps"])

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("csv",help="Chronological closed candles: timestamp (Unix seconds), high, low, close")
    p.add_argument("--output",default="pattern_geometry_results.csv")
    args=p.parse_args()
    result=scan_geometry(pd.read_csv(args.csv),progress=lambda n,total: print(f"{n}/{total}",flush=True))
    result.to_csv(args.output,index=False)
    print(result.groupby("pattern").size().to_string())
