"""Causal optional confirmations for BTC research signals.
Timestamp convention: UTC epoch seconds at candle OPEN.
HTF frames must be complete, independently aggregated candles.
"""
import pandas as pd
import numpy as np

def filter_signals(candles, candidates, *, rsi=False, liquidity=False,
                   htf_frames=(), entry_seconds=60, liquidity_age=3):
    d=candles.reset_index(drop=True)
    if entry_seconds<=0 or liquidity_age<0: raise ValueError("Invalid settings")
    t=pd.to_numeric(d.timestamp,errors="raise")
    if not t.diff().dropna().eq(entry_seconds).all(): raise ValueError("Incomplete entry candles")
    c=d.close.astype(float); h=d.high.astype(float); l=d.low.astype(float)
    delta=c.diff()
    gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    oscillator=100-100/(1+gain/loss)
    oscillator=oscillator.mask((gain==0)&(loss==0),50)
    low=l.shift().rolling(20).min(); high=h.shift().rolling(20).max()
    sweep_buy=((l<low)&(c>low)).rolling(liquidity_age+1).max()
    sweep_sell=((h>high)&(c<high)).rolling(liquidity_age+1).max()
    prepared=[]
    for seconds,frame in htf_frames:
        if seconds<=entry_seconds: raise ValueError("HTF must exceed entry timeframe")
        f=frame.reset_index(drop=True)
        ts=pd.to_numeric(f.timestamp,errors="raise")
        if not ts.diff().dropna().eq(seconds).all(): raise ValueError("Incomplete HTF candles")
        close=f.close.astype(float)
        ema=close.ewm(span=20,adjust=False,min_periods=20).mean()
        bias=np.where((close>ema)&(ema>ema.shift()),1,np.where((close<ema)&(ema<ema.shift()),-1,0))
        prepared.append((ts.to_numpy()+seconds,bias))
    keep=[]
    for s in candidates.itertuples():
        i=int(s.index)
        if not 0<=i<len(d) or s.side not in ("BUY","SELL"): raise ValueError("Invalid signal")
        side=1 if s.side=="BUY" else -1
        if rsi and not (oscillator.iloc[i]>50 if side==1 else oscillator.iloc[i]<50): continue
        if liquidity and not ((sweep_buy if side==1 else sweep_sell).iloc[i]==1): continue
        close_time=t.iloc[i]+entry_seconds
        aligned=True
        for times,bias in prepared:
            j=np.searchsorted(times,close_time,side="right")-1
            if j<0 or bias[j]!=side: aligned=False; break
        if aligned: keep.append(i)
    return candidates[candidates["index"].isin(keep)].copy()

def confirmation_variants():
    from itertools import product
    return [dict(rsi=r,liquidity=l,htf=h) for r,l,h in product((False,True),repeat=3)]
