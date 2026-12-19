"""Causal normalized ATR regime: closed bars only, trailing prior-day median."""
import math
import pandas as pd
MODES=('low','normal','high','pattern','dual')
def atr_ratio(frame, window):
    prev=frame.close.shift()
    tr=pd.concat([frame.high-frame.low,(frame.high-prev).abs(),(frame.low-prev).abs()],axis=1).max(axis=1)
    nat=tr.rolling(14,min_periods=14).mean()/frame.close.where(frame.close>0)
    return nat/nat.shift(1).rolling(window,min_periods=window).median().where(lambda v:v>0)
def eligible(pattern, mode, r15, r60):
    if not math.isfinite(r15) or r15<=0: return False
    if mode=='low': return r15<0.8
    if mode=='normal': return 0.8<=r15<=1.25
    if mode=='high': return r15>1.25
    if mode not in ('pattern','dual'): raise ValueError(mode)
    is_bottom=pattern=='Double Bottom'
    ok=0.5<=r15<=1.25 if is_bottom else 0.8<=r15<=1.5
    if mode=='pattern': return ok
    return ok and math.isfinite(r60) and (0.5<=r60<=1.25 if is_bottom else 0.8<=r60<=1.5)
def parent_variant(cid,exit):
    if cid=='BEF-L01':
        return 'baseline' if exit=='baseline' else 'watch_ema_stack_momentum'
    return 'regime_nonconflict_'+exit
