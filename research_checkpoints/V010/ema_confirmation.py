"""V008: direction-aware EMA qualification on complete hourly closes."""
import math
from volume_confirmation import volume_gate

def ema_ok(side,close,ema):
    return bool(side in (1,-1) and math.isfinite(close) and math.isfinite(ema) and side*(close-ema)>0)

def aligned_emas(side,close,ema20,ema50,ema200):
    return bool(ema_ok(side,close,ema20) and ema_ok(side,ema20,ema50) and ema_ok(side,ema50,ema200))

def ema_gate(mode,structure,momentum,vwap,rvol,ema20,ema50,ema200,stack):
    if mode=='ema20': return bool(ema20)
    if mode=='ema50': return bool(ema50)
    if mode=='ema200': return bool(ema200)
    if mode=='ema_stack': return bool(stack)
    if mode=='ema_stack_momentum': return bool(stack and momentum)
    return volume_gate(mode,structure,momentum,vwap,rvol)
