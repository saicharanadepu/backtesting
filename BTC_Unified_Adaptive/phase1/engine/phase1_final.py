"""Phase 1.12 causal diagnostics; retrospective outcomes are separate."""
import io,json
import pandas as pd
import numpy as np

def build(frames, report, extra, reference=None):
    def read(n): return pd.read_csv(io.StringIO(extra[n]))
    roles=list(frames); market=read('market_conditions_v110.csv'); swings=read('hierarchy_swings.csv'); breaks=read('structural_breaks.csv'); legs=read('trend_legs.csv'); mapping=read('trend_leg_mapping.csv')
    for c in ['start_pivot','end_pivot','available_at']: legs[c]=pd.to_datetime(legs[c],utc=True)
    states=[]; outcomes=[]; maps=[]
    for i,(role,f) in enumerate(frames.items()):
        q=market[market.role.eq(role)].copy(); q['confirmed_at']=pd.to_datetime(q.confirmed_at,utc=True); q=q.sort_values('confirmed_at'); t=pd.DatetimeIndex(q.confirmed_at)
        parent=frames[roles[i+1]] if i+1<len(roles) else None
        q['parent_trend']=parent.trend.reindex(t,method='ffill').to_numpy() if parent is not None else 'NO_PARENT'
        q['context_condition']=np.where(q.condition.eq('CONSOLIDATION_CANDIDATE'),np.where(q.parent_trend.isin(['UP','DOWN']),'LOCAL_RANGE_IN_'+q.parent_trend.astype(str),'RANGE_PARENT_UNRESOLVED'),q.condition)
        # Active anchor from confirmed baseline pivot; running extreme resets at confirmation, not historical pivot.
        anchor=None; extreme=None; side=None; rows=[]
        for ts,b in f.iterrows():
            ev=str(b.event); newside='high' if ev in ('H','HH','LH','EH') else 'low' if ev in ('L','HL','LL','EL') else None
            if newside:
                side=newside; anchor=b.last_high if side=='high' else b.last_low; extreme=b.low if side=='high' else b.high
            if side=='high': extreme=min(extreme,b.low)
            elif side=='low': extreme=max(extreme,b.high)
            span=abs(extreme-anchor) if side else 0
            retr=(b.close-extreme)/span if side=='high' and span else (extreme-b.close)/span if side=='low' and span else np.nan
            rows.append((ts,side,anchor,extreme,retr))
        active=pd.DataFrame(rows,columns=['confirmed_at','anchor_side','anchor_price','running_extreme','active_retracement']).set_index('confirmed_at'); q=q.join(active,on='confirmed_at'); states.append(q)
        for b in breaks[breaks.role.eq(role)].itertuples():
            ts=pd.Timestamp(b.confirmed_at); j=f.index.searchsorted(ts); future=f.close.iloc[j+1:j+6]; beyond=future.gt(b.level) if b.side=='high' else future.lt(b.level)
            label='CENSORED' if len(future)<5 else 'SUSTAINED' if beyond.all() else 'RECOVERED_AFTER_RECROSS' if beyond.iloc[-1] else 'ENDED_INSIDE'
            outcomes.append(dict(role=role,confirmed_at=ts,scale=b.scale,event=b.event,side=b.side,level=b.level,outcome=label,outcome_available_at=future.index[-1] if len(future)==5 else pd.NaT))
    for b in mapping.itertuples():
        p=pd.Timestamp(b.pivot_close); l=legs[legs.role.eq(b.parent_role)]; hits=l[l.start_pivot.le(p)&l.end_pivot.ge(p)].sort_values('available_at'); hit=hits.iloc[0] if len(hits) else None
        maps.append(dict(role=b.role,parent_role=b.parent_role,pivot_close=p,confirmed_at=b.confirmed_at,retrospective_status='CONTAINED' if hit is not None else 'GAP_OR_OPEN_LEG',leg_start=hit.start_pivot if hit is not None else None,leg_end=hit.end_pivot if hit is not None else None,leg_available=hit.available_at if hit is not None else None,known_at_signal=bool(hit is not None and hit.available_at<=pd.Timestamp(b.confirmed_at))))
    state=pd.concat(states,ignore_index=True); refs=state[['role','confirmed_at']].copy(); refs['reference_condition']='UNREVIEWED'; score={'reviewed':0,'accuracy':None}
    if reference is not None:
        ref=reference.copy(); ref['confirmed_at']=pd.to_datetime(ref.confirmed_at,utc=True); joined=state.merge(ref,on=['role','confirmed_at'],validate='one_to_one'); reviewed=joined[joined.reference_condition.notna()&joined.reference_condition.ne('UNREVIEWED')]; score={'reviewed':len(reviewed),'accuracy':float(reviewed.condition.eq(reviewed.reference_condition).mean()) if len(reviewed) else None}
    result={k:v.to_csv(index=False) for k,v in {'final_active_states.csv':state,'final_break_outcomes_retrospective.csv':pd.DataFrame(outcomes),'final_containment_retrospective.csv':pd.DataFrame(maps),'final_market_reference.csv':refs}.items()}; result['final_acceptance.json']=json.dumps({'version':'Phase1.12','phase2_allowed':False,'status':'VALIDATION_PENDING','market_score':score,'limitations':['Active anchor uses baseline pivots, not independently validated external legs','Unresolved parent ranges are not confirmed standalone ranges','Retrospective break outcomes are proxies','Full pipeline prefix and independent validation pending']},indent=2); return result
