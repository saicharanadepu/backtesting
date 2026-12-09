"""Fixed 2021 candidates evaluated on later periods; not rolling retraining."""
import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries
from local_geometry_optimization import confirmation_features,filter_confirmations
from local_geometry_validation import metrics

KEYS=["pattern","method","side","buffer_atr","nearest","rr","max_risk_atr","volume_threshold","momentum","body_atr"]

def evaluate(frame,found,candidates,start,end):
    frame=frame[frame.timestamp<end].reset_index(drop=True)
    found=found[(found.detected_at>=start)&(found.detected_at<end)]
    features=confirmation_features(frame)
    rows=[]; ledgers=[]
    for (buffer,nearest,rr),configs in candidates.groupby(["buffer_atr","nearest","rr"]):
        trades=simulate_entries(frame,found,buffer=float(buffer),nearest=bool(nearest),rr=float(rr))
        trades=trades[(trades.signal_at>=start)&(trades.exit_at<end)]
        for cfg in configs.to_dict("records"):
            g=trades[(trades.pattern==cfg["pattern"])&(trades.method==cfg["method"])&(trades.side==cfg["side"])&(trades.risk_atr<=cfg["max_risk_atr"])]
            g=filter_confirmations(g,features,cfg["volume_threshold"],cfg["momentum"],cfg["body_atr"])
            m=metrics(g)
            status="INSUFFICIENT" if m["closed"]<100 else "PASS" if m["net_r"]>0 and m["profit_factor"]>=1.2 else "FAIL"
            row=dict({k:cfg[k] for k in KEYS},candidate_id=cfg["candidate_id"],**m,status=status)
            rows.append(row)
            ledgers.append(g.assign(candidate_id=cfg["candidate_id"]))
    return pd.DataFrame(rows),pd.concat(ledgers,ignore_index=True) if ledgers else pd.DataFrame()

def capital_simulation(trades,capital=100.,risk_fraction=.01):
    # Unleveraged notional cap, one position at a time, no reinvestment before exit.
    balance=float(capital); last_exit=-1; rows=[]
    if trades.empty: return pd.DataFrame()
    for x in trades.sort_values(["entry_at","candidate_id","exit_at"]).to_dict("records"):
        if x["entry_at"]<=last_exit or balance<=0: continue
        if x["status"]=="CENSORED":
            # An open position occupies capital until the evaluation boundary.
            break
        if not np.isfinite(x["net_r"]): continue
        distance=abs(x["entry"]-x["sl"])
        if distance<=0 or x["entry"]<=0: continue
        risk=min(balance*risk_fraction,balance*distance/x["entry"])
        pnl=risk*x["net_r"]
        balance+=pnl; last_exit=x["exit_at"]
        rows.append(dict(candidate_id=x["candidate_id"],entry_at=x["entry_at"],exit_at=last_exit,risk_usd=risk,pnl_usd=pnl,balance=balance))
    return pd.DataFrame(rows)
