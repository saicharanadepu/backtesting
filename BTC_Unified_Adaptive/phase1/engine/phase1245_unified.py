"""Causal structural arbitration. Experimental; no trading signals."""
import pandas as pd
import numpy as np

DIRECTIONS = ('bullish', 'bearish')

def unify(x, events, mss):
    x = x.copy()
    groups = {t: list(g.itertuples()) for t,g in events[events['mode'].eq('close')].groupby('time')}
    confirmations = {}
    for r in mss[mss['mode'].eq('close') & mss.mss_bos_time.notna()].itertuples():
        confirmations.setdefault(r.mss_bos_time, []).append(r)
    state = 'insufficient'; protected = np.nan; pending = None; pull = False; rows = []
    for r in x.itertuples():
        t = r.Index; old = state; old_level = protected; event = 'none'; broken = False
        ev = groups.get(t, [])
        if state in DIRECTIONS:
            broken = (r.close < protected if state == 'bullish' else r.close > protected)
            if broken:
                pending = (state, protected, t); state = 'transitional'; protected = np.nan; pull = False; event = 'invalidation'
        if pending is not None and not broken:
            prior, level, origin = pending
            target = 'bearish' if prior == 'bullish' else 'bullish'
            side = 'low' if target == 'bearish' else 'high'
            reclaimed = r.close >= level if prior == 'bullish' else r.close <= level
            fresh = any(a.scale == 'major' and a.side == side and a.pivot_close > origin and a.confirmed_at > origin for a in ev)
            confirmed = any(a.scale == 'major' and a.side == side and a.time >= origin for a in confirmations.get(t, []))
            if reclaimed:
                event = 'failed_break_reclaim'; pending = None; state = 'transitional'
            elif (fresh or confirmed) and r.classical == target and r.direction == target and np.isfinite(r.protected):
                state = target; protected = r.protected; pending = None; event = 'reversal_confirmed'
            elif confirmed:
                event = 'mss_candidate'
        elif pending is None and not broken:
            if state not in DIRECTIONS:
                if r.direction in DIRECTIONS and r.classical == r.direction and np.isfinite(r.protected):
                    state = r.direction; protected = r.protected; event = 'structure_confirmed'
                else: state = r.direction if r.direction not in DIRECTIONS else 'transitional'
            elif r.direction == state and np.isfinite(r.protected):
                protected = max(protected,r.protected) if state == 'bullish' else min(protected,r.protected)
        directional = state in DIRECTIONS
        if event == 'none' and directional:
            side = 'high' if state == 'bullish' else 'low'
            if any(a.scale == 'major' and a.side == side for a in ev): event = 'BOS'
            elif any(a.scale == 'minor' and a.side != side for a in ev): event = 'internal_opposing_break'
        if pending is not None: movement = 'unresolved'; validity = 'invalidated' if broken else 'unresolved_after_break'
        elif not directional: movement = 'independent_range_candidate' if r.compression_active else 'unresolved'; validity = 'unknown'; pull = False
        else:
            validity = 'valid_candidate'
            if r.compression_active: movement = 'trend_pause'
            elif r.internal in DIRECTIONS and r.internal != state: movement = 'pullback'; pull = True
            elif r.internal == state: movement = 'pullback_recovery' if pull else 'aligned_movement'; pull = False
            else: movement = 'mixed_internal'
        rows.append((state,protected,old,old_level,broken,state if directional else 'unknown',movement,validity,'pending' if pending else 'inactive',event))
    cols = ['direction','protected','previous_direction','previous_protected','invalidation','market_direction','movement','structural_validity','lifecycle','event']
    for c in cols: x['raw_'+c] = x[c]
    x[cols] = pd.DataFrame(rows,index=x.index,columns=cols)
    x['condition'] = x.movement
    x['pending_age'] = x.lifecycle.eq('pending').groupby(x.lifecycle.ne(x.lifecycle.shift()).cumsum()).cumcount().where(x.lifecycle.eq('pending'),0)
    x['strength'] = x.strength.where(x.direction.isin(DIRECTIONS),'unknown')
    return x
