"""Reusable causal range and sweep confirmations."""
import numpy as np
import pandas as pd

class PatternConfirmations:
    def __init__(self, high, low, close, atr, lookback=20):
        self.high,self.low,self.close,self.atr=high,low,close,atr
        self.prior_low=pd.Series(low).shift(1).rolling(lookback).min().to_numpy()
        self.prior_high=pd.Series(high).shift(1).rolling(lookback).max().to_numpy()
    def sweep(self,i,side,depth=.1,age=5):
        for k in range(max(0,i-age),i+1):
            level=self.prior_low[k] if side==1 else self.prior_high[k]
            extreme=self.low[k] if side==1 else self.high[k]
            if np.isfinite(level) and np.isfinite(self.atr[k]) and self.atr[k]>0 and side*(level-extreme)>=depth*self.atr[k] and side*(self.close[k]-level)>0:
                return True
        return False
    def breakout(self,i,side,buffer=0.):
        level=self.prior_high[i] if side==1 else self.prior_low[i]
        return bool(np.isfinite(level) and side*(self.close[i]-level)>buffer*self.atr[i])
