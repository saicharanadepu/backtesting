"""V007: use only closed-candle VWAP and relative-volume evidence."""
import math
from upgrade_qualification import qualifies

def vwap_ok(side, close, vwap, current_session):
    return bool(side in (1,-1) and current_session and math.isfinite(close) and math.isfinite(vwap) and vwap>0 and side*(close-vwap)>0)

def rvol_ok(rvol, minimum=1.2):
    return math.isfinite(rvol) and rvol>=minimum

def volume_gate(mode, structure,momentum,vwap,rvol):
    if mode=='vwap': return bool(vwap)
    if mode=='rvol': return bool(rvol)
    if mode=='vwap_momentum': return bool(vwap and momentum)
    if mode=='rvol_momentum': return bool(rvol and momentum)
    if mode=='all_volume_momentum': return bool(vwap and rvol and momentum)
    return qualifies(mode,structure,momentum)
