"""Independent price-action backtest; next-open execution, conservative ambiguous bars."""
import pandas as pd
import numpy as np
from btc_price_action import CONFIGS, signals

def backtest(candles, config, atr_buffer=.25, max_stop_pct=3., rr=2., fee=.0004,
             slippage=.0002, direction="Both", max_bars=100):
    if direction not in ("Both","BUY","SELL") or min(fee,slippage)<0 or max_bars<1:
        raise ValueError("Invalid execution settings")
    d=candles.reset_index(drop=True)
    o,h,l,c=[d[k].astype(float).to_numpy() for k in ("open","high","low","close")]
    sig=signals(d,config,atr_buffer,max_stop_pct,rr)
    trend=pd.Series(c).pct_change(20)
    rows=[]; available=0
    for s in sig.itertuples():
        i=s.index+1
        if i<available or i>=len(d) or direction not in ("Both",s.side): continue
        side=1 if s.side=="BUY" else -1
        entry=o[i]*(1+side*slippage)
        risk=side*(entry-s.stop)
        if not 0<risk<=entry*max_stop_pct/100: continue
        target=entry+side*rr*risk
        if target<=0: continue
        last=min(i+max_bars-1,len(d)-1)
        reason="OPEN"; exit_price=c[last]; j=last
        for j in range(i,last+1):
            stop_hit=l[j]<=s.stop if side==1 else h[j]>=s.stop
            target_hit=h[j]>=target if side==1 else l[j]<=target
            if stop_hit:
                exit_price=min(o[j],s.stop) if side==1 else max(o[j],s.stop)
                reason="SL"; break
            if target_hit:
                exit_price=target; reason="TP"; break
        else:
            if last==i+max_bars-1: reason="TIME"
        exit_price*=1-side*slippage
        pnl=side*(exit_price-entry)-fee*(entry+exit_price)
        t=trend.iloc[s.index]
        regime="UP" if t>.01 else "DOWN" if t<-.01 else "SIDEWAYS"
        rows.append(dict(configuration=config,side=s.side,regime=regime,signal_index=s.index,
                         entry_index=i,exit_index=j,entry=entry,stop=s.stop,target=target,
                         exit=exit_price,status=reason,net_r=pnl/risk))
        available=j+1
    return pd.DataFrame(rows,columns=["configuration","side","regime","signal_index","entry_index","exit_index","entry","stop","target","exit","status","net_r"])

def summarize(trades):
    closed=trades[trades.status!="OPEN"]
    r=closed.net_r
    gains=r[r>0].sum(); losses=-r[r<0].sum()
    equity=np.r_[0.,r.cumsum().to_numpy()]
    dd=np.maximum.accumulate(equity)-equity
    return dict(trades=len(closed),open=len(trades)-len(closed),
                win_rate=float((r>0).mean()*100) if len(r) else None,
                net_r=float(r.sum()),profit_factor=float(gains/losses) if losses else None,
                max_drawdown_r=float(dd.max()))

def run_suite(candles, configs=None, progress=None, **kwargs):
    results=[]; ledgers=[]
    ids=list(CONFIGS if configs is None else configs)
    for n,config in enumerate(ids,1):
        for side in ("BUY","SELL"):
            trades=backtest(candles,config,direction=side,**kwargs)
            ledgers.append(trades)
            results.append(dict(configuration=config,side=side,regime="ALL",**summarize(trades)))
            for regime in ("UP","DOWN","SIDEWAYS"):
                results.append(dict(configuration=config,side=side,regime=regime,
                                    **summarize(trades[trades.regime==regime])))
        if progress: progress(n,len(ids))
    return pd.DataFrame(results),pd.concat(ledgers,ignore_index=True) if ledgers else pd.DataFrame()
