import numpy as np

def annotate(q):
    t=q.trend
    directions=['bullish','bearish']
    directed=t.isin(directions)
    opposite=directed & q.minor_trend.isin(directions) & t.ne(q.minor_trend)
    intact=((t=='bullish') & (q.close>=q.protected_level)) | ((t=='bearish') & (q.close<=q.protected_level))
    conflict=q.conflict172
    broken=directed & q.protected_level.notna() & q.close.notna() & ~intact
    state=np.select([broken,conflict & opposite & intact,conflict,opposite & intact,opposite],
        ['guard_breach_review','pullback_candidate','unresolved_structure','countertrend_minor','guard_unknown'],default='no_detected_opposition')
    return q.assign(assessment175=state,context_direction175=t.where(directed & ~broken & (~conflict | (opposite & intact)),'undetermined'))
