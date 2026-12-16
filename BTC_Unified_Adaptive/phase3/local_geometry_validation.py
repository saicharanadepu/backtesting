"""V13 frozen training registry and independent event-study validation."""
import pandas as pd
import numpy as np
import json
KEYS=["pattern","method","side","stop_version","buffer_atr","max_risk_atr","swing_structure"]
THRESHOLDS=(0,1,1.2,1.5,2)
def metrics(g):
    x=g[g.status!="CENSORED"].dropna(subset=["net_r"])
    gains=x.net_r.clip(lower=0).sum(); losses=-x.net_r.clip(upper=0).sum()
    eq=x.groupby("exit_at").net_r.sum().cumsum()
    return dict(closed=len(x),wins=int((x.net_r>0).sum()),losses=int((x.net_r<0).sum()),win_pct=float(100*(x.net_r>0).mean()) if len(x) else 0.,loss_pct=float(100*(x.net_r<0).mean()) if len(x) else 0.,net_r=float(x.net_r.sum()),profit_factor=float(gains/losses) if losses else (float("inf") if gains else 0.),drawdown_r=float((eq.cummax().clip(lower=0)-eq).max()) if len(eq) else 0.)
def freeze(trades,start,end):
    # timestamps are candle opens in Unix seconds; exclude trades crossing cutoff.
    t=trades[(trades.signal_at>=start)&(trades.exit_at<end)&(trades.rvol.notna())]
    configs=[]
    for key,g in t.groupby(KEYS,dropna=False):
        for threshold in THRESHOLDS:
            m=metrics(g[g.rvol>=threshold])
            if m["closed"]>=100 and m["profit_factor"]>=1.2 and m["net_r"]>0:
                config=dict(zip(KEYS,key))
                if np.isinf(config["max_risk_atr"]): config["max_risk_atr"]="unlimited"
                if np.isinf(m["profit_factor"]): m["profit_factor"]="infinite"
                configs.append(dict(config,volume_threshold=threshold,training=m))
    return dict(schema=13,training_start=int(start),training_end_exclusive=int(end),min_closed=100,min_pf=1.2,configs=configs)
def validate(trades,registry,start,end):
    if registry["schema"]!=13 or start<registry["training_end_exclusive"] or end<=start:
        raise ValueError("Validation must follow the frozen training period")
    t=trades[(trades.signal_at>=start)&(trades.exit_at<end)&trades.rvol.notna()]
    groups=t.groupby(KEYS,dropna=False)
    rows=[]
    for cfg in registry["configs"]:
        key=tuple(float("inf") if k=="max_risk_atr" and cfg[k]=="unlimited" else cfg[k] for k in KEYS)
        try: g=groups.get_group(key)
        except KeyError: g=t.iloc[:0]
        m=metrics(g[g.rvol>=cfg["volume_threshold"]])
        status="INSUFFICIENT" if m["closed"]<100 else "PASS" if m["profit_factor"]>=1.2 and m["net_r"]>0 else "FAIL"
        rows.append(dict({k:cfg[k] for k in KEYS},volume_threshold=cfg["volume_threshold"],**m,status=status))
    return pd.DataFrame(rows)
