"""V003 watch exit rules. No intrabar stop changes."""
import math

def extends_target(candidate, current, side):
    return math.isfinite(candidate) and side * (candidate - current) > 0

def target_floor(initial, atr, side):
    if not math.isfinite(atr) or atr <= 0:
        return None
    return initial - side * 0.25 * atr
