"""Local structure is independent of major direction. Confirmed minor pivots only."""
import numpy as np
def annotate(q):
    def pair(s):
        return s.ffill(),s.dropna().shift().reindex(s.index).ffill()
    h,h0=pair(q.minor_high_price)
    l,l0=pair(q.minor_low_price)
    ready=h0.notna()&l0.notna()&(h>l)&(h0>l0)
    up=(h>h0)&(l>l0)
    down=(h<h0)&(l<l0)
    inside=(h<=h0)&(l>=l0)
    close=q.close
    label=np.select([~ready,close>h,close<l,inside,up,down],
        ['insufficient','upper_break','lower_break','compression_candidate','higher_high_low','lower_high_low'],default='mixed')
    r=q.range_state
    context=np.select([r.eq('break_pending'),r.eq('independent_range_candidate'),r.eq('trend_pause'),q.trend.eq('sideways'),label=='compression_candidate'],
        ['break_pending','range_candidate','trend_pause','sideways','compression_candidate'],default='no_range_evidence')
    return q.assign(local174=label,range174=context)
