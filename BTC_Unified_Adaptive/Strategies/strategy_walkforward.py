"""Offline BTC strategy replay. Input CSV: timestamp (Unix seconds), OHLCV."""
import argparse
import json
import numpy as np
import pandas as pd
from btc_strategy_lab import analyze, NAMES

def replay(d, fee=.001, slip=.0005, warmup=500, long_only=False):
    d=d.sort_values("timestamp").reset_index(drop=True)
    if len(d)<warmup+100 or d.timestamp.duplicated().any():
        raise ValueError("Insufficient or duplicate historical candles")
    if d.timestamp.diff().dropna().nunique()!=1:
        raise ValueError("Historical candle gaps")
    if not np.isfinite(d[["open","high","low","close","volume"]]).all().all():
        raise ValueError("Invalid OHLCV")
    equity={n:10000. for n in NAMES}
    peak=equity.copy(); dd={n:0. for n in NAMES}
    trades={n:[] for n in NAMES}; positions={}
    split=max(warmup,int(len(d)*.7))
    engine=getattr(analyze,"__wrapped__",analyze)
    for i in range(split,len(d)):
        bar=d.iloc[i]
        for n,p in list(positions.items()):
            side,entry,stop,target,qty=p
            hitstop=bar.low<=stop if side==1 else bar.high>=stop
            hittarget=bar.high>=target if side==1 else bar.low<=target
            if hitstop or hittarget or i==len(d)-1:
                exitprice=(min(stop,bar.open) if side==1 else max(stop,bar.open)) if hitstop else target if hittarget else bar.close
                exitprice*=1-side*slip
                pnl=qty*(side*(exitprice-entry)-fee*(entry+exitprice))
                equity[n]+=pnl; trades[n].append(pnl); del positions[n]
        if i<len(d)-1:
            signals=engine(d.iloc[max(0,i-warmup):i].copy())
            for n,r in signals.items():
                if n in positions or not r.get("side") or equity[n]<=0: continue
                if long_only and r["side"] != 1: continue
                side=r["side"]; stop=r.get("stop",np.nan); target=r.get("target",np.nan)
                entry=bar.open*(1+side*slip)
                risk=side*(entry-stop); reward=side*(target-entry)
                if not np.isfinite([risk,reward]).all() or risk<=0 or reward<2*risk: continue
                qty=min(equity[n]*.01/(risk+fee*(entry+stop)+slip*stop),equity[n]/entry)
                positions[n]=(side,entry,stop,target,qty)
                # Same-bar stop/target, pessimistic stop-first convention.
                hitstop=bar.low<=stop if side==1 else bar.high>=stop
                hittarget=bar.high>=target if side==1 else bar.low<=target
                if hitstop or hittarget:
                    exitprice=(stop if hitstop else target)*(1-side*slip)
                    pnl=qty*(side*(exitprice-entry)-fee*(entry+exitprice))
                    equity[n]+=pnl; trades[n].append(pnl); del positions[n]
        for n in NAMES:
            mark=equity[n]
            if n in positions:
                side,entry,stop,target,qty=positions[n]
                mark+=qty*(side*(bar.close-entry)-fee*(entry+bar.close))
            peak[n]=max(peak[n],mark); dd[n]=max(dd[n],1-mark/peak[n])
    rows=[]
    for n,p in trades.items():
        wins=sum(x for x in p if x>0); losses=-sum(x for x in p if x<0)
        rows.append(dict(strategy=n,trades=len(p),net_pnl=equity[n]-10000,final_equity=equity[n],win_rate=sum(x>0 for x in p)/len(p) if p else None,profit_factor=wins/losses if losses else None,max_drawdown=dd[n]))
    return {"holdout_start":int(d.timestamp.iloc[split]),"holdout_end":int(d.timestamp.iloc[-1]),"fee_per_side":fee,"slippage_per_side":slip,"results":rows}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("csv"); p.add_argument("--fee",type=float,default=.001); p.add_argument("--slip",type=float,default=.0005)
    args=p.parse_args()
    print(json.dumps(replay(pd.read_csv(args.csv),args.fee,args.slip),indent=2,allow_nan=False))
