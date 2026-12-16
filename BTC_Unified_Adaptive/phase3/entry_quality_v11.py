"""Causal candle-based entry quality features; liquidity is a price-level proxy."""
import numpy as np
import pandas as pd

FEATURES=("sweep_depth_atr","reclaim_atr","sweep_age","acceleration_atr","stop_atr","liquidity_room_r","reversal_body_atr","directional_close","momentum_3_atr")

def quality_features(i,side,h,l,c,atr,confirmations,swing,ledger,age):
    d=dict.fromkeys(FEATURES,np.nan)
    for k in range(i,max(-1,i-age-1),-1):
        level=confirmations.prior_low[k] if side==1 else confirmations.prior_high[k]
        extreme=l[k] if side==1 else h[k]
        if np.isfinite(level) and np.isfinite(atr[k]) and atr[k]>0 and side*(level-extreme)>0 and side*(c[k]-level)>0:
            d.update(sweep_depth_atr=side*(level-extreme)/atr[k],reclaim_atr=side*(c[k]-level)/atr[k],sweep_age=i-k)
            if k>=3 and i>k:
                d["acceleration_atr"]=side*((c[i]-c[k])/(i-k)-(c[k]-c[k-3])/3)/atr[i]
            if k==i and i>=4:
                d["acceleration_atr"]=side*((c[i]-c[i-1])-(c[i-1]-c[i-4])/3)/atr[i]
            break
    d["sweep_quality"]=bool(np.isfinite(d["sweep_depth_atr"]) and .1<=d["sweep_depth_atr"]<=1.5 and d["reclaim_atr"]>=.15 and d["sweep_age"]<=3)
    if i>=3 and np.isfinite(atr[i]) and atr[i]>0:
        d["reversal_body_atr"]=side*(c[i]-c[i-1])/atr[i]
        span=h[i]-l[i]
        if span>0: d["directional_close"]=(c[i]-l[i])/span if side==1 else (h[i]-c[i])/span
        d["momentum_3_atr"]=side*(c[i]-c[i-3])/atr[i]
    if ledger is not None and not ledger.empty:
        row=ledger.iloc[0]
        risk=side*(row.entry-row.sl)
        d["stop_atr"]=risk/atr[i]
        # Confirmed swing and prior range levels, not actual resting orders.
        levels=[swing.swing_high if side==1 else swing.swing_low,confirmations.prior_high[i] if side==1 else confirmations.prior_low[i]]
        room=[side*(x-row.entry)/risk for x in levels if np.isfinite(x) and risk>0 and side*(x-row.entry)>0]
        if room: d["liquidity_room_r"]=min(room)
    return d

def quality_pass(d,rule):
    if rule=="none": return True
    if rule=="sweep_quality": return bool(d.get("sweep_quality",False))
    if rule in ("sweep_confirmed","structure_shift","displacement_volume","retest_confirmed"): return bool(d.get(rule,False))
    if rule=="strong_close": return d["directional_close"]>=.75
    if rule=="impulse": return d["reversal_body_atr"]>=.5
    if rule=="momentum3": return d["momentum_3_atr"]>=.5
    if rule=="reclaim": return d["sweep_depth_atr"]>=.1 and d["reclaim_atr"]>=.1
    if rule=="acceleration": return d["acceleration_atr"]>0
    if rule=="risk": return 0<d["stop_atr"]<=4
    if rule=="room": return d["liquidity_room_r"]>=2
    if rule=="room_unknown": return not np.isfinite(d["liquidity_room_r"]) or d["liquidity_room_r"]>=2
    raise ValueError(rule)

def outcome_features(trades):
    if trades.empty: return pd.DataFrame()
    x=trades[trades.net_r.notna() & trades.net_r.ne(0)].copy()
    x["outcome"]=np.where(x.net_r>0,"WIN","LOSS")
    rows=[]
    for keys,g in x.groupby(["pattern","side","selected_method","outcome"]):
        for f in FEATURES:
            v=g[f].dropna() if f in g else pd.Series(dtype=float)
            rows.append(dict(zip(("pattern","side","method","outcome"),keys),feature=f,count=len(v),median=v.median(),mean=v.mean()))
    return pd.DataFrame(rows)

def decision(candidate,baseline):
    if np.isclose(candidate["net_r"],baseline["net_r"],rtol=0,atol=1e-9): return "EQUAL_NET_R_RETAIN_BASELINE"
    if candidate["net_r"]<baseline["net_r"]: return "REJECT_UNDERPERFORMING"
    if candidate["closed"]<100: return "INSUFFICIENT_SAMPLE"
    if candidate.get("drawdown_r",float("inf"))>baseline.get("drawdown_r",0): return "REJECT_DRAWDOWN"
    if candidate.get("profit_factor",0)<baseline.get("profit_factor",0): return "REJECT_PROFIT_FACTOR"
    return "HOLDOUT_CANDIDATE"
