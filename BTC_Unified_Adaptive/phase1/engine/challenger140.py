"""Causal confirmation layer over M138. Raw structural states remain auditable."""
import pandas as pd
import numpy as np
from timeframe135 import MONTH
METHOD='C140_confirmation'
BASE='M138_momentum'
DIR={'bullish':1,'bearish':-1}

def confirm(q):
    out=[]
    active=0
    pending=None
    for i,r in enumerate(q.itertuples()):
        d=DIR.get(r.trend,0)
        event='none';delay=np.nan;accepted='none';why='No new confirmation'
        fading=bool(d and d*r.acceleration<0 and d*r.momentum<r.momentum_gate and
                    (d*(r.close-r.open)<0 or d*r.signed_efficiency<0))
        if not d:
            pending=None;active=0
            bias=DIR.get(r.minor_trend,0)
            if r.range_state in ('independent_range_candidate','break_pending'):
                state=r.range_state
            elif bias and bias*r.momentum>r.impulse_gate and bias*r.signed_efficiency>0:
                state='developing_'+r.minor_trend
            else:state=r.trend
            why='Waiting for protected structure'
        else:
            if i==0 and r.lifecycle_event not in ('trend_established','reversal_confirmed','false_reversal'):
                active=d
            if r.lifecycle_event in ('trend_established','reversal_confirmed','false_reversal') or (active!=d and pending is None):
                pending=(i,'reversal' if r.lifecycle_event=='reversal_confirmed' else 'trend',d)
                active=0
            if pending and pending[2]!=d:pending=(i,'trend',d)
            suffix='up' if d>0 else 'down'
            evidence=(r.minor_trend==r.trend or r.major_smc=='BOS_'+suffix or r.minor_smc=='BOS_'+suffix or r.major_mss==suffix)
            pressure=d*r.momentum>r.momentum_gate and d*r.signed_efficiency>0 and d*(r.close-r.open)>0
            if pending:
                state='pending_'+pending[1]+'_'+r.trend
                why='Awaiting aligned structure and directional close'
                if evidence and pressure and not fading and r.range_state not in ('break_pending','trend_pause'):
                    delay=i-pending[0];event=pending[1]+'_accepted';pending=None;active=d
                    why='Directional close, momentum and structure agree'
            if active:
                state=r.trend
                if r.pullback_phase in ('starting','retracement','recovery'):state=r.trend+'_'+r.pullback_phase
                elif fading:state=r.trend+'_exhaustion_warning'
        if r.range_event=='outside_persisted':
            side=1 if r.close>r.upper else -1
            strong=side*r.momentum>r.break_gate and side*r.signed_efficiency>0 and side*(r.close-r.open)>0
            aligned=DIR.get(r.minor_trend,0)==side or side*r.momentum>r.impulse_gate
            accepted=('up' if side>0 else 'down') if strong and aligned else 'filtered'
            why+=' | '+('Exit supported by pressure and structure or impulse' if accepted!='filtered' else 'Exit lacks directional support')
        out.append((state,event,delay,accepted,fading,why))
    from replay_memory import extend
    return extend(q,pd.DataFrame(out,index=q.index,columns=['decision_state','decision_event','decision_delay','exit_filter','pressure_fading','decision_reason']))

def higher(q,tf,method,series):
    if tf==MONTH:return q.assign(higher_context='no higher selection')
    levels=[t for m,t in series if m==method and ((t==MONTH and tf<40320) or (t!=MONTH and t>tf))]
    if not levels:return q.assign(higher_context='no higher selection')
    h=min(levels,key=lambda t:float('inf') if t==MONTH else t)
    x=series[method,h].reindex(q.index,method='ffill')
    valid=x.isin(DIR)&q.trend.isin(DIR)
    return q.assign(higher_tf=str(h),higher_trend=x,higher_context=np.select(
        [x.isna(),valid&q.trend.eq(x),valid],['unavailable','aligned','opposed'],default='mixed'))
