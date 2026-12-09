"""Independent event study. Overlapping trades are not a portfolio."""
import numpy as np
import pandas as pd

def simulate_entries(candles, formations, fee=.001, slippage=.0005, rr=2., horizon=80, buffer=.25, max_risk=float('inf'), nearest=False):
    t=candles.timestamp.to_numpy()
    o,h,l,c=(candles[x].to_numpy(float) for x in ("open","high","low","close"))
    prev=np.r_[c[:1],c[:-1]]
    atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14).mean().to_numpy()
    rows=[]
    for f in formations.to_dict("records"):
        events=[("Early",f["detected_at"],f["side"]),("Breakout",f["breakout_at"],f["breakout_side"]),
                ("Strong Breakout",f["breakout_at"] if f["breakout_strength"]=="strong" else None,f["breakout_side"]),
                ("Retest",f["retest_at"],f["breakout_side"]),("Strong Retest",f["strong_retest_at"],f["breakout_side"])]
        for method,ts,side in events:
            if pd.isna(ts) or pd.isna(side) or side not in (-1,1): continue
            side=int(side); i=int(np.searchsorted(t,ts))
            if i>=len(t) or t[i]!=ts or i+1>=len(t): continue
            start=min(f["swing_indices"])
            if start>i or not np.isfinite(atr[i]) or atr[i]<=0: continue
            # Structural invalidation uses only candles known at signal close.
            if method in ("Retest","Strong Retest"):
                b=int(np.searchsorted(t,f["breakout_at"]))
                start=max(start,b)
            if nearest:
                series=l if side==1 else -h
                pivots=[j for j in range(max(start,2),i-1) if series[j]<min(series[j-2:j]) and series[j]<min(series[j+1:j+3])]
                if pivots: start=pivots[-1]
            stop=float(min(l[start:i+1])-buffer*atr[i] if side==1 else max(h[start:i+1])+buffer*atr[i])
            entry=float(o[i+1]*(1+side*slippage))
            risk=side*(entry-stop)
            if risk<=0 or risk/atr[i]>max_risk: continue
            target=entry+side*rr*risk
            end=min(len(t),i+1+horizon)
            status="CENSORED" if end<len(t) or end-i-1<horizon else "TIMEOUT"
            status="TIMEOUT" if end-i-1==horizon else "CENSORED"
            exit_index=end-1; raw_exit=c[exit_index]
            for j in range(i+1,end):
                hit_stop=l[j]<=stop if side==1 else h[j]>=stop
                hit_target=h[j]>=target if side==1 else l[j]<=target
                if hit_stop:
                    status="SL"; exit_index=j; raw_exit=min(o[j],stop) if side==1 else max(o[j],stop); break
                if hit_target:
                    status="TP"; exit_index=j; raw_exit=target; break
            exit_price=float(raw_exit*(1-side*slippage))
            net=(side*(exit_price-entry)-fee*(entry+exit_price))/risk
            rows.append(dict(pattern=f["pattern"],method=method,side=side,signal_at=int(ts),
                formation_start=f["start"],geometry_score=f["geometry_score"],entry_at=int(t[i+1]),
                entry=entry,sl=stop,tp=target,exit_at=int(t[exit_index]),exit_price=exit_price,
                status=status,net_r=net if status!="CENSORED" else np.nan,risk_atr=risk/atr[i]))
    return pd.DataFrame(rows,columns=["pattern","method","side","signal_at","formation_start","geometry_score","entry_at","entry","sl","tp","exit_at","exit_price","status","net_r","risk_atr"])

def summarize_entries(trades):
    rows=[]
    for (pattern,method,side),g in trades.groupby(["pattern","method","side"]):
        resolved=g[g.status.isin(["SL","TP"])]
        closed=g[g.status!="CENSORED"]
        rows.append(dict(pattern=pattern,method=method,side=side,trades=len(g),wins=int((resolved.status=="TP").sum()),
            losses=int((resolved.status=="SL").sum()),timeouts=int((g.status=="TIMEOUT").sum()),
            censored=int((g.status=="CENSORED").sum()),win_rate=100*(resolved.status=="TP").mean() if len(resolved) else np.nan,
            net_r=closed.net_r.sum(),mean_r=closed.net_r.mean()))
    return pd.DataFrame(rows)

def compare_risk(candles, formations):
    results=[]
    for buffer in (.1,.25,.5):
        trades=simulate_entries(candles,formations,buffer=buffer,nearest=True)
        for cap in (2,3,4,6):
            subset=trades[trades.risk_atr<=cap]
            report=summarize_entries(subset)
            if report.empty: continue
            report["buffer_atr"]=buffer
            report["max_risk_atr"]=cap
            results.append(report)
    return pd.concat(results,ignore_index=True) if results else pd.DataFrame()
