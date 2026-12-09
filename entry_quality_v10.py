"""Causal candle-based entry quality features; liquidity is a price-level proxy."""
import numpy as np
import pandas as pd

FEATURES=("sweep_depth_atr","reclaim_atr","sweep_age","acceleration_atr","stop_atr","liquidity_room_r")

def quality_features(i,side,h,l,c,atr,confirmations,swing,ledger,age):
    d=dict.fromkeys(FEATURES,np.nan)
    for k in range(i,max(-1,i-age-1),-1):
        level=confirmations.prior_low[k] if side==1 else confirmations.prior_high[k]
        extreme=l[k] if side==1 else h[k]
        if np.isfinite(level) and np.isfinite(atr[k]) and atr[k]>0 and side*(level-extreme)>0 and side*(c[k]-level)>0:
            d.update(sweep_depth_atr=side*(level-extreme)/atr[k],reclaim_atr=side*(c[k]-level)/atr[k],sweep_age=i-k)
            if k>=3 and i>k:
                d["acceleration_atr"]=side*((c[i]-c[k])/(i-k)-(c[k]-c[k-3])/3)/atr[i]
            break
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
    if rule=="reclaim": return d["sweep_depth_atr"]>=.1 and d["reclaim_atr"]>=.1
    if rule=="acceleration": return d["acceleration_atr"]>0
    if rule=="risk": return 0<d["stop_atr"]<=4
    if rule=="room": return d["liquidity_room_r"]>=2
    raise ValueError(rule)

def outcome_features(trades):
    if trades.empty: return pd.DataFrame()
    x=trades[trades.net_r.notna() & trades.net_r.ne(0)].copy()
    x["outcome"]=np.where(x.net_r>0,"WIN","LOSS")
    rows=[]
    for keys,g in x.groupby(["pattern","side","selected_method","outcome"]):
        for f in FEATURES:
            v=g[f].dropna()
            rows.append(dict(zip(("pattern","side","method","outcome"),keys),feature=f,count=len(v),median=v.median(),mean=v.mean()))
    return pd.DataFrame(rows)

def decision(candidate,baseline):
    if candidate["net_r"]<=baseline["net_r"]: return "REJECT_UNDERPERFORMING"
    if candidate["closed"]<100: return "INSUFFICIENT_SAMPLE"
    if candidate.get("drawdown_r",float("inf"))>baseline.get("drawdown_r",0): return "REJECT_DRAWDOWN"
    if candidate.get("profit_factor",0)<baseline.get("profit_factor",0): return "REJECT_PROFIT_FACTOR"
    return "HOLDOUT_CANDIDATE"
