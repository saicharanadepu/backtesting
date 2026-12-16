"""Causal protected-trend invalidation event, distinct from swing-break SMC/MSS."""
import numpy as np
import pandas as pd

def annotate(q):
    prior=q.trend.shift(); level=q.protected_level.shift()
    up=prior.eq('bearish') & q.close.gt(level)
    down=prior.eq('bullish') & q.close.lt(level)
    invalid=q.reason.eq('protected_break') & (up|down)
    legacy=q.major_smc.fillna('').astype(str)
    covered=(up & legacy.str.contains('CHoCH_candidate_up',regex=False)) | (down & legacy.str.contains('CHoCH_candidate_down',regex=False))
    return q.assign(authoritative_choch=np.select([invalid&up,invalid&down],['CHoCH_candidate_up','CHoCH_candidate_down'],default='none'),authoritative_choch_level=level.where(invalid),authoritative_choch_legacy_covered=invalid&covered)

def evidence(q,tf,method):
    a=q.authoritative_choch.ne('none'); legacy=q.authoritative_choch_legacy_covered
    return dict(tf=tf,method=method,protected_breaks=int(q.reason.eq('protected_break').sum()),authoritative_events=int(a.sum()),legacy_covered=int(legacy.sum()),newly_explicit=int((a&~legacy).sum()),unresolved=int((q.reason.eq('protected_break')&~a).sum()))
