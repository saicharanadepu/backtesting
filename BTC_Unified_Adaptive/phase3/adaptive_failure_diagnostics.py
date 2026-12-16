import numpy as np
import pandas as pd

def diagnose(ledger,fee=.001):
    if ledger.empty: return ledger.copy(),pd.DataFrame()
    d=ledger.copy()
    risk=(d.entry-d.sl).abs().replace(0,np.nan)
    d["fee_r"]=fee*(d.entry+d.exit_price)/risk
    d["gross_before_fee_r"]=d.side*(d.exit_price-d.entry)/risk
    d["fee_flip"]=(d.gross_before_fee_r>0)&(d.net_r<0)
    d["outcome"]=np.select([d.status=="CENSORED",d.net_r<0,d.net_r>0],["UNRESOLVED","LOSS","WIN"],default="BREAKEVEN")
    d["exit_reason"]=d.status
    d["high_fee_flag"]=d.fee_r>=.25
    d["wide_stop_flag"]=d.risk_atr>4
    d["diagnostic_note"]=np.select([d.outcome=="UNRESOLVED",d.fee_flip,d.status=="SL",d.status=="TIMEOUT"],["Unresolved","Fees changed positive pre-fee result to loss","Structural stop reached","Holding horizon reached"],default="Target or other resolved outcome")
    summary=d.groupby(["pattern","selected_method","side","outcome","exit_reason"],dropna=False).agg(trades=("status","size"),net_r=("net_r",lambda x:x.sum(min_count=1)),mean_fee_r=("fee_r","mean"),fee_flips=("fee_flip","sum"),high_fee_count=("high_fee_flag","sum"),wide_stop_count=("wide_stop_flag","sum")).reset_index()
    return d,summary
