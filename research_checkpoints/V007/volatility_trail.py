"""Close-confirmed volatility trailing; no future-bar information."""
import math

def volatility_multiplier(atr, median_atr):
    """Higher relative volatility allows more space, bounded to avoid extremes."""
    if not (math.isfinite(atr) and atr>0 and math.isfinite(median_atr) and median_atr>0):
        return 1.5
    return min(2.25,max(0.75,1.5*atr/median_atr))

def next_trailing_stop(active, best_close, close, atr, side, multiplier):
    """Return a tightened stop or the unchanged stop. Effective next bar."""
    if not (math.isfinite(atr) and atr>0 and math.isfinite(best_close) and math.isfinite(close)):
        return active
    proposed=best_close-side*multiplier*atr
    if side*(proposed-active)>0 and side*(close-proposed)>0:
        return proposed
    return active
