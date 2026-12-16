"""Independent event study. Overlapping trades are not a portfolio."""
import numpy as np
import pandas as pd

def simulate_entries(candles, formations, fee=.001, slippage=.0005, rr=2., horizon=80, buffer=.25, max_risk=float('inf'), nearest=False, sweep_stop=False,progress=None,structure_target=False,break_even=False,trail=False,delay=False):
    t=candles.timestamp.to_numpy()
    o,h,l,c=(candles[x].to_numpy(float) for x in ("open","high","low","close"))
    prev=np.r_[c[:1],c[:-1]]
    atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14).mean().to_numpy()
    rows=[]
    context=swing_structure_context(candles) if structure_target else None
    for index,f in enumerate(formations.to_dict("records")):
        if progress and index%25==0: progress(index,len(formations))
        events=[("Early",f["detected_at"],f["side"]),("Breakout",f["breakout_at"],f["breakout_side"]),
                ("Strong Breakout",f["breakout_at"] if f["breakout_strength"]=="strong" else None,f["breakout_side"]),
                ("Retest",f["retest_at"],f["breakout_side"]),("Strong Retest",f["strong_retest_at"],f["breakout_side"])]
        if delay:
            ts=f['breakout_at']; side=f['breakout_side']
            if pd.notna(ts) and side in (-1,1):
                k=int(np.searchsorted(t,ts))+1
                if k<len(t) and side*(c[k]-o[k])>0 and side*(c[k]-c[k-1])>0:
                    events=[('Delayed',t[k],side)]
                else: events=[]
            else: events=[]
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
            if sweep_stop:
                from sweep_structure_research import confirmed_sweep
                sweep=confirmed_sweep(h,l,c,atr,i,side)
                if sweep is not None:
                    stop=float(sweep["extreme"]-side*buffer*atr[i])
            entry=float(o[i+1]*(1+side*slippage))
            risk=side*(entry-stop)
            if risk<=0 or risk/atr[i]>max_risk: continue
            target=entry+side*rr*risk
            if structure_target:
                level=context.iloc[i]['swing_high' if side==1 else 'swing_low']
                if np.isfinite(level) and side*(level-entry)>=risk:
                    target=entry+side*min(rr*risk,side*(level-entry))
            initial_stop=stop
            end=min(len(t),i+1+horizon)
            status="CENSORED" if end<len(t) or end-i-1<horizon else "TIMEOUT"
            status="TIMEOUT" if end-i-1==horizon else "CENSORED"
            exit_index=end-1; raw_exit=c[exit_index]
            for j in range(i+1,end):
                if progress and (j-i)%10000==0: progress(index,len(formations))
                hit_stop=l[j]<=stop if side==1 else h[j]>=stop
                hit_target=h[j]>=target if side==1 else l[j]<=target
                if hit_stop:
                    status="SL"; exit_index=j; raw_exit=min(o[j],stop) if side==1 else max(o[j],stop); break
                if hit_target:
                    status="TP"; exit_index=j; raw_exit=target; break
                favorable=side*((h[j] if side==1 else l[j])-entry)
                if favorable>=risk and (break_even or trail):
                    proposed=entry if break_even else c[j]-side*risk
                    stop=max(stop,proposed) if side==1 else min(stop,proposed)
            exit_price=float(raw_exit*(1-side*slippage))
            net=(side*(exit_price-entry)-fee*(entry+exit_price))/risk
            rows.append(dict(pattern=f["pattern"],method=method,side=side,signal_at=int(ts),
                formation_start=f["start"],geometry_score=f["geometry_score"],entry_at=int(t[i+1]),
                entry=entry,sl=initial_stop,tp=target,exit_at=int(t[exit_index]),exit_price=exit_price,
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

def compare_volume(candles, formations):
    """Signal-candle volume divided by median of preceding 20 closed candles."""
    if "volume" not in candles:
        raise ValueError("Volume comparison requires candle volume")
    volume=pd.to_numeric(candles["volume"],errors="coerce")
    prior=volume.shift(1).rolling(20,min_periods=20).median()
    rvol=(volume/prior.where(prior>0)).replace([np.inf,-np.inf],np.nan)
    lookup=pd.Series(rvol.to_numpy(),index=candles.timestamp)
    reports=[]; details=[]
    settings=[("V8",.25,float("inf"),False)]+[("V9",b,6,True) for b in (.1,.25,.5)]
    for version,buffer,cap,nearest in settings:
        trades=simulate_entries(candles,formations,buffer=buffer,max_risk=cap,nearest=nearest)
        trades["rvol"]=trades.signal_at.map(lookup)
        trades["stop_version"]=version
        trades["buffer_atr"]=buffer
        trades["max_risk_atr"]=cap
        details.append(trades)
        for threshold in (0,1,1.2,1.5,2):
            # Use identical volume-eligible universe for matched comparison.
            subset=trades[trades.rvol.notna() & (trades.rvol>=threshold)]
            report=summarize_entries(subset)
            if report.empty: continue
            metrics=[]
            for key,g in subset.groupby(["pattern","method","side"]):
                x=g.dropna(subset=["net_r"]).sort_values("exit_at")
                gains=x.net_r.clip(lower=0).sum()
                losses=-x.net_r.clip(upper=0).sum()
                equity=x.groupby("exit_at").net_r.sum().cumsum()
                dd=(equity.cummax().clip(lower=0)-equity).max() if len(equity) else np.nan
                metrics.append(dict(zip(["pattern","method","side"],key),profit_factor=gains/losses if losses else (np.inf if gains else np.nan),event_drawdown_r=dd))
            report=report.merge(pd.DataFrame(metrics),on=["pattern","method","side"])
            report["stop_version"]=version
            report["buffer_atr"]=buffer
            report["max_risk_atr"]=cap
            report["volume_threshold"]=threshold
            reports.append(report)
    return (pd.concat(reports,ignore_index=True) if reports else pd.DataFrame(),pd.concat(details,ignore_index=True))

def compare_structure(candles, trades):
    """Causal regime diagnostics; no future candles or portfolio assumptions."""
    close=candles.close.astype(float)
    movement=close.diff().abs().rolling(20).sum()
    efficiency=(close-close.shift(20))/movement.where(movement>0)
    regime=pd.Series(np.select([efficiency>=.25,efficiency<=-.25],["UP","DOWN"],default="SIDEWAYS"),index=close.index)
    regime=regime.where(efficiency.notna(),"UNKNOWN")
    lookup=pd.Series(regime.to_numpy(),index=candles.timestamp)
    trades=trades.copy()
    trades["regime"]=trades.signal_at.map(lookup).fillna("UNKNOWN")
    trades["alignment"]=np.select([trades.regime=="UNKNOWN",trades.regime=="SIDEWAYS",((trades.regime=="UP")&(trades.side==1))|((trades.regime=="DOWN")&(trades.side==-1))],["UNKNOWN","RANGE","ALIGNED"],default="COUNTERTREND")
    reports=[]
    for (version,buffer,cap,market),g in trades.groupby(["stop_version","buffer_atr","max_risk_atr","regime"]):
        for threshold in (0,1,1.2,1.5,2):
            subset=g[g.rvol.notna() & (g.rvol>=threshold)]
            report=summarize_entries(subset)
            if report.empty: continue
            report["stop_version"]=version
            report["buffer_atr"]=buffer
            report["max_risk_atr"]=cap
            report["regime"]=market
            report["volume_threshold"]=threshold
            reports.append(report)
    return (pd.concat(reports,ignore_index=True) if reports else pd.DataFrame(),trades)

def swing_structure_context(candles,pivot=3):
    """Confirmed pivots only; BOS/CHoCH are close-crossing proxies."""
    h,l,c=(candles[x].to_numpy(float) for x in ("high","low","close"))
    highs=[]; lows=[]; labels=[]; events=[]; scenarios=[]; high_levels=[]; low_levels=[]
    for i in range(len(c)):
        j=i-pivot
        if j>=pivot:
            if h[j]>max(h[j-pivot:j]) and h[j]>max(h[j+1:i+1]): highs=(highs+[(j,h[j])])[-2:]
            if l[j]<min(l[j-pivot:j]) and l[j]<min(l[j+1:i+1]): lows=(lows+[(j,l[j])])[-2:]
        state="UNKNOWN"
        if len(highs)==len(lows)==2:
            hh=highs[-1][1]>highs[-2][1]; hl=lows[-1][1]>lows[-2][1]
            lh=highs[-1][1]<highs[-2][1]; ll=lows[-1][1]<lows[-2][1]
            state="BULL" if hh and hl else "BEAR" if lh and ll else "MIXED"
        event="NONE"
        prior=labels[-1] if labels else "UNKNOWN"
        if i and highs and c[i]>highs[-1][1]>=c[i-1]:
            event="BULL_CHOCH" if prior=="BEAR" else "BULL_BOS" if prior=="BULL" else "UP_BREAK"
        elif i and lows and c[i]<lows[-1][1]<=c[i-1]:
            event="BEAR_CHOCH" if prior=="BULL" else "BEAR_BOS" if prior=="BEAR" else "DOWN_BREAK"
        scenario=event if event!="NONE" else "BULL_PULLBACK" if state=="BULL" and i and c[i]<c[i-1] else "BEAR_PULLBACK" if state=="BEAR" and i and c[i]>c[i-1] else state
        high_levels.append(highs[-1][1] if highs else np.nan); low_levels.append(lows[-1][1] if lows else np.nan)
        labels.append(state); events.append(event); scenarios.append(scenario)
    lookup=pd.DataFrame({"swing_structure":labels,"structure_event":events,"structure_scenario":scenarios,"swing_high":high_levels,"swing_low":low_levels},index=candles.timestamp.to_numpy())
    return lookup

def advanced_structure(candles,trades,pivot=3):
    lookup=swing_structure_context(candles,pivot)[["swing_structure","structure_event","structure_scenario"]]
    out=trades.copy()
    for col in lookup: out[col]=out.signal_at.map(lookup[col]).fillna("UNKNOWN")
    reports=[]
    for (version,buffer,cap,regime),g in out.groupby(["stop_version","buffer_atr","max_risk_atr","swing_structure"]):
        for threshold in (0,1,1.2,1.5,2):
            report=summarize_entries(g[g.rvol.notna() & (g.rvol>=threshold)])
            if report.empty: continue
            report=report.assign(stop_version=version,buffer_atr=buffer,max_risk_atr=cap,swing_structure=regime,volume_threshold=threshold)
            reports.append(report)
    return (pd.concat(reports,ignore_index=True) if reports else pd.DataFrame(),out)
