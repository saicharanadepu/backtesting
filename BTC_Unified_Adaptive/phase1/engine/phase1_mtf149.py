"""Phase 1: causal, read-only higher-timeframe structural evidence.

Both inputs are indexed by actual COMPLETED candle-close timestamps in UTC.
This module never promotes a higher-timeframe opinion into an authoritative
lower-timeframe decision. Unknown HTF history remains explicitly unavailable.
"""
import pandas as pd
from timeframe135 import MONTH, parse

EVIDENCE = ('trend', 'dow', 'high_label', 'low_label', 'major_high_price',
            'major_high_origin', 'major_low_price', 'major_low_origin',
            'protected_level', 'major_smc', 'major_level', 'major_mss',
            'minor_smc', 'minor_level', 'minor_mss', 'range_state')


def _validate(frame, name):
    if not isinstance(frame.index, pd.DatetimeIndex):
        raise ValueError(f'{name} requires close-timestamp DatetimeIndex')
    if frame.index.tz is None or str(frame.index.tz) != 'UTC':
        raise ValueError(f'{name} requires UTC close timestamps')
    if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError(f'{name} requires sorted unique close timestamps')


def annotate(lower, tf, method, series):
    """Append last-closed HTF structural context; preserve lower decisions.

    series maps (method, timeframe-minutes) to precomputed HTF DataFrames.
    With multiple upper frames, select the nearest available timeframe.
    The caller must supply close-stamped bars; open-stamped bars are invalid
    inputs at the contract boundary and must be normalized before calling.
    """
    _validate(lower, 'lower')
    choices = [(parse(h), v) for (m, h), v in series.items()
               if m == method and tf != MONTH and
               (h == MONTH or (isinstance(h, int) and h > tf))]
    choices.sort(key=lambda x: float('inf') if x[0] == MONTH else x[0])
    if not choices:
        return lower.assign(htf149_status='no higher selection')
    upper_tf, upper = choices[0]
    _validate(upper, 'higher')
    missing = set(EVIDENCE) - set(upper.columns)
    if missing:
        raise ValueError('Higher frame lacks required structural fields: ' + ', '.join(sorted(missing)))
    out = lower.copy(deep=False)
    source_close = pd.Series(upper.index, index=upper.index).reindex(out.index, method='ffill')
    out['htf149_tf'] = str(upper_tf)
    out['htf149_close'] = source_close
    out['htf149_age_minutes'] = (pd.Series(out.index,index=out.index)-source_close).dt.total_seconds()/60
    out['htf149_status'] = source_close.notna().map({True:'available', False:'unavailable'})
    for field in EVIDENCE:
        out['htf149_'+field] = upper[field].reindex(out.index, method='ffill')
    return out
