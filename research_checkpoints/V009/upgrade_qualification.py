"""V006: pure, direction-aware, closed-bar qualification for one-hour upgrades."""
import math

def structure_ok(side, trend60, dow60, trend240):
    expected = 'bullish' if side==1 else 'bearish'
    return side in (1,-1) and trend60==expected and dow60==expected and trend240==expected

def momentum_ok(side, close, ema20, close3):
    if side not in (1,-1) or not all(math.isfinite(v) for v in (close,ema20,close3)):
        return False
    return side*(close-ema20)>0 and side*(close-close3)>0

def qualifies(mode, structure, momentum):
    if mode=='none': return True
    if mode=='structure': return bool(structure)
    if mode=='momentum': return bool(momentum)
    if mode=='both': return bool(structure and momentum)
    raise ValueError(f'Unknown qualification mode: {mode}')
