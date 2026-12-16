"""Cancel a pending C140 hypothesis on contrary evidence, without a clock."""
import numpy as np
import pandas as pd
from challenger140 import DIR
METHOD='C141_invalidation'

def invalidate(q):
    rows=[]
    pending=blocked=0
    level=np.nan
    reason=''
    fields=['trend','decision_state','decision_event','decision_delay','decision_reason','lifecycle_event',
            'minor_high_price','minor_low_price','minor_high_origin','minor_low_origin','close','major_mss',
            'minor_mss','minor_smc','minor_trend','momentum','signed_efficiency','acceleration','impulse_gate',
            'move_units','break_units','range_event','upper','lower']
    for r in q[fields].itertuples():
        d=DIR.get(r.trend,0)
        state,event,delay,why=r.decision_state,r.decision_event,r.decision_delay,r.decision_reason
        action='none'
        if not d or d!=(pending or blocked) or r.lifecycle_event in ('trend_established','reversal_confirmed','false_reversal'):
            if pending:action='structure_reset'
            pending=blocked=0
            level=np.nan
            reason=''
        if pending:
            opposite='down' if d>0 else 'up'
            impulse=d*r.momentum < -r.impulse_gate and d*r.move_units < -r.break_units
            weakening=d*r.acceleration<0 and d*r.signed_efficiency<0
            if r.major_mss==opposite or (r.minor_mss==opposite and weakening):
                reason='opposing shift'
            elif r.range_event=='outside_persisted' and (r.close<r.lower if d>0 else r.close>r.upper):
                reason='opposing range exit'
            elif d*(r.close-level)<0 and impulse:
                reason='fresh pivot lost with displacement'
            elif impulse and weakening and (r.minor_smc=='BOS_'+opposite or DIR.get(r.minor_trend,0)==-d):
                reason='opposing momentum and internal structure'
            if reason:
                action='invalidated'
                pending=0
                blocked=d
            else:
                pivot,origin=(r.minor_low_price,r.minor_low_origin) if d>0 else (r.minor_high_price,r.minor_high_origin)
                if pd.notna(pivot) and pd.notna(origin) and pd.Timestamp(origin)>=opened:
                    level=pivot
                if event!='none':pending=0
        if blocked:
            if event!='none':action='suppressed'
            state='invalidated_'+r.trend
            event='none';delay=np.nan;why='Cancelled · '+reason
        elif not pending and state.startswith('pending_'):
            pending=d;opened=r.Index
        rows.append((state,event,delay,why,action,reason,level))
    result=q.copy()
    result['c140_event']=q.decision_event
    result['c140_delay']=q.decision_delay
    cols=['decision_state','decision_event','decision_delay','decision_reason','candidate_action','invalidated_by','fresh_level']
    result[cols]=pd.DataFrame(rows,index=q.index,columns=cols)
    return result
