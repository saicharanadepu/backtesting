"""V009 experimental Phase 1 gate evaluated on completed higher-timeframe snapshots."""
VALID = {'bullish','bearish','transitional','sideways'}
MODES = ('nonconflict','direction','lifecycle')

def regime_ok(pattern, side, mode, h, q):
    """h/q: 1h/4h snapshots. Missing/stale/warm-up inputs fail closed."""
    if side not in (1,-1) or mode not in MODES:
        raise ValueError('invalid regime gate')
    direction = 'bullish' if side==1 else 'bearish'
    opposite = 'bearish' if side==1 else 'bullish'
    if any(s.get('trend') not in VALID or s.get('dow') not in VALID or s.get('conflict172') not in (False,0) for s in (h,q)):
        return False
    # Avoid explicit higher-timeframe opposition; transitional is not confirmation.
    if any(s.get('trend')==opposite or s.get('dow')==opposite for s in (h,q)):
        return False
    if mode=='nonconflict':
        return True
    if h['trend']!=direction:
        return False
    is_bottom=pattern=='Double Bottom'
    if not is_bottom and q['trend']!=direction:
        return False
    if mode=='direction':
        return True
    if any(s.get('range_state') in ('independent_range_candidate','break_pending') for s in (h,q)):
        return False
    if is_bottom:
        return h.get('movement') in ('bullish_recovery','post_reversal_bullish_recovery','reversal_confirmed','bullish_continuation','bullish_trend')
    return h.get('movement') in (direction+'_pullback',direction+'_recovery','post_reversal_'+direction+'_pullback','post_reversal_'+direction+'_recovery',direction+'_continuation',direction+'_trend','consolidation_in_trend')
