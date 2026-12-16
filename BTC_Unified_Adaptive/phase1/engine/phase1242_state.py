"""Experimental causal market-state overlay; no trading signals."""
import numpy as np
import pandas as pd

def overlay(x):
    x=x.copy(); x['baseline_condition']=x.condition
    # Separate directional context from compression; use hysteresis.
    enter=(x.efficiency<.20)&((x.range_high-x.range_low)<=4*x.atr)&x.close.between(x.range_low,x.range_high)
    stay=(x.efficiency<.40)&((x.range_high-x.range_low)<=7*x.atr)&x.close.between(x.range_low,x.range_high)
    active=False; streak=0; prior='insufficient'; pending=None; was_pullback=False; rows=[]
    for r,e,k in zip(x.itertuples(),enter,stay):
        streak=streak+1 if e else 0
        active=bool(k) if active else streak>=3
        d=r.direction; internal=r.internal; directional=d in ('bullish','bearish'); condition='unresolved'; event='none'
        if r.invalidation:
            pending=r.previous_direction; event='structural_invalidation'; was_pullback=False
        elif pending is not None and directional and r.classical==d and r.major_break=='BOS':
            event='structural_recovery' if d==pending else 'reversal_candidate_confirmed_structure'; pending=None
        if r.invalidation: condition='structural_invalidation'
        elif pending is not None: condition='transition_pending'
        elif event!='none': condition=event
        elif active: condition='trend_pause' if directional else 'independent_range_candidate'
        elif directional and internal in ('bullish','bearish') and internal!=d: condition='internal_pullback'; was_pullback=True
        elif directional and internal==d:
            condition='pullback_recovery' if was_pullback and prior==d else 'aligned_trend'; was_pullback=False
        elif directional: condition='mixed_internal'
        if directional and prior!=d: was_pullback=False
        if directional: prior=d
        rows.append((condition,event,active,pending or 'none'))
    x[['condition','lifecycle_event','compression_active','pending_prior_direction']]=pd.DataFrame(rows,index=x.index)
    return x
