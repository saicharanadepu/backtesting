"""Causal experimental dimensions. No trade signals."""
import numpy as np
import pandas as pd
from phase1242_state import overlay as old_overlay

def overlay(x):
    x=old_overlay(x); x['v1242_condition']=x.condition
    rows=[]; pending=None; age=0; pull=None
    for r in x.itertuples():
        d=r.direction; directional=d in ('bullish','bearish'); opposing=r.internal in ('bullish','bearish') and r.internal!=d
        event='none'
        if r.invalidation:
            pending=r.previous_direction; age=0; event='invalidation'; pull=None
        elif pending is not None:
            age+=1
            if directional and r.classical==d and 'BOS' in r.major_break.split('|'):
                event='recovery_candidate' if d==pending else 'reversal_candidate'; pending=None
            elif age>=40:
                event='transition_expired_unresolved'; pending=None
        direction=d if directional else ('sideways_candidate' if r.compression_active else 'unknown')
        movement='unresolved'
        if r.compression_active: movement='trend_pause' if directional else 'independent_range_candidate'
        elif directional and opposing: movement='pullback'; pull=d
        elif directional and r.internal==d:
            movement='pullback_recovery' if pull==d else 'aligned_movement'; pull=None
        elif directional: movement='mixed_internal'
        if pull is not None and directional and pull!=d: pull=None
        validity='invalidated' if r.invalidation else 'unresolved_after_break' if pending is not None else 'weakening_candidate' if directional and opposing else 'valid_candidate' if directional else 'unknown'
        lifecycle='pending' if pending is not None else 'inactive'
        strength='unknown' if not directional or pd.isna(r.efficiency) else 'strong_proxy' if r.efficiency>=.55 else 'moderate_proxy' if r.efficiency>=.25 else 'weak_proxy'
        rows.append((direction,movement,validity,lifecycle,event,age if pending is not None else 0,strength))
    cols=['market_direction','movement','structural_validity','lifecycle','event','pending_age','strength']
    x[cols]=pd.DataFrame(rows,index=x.index); x['condition']=x.movement
    return x
