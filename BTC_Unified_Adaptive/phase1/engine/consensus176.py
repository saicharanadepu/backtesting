import numpy as np
import pandas as pd

def annotate(q):
    sides=['bullish','bearish']
    both=q.trend.isin(sides)&q.dow.isin(sides)
    agree=both&q.trend.eq(q.dow)
    oppose=both&~agree
    if not oppose.eq(q.conflict172).all():
        raise ValueError('Conflict flag inconsistent with trend and Dow')
    known=np.isfinite(q.protected_level)&np.isfinite(q.close)
    held=known&(((q.trend=='bullish')&(q.close>=q.protected_level))|((q.trend=='bearish')&(q.close<=q.protected_level)))
    minor=q.minor_trend.isin(sides)&q.minor_trend.ne(q.trend)
    status=np.select([agree,oppose],['agree','opposed'],default='not_comparable')
    review=np.select([~both,~known,~held,oppose&minor,oppose,minor],
        ['not_comparable','guard_unknown','guard_breached','pullback_candidate','unresolved','minor_countertrend'],default='aligned')
    return q.assign(comparison176=status,review176=review,
        consensus176=q.trend.where(agree&held,'undetermined'))
def metrics(y,tf):
    st=y.comparison176
    a=int(st.eq('agree').sum()); b=int(st.eq('opposed').sum())
    return dict(minutes=tf,bars=len(y),agree=a,opposed=b,not_comparable=len(y)-a-b,
        directional_agreement_pct=round(100*a/(a+b),4) if a+b else None,
        no_conflict_pct=round(100*(len(y)-b)/len(y),4),
        conflict_episodes=int((st.eq('opposed')&~st.eq('opposed').shift(fill_value=False)).sum()),
        pullback_candidate_bars=int(y.review176.eq('pullback_candidate').sum()))
