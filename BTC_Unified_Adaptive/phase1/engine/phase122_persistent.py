"""Experimental persistent Dow state, using only confirmed pivots and closed bars."""
import pandas as pd
import numpy as np

def persistent(b, classical):
    state='insufficient'; protected=np.nan; since=None; rows=[]
    for r,close in zip(classical.itertuples(index=False),b.close):
        old=state; reason='hold'; warning=False
        if state=='bullish' and close<protected:
            state='transitional'; protected=np.nan; reason='protected_low_break'
        elif state=='bearish' and close>protected:
            state='transitional'; protected=np.nan; reason='protected_high_break'
        elif state=='bullish':
            if r.trend=='bullish' and r.last_low>protected and close>=r.last_low: protected=r.last_low
            warning=r.trend!='bullish'; reason='internal_pullback' if warning else 'continuation'
        elif state=='bearish':
            if r.trend=='bearish' and r.last_high<protected and close<=r.last_high: protected=r.last_high
            warning=r.trend!='bearish'; reason='internal_pullback' if warning else 'continuation'
        elif r.trend=='bullish' and close>=r.last_low:
            state='bullish'; protected=r.last_low; reason='confirmed_bullish_structure'
        elif r.trend=='bearish' and close<=r.last_high:
            state='bearish'; protected=r.last_high; reason='confirmed_bearish_structure'
        else:
            state=r.trend if r.trend in ('insufficient','sideways') else 'transitional'; reason='unresolved_structure'
        if state!=old or since is None: since=r.time
        rows.append((state,protected,warning,reason,since))
    x=classical.copy(); x['classical_trend']=x.trend
    x[['trend','protected_level','warning','reason','state_since']]=pd.DataFrame(rows,index=x.index)
    return x
