import numpy as np
import pandas as pd

def replay(frame,trades,mode,fee=.001,slippage=.0005,horizon=80):
    if mode not in ("breakeven","atr","structure","progressive"): raise ValueError(mode)
    if trades.empty: return trades.copy()
    t=frame.timestamp.to_numpy()
    o,h,l,c=(frame[k].to_numpy(float) for k in ("open","high","low","close"))
    prev=np.r_[c[:1],c[:-1]]
    atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14).mean().to_numpy()
    rows=[]
    for row in trades.to_dict("records"):
        i=int(np.searchsorted(t,row["entry_at"]))
        if i>=len(t) or t[i]!=row["entry_at"]: raise ValueError("Missing entry candle")
        side=int(row["side"]); entry=row["entry"]; initial=row["sl"]; stop=initial; target=row["tp"]
        risk=side*(entry-initial)
        if risk<=0: raise ValueError("Invalid initial risk")
        end=min(len(t),i+horizon); best=0.; adverse=0.; updates=0
        status="TIMEOUT" if end-i==horizon else "CENSORED"
        for j in range(i,end):
            raw=c[j]
            if (l[j]<=stop if side==1 else h[j]>=stop):
                raw=min(o[j],stop) if side==1 else max(o[j],stop)
                status="SL" if stop==initial else "TRAIL"; break
            if (h[j]>=target if side==1 else l[j]<=target):
                raw=target; status="TP"; break
            best=max(best,side*((h[j] if side==1 else l[j])-entry)/risk)
            adverse=max(adverse,-side*((l[j] if side==1 else h[j])-entry)/risk)
            if best<1: continue
            be=entry*(1+side*fee)/(1-side*fee)/(1-side*slippage)
            candidate=be
            if mode=="atr" and np.isfinite(atr[j]):
                candidate=c[j]-side*2*atr[j]
            elif mode=="structure":
                k=j-2
                series=l if side==1 else -h
                if k>=max(i,2) and series[k]<min(series[k-2:k]) and series[k]<min(series[k+1:j+1]):
                    candidate=side*series[k]-side*.25*atr[j]
                else: continue
            elif mode=="progressive":
                candidate=be if best<1.5 else entry+side*.5*risk
            # Only update after the candle closes; never retroactively trigger.
            if np.isfinite(candidate) and side*(candidate-stop)>0 and side*(c[j]-candidate)>0:
                stop=candidate; updates+=1
        price=raw*(1-side*slippage)
        net=(side*(price-entry)-fee*(entry+price))/risk
        row.update(exit_at=int(t[j]),exit_price=price,status=status,net_r=net if status!="CENSORED" else np.nan,final_sl=stop,trail_mode=mode,trail_updates=updates,mfe_completed_bars_r=best,mae_completed_bars_r=adverse)
        rows.append(row)
    return pd.DataFrame(rows)
