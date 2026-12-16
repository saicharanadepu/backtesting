"""Phase 1.9: causal open-leg anchors and retrospective containment kept separate."""
import pandas as pd
import numpy as np
import json
from phase1_hierarchy import compute, ROLES

def build(frames, report):
    start=pd.Timestamp(report['start'],unit='s',tz='UTC'); end=pd.Timestamp(report['end_exclusive'],unit='s',tz='UTC')
    computed={k:compute(frames[k]) for k in ROLES}; legs={}; anchors={}; states=[]; mappings=[]
    for role,(x,b,s) in computed.items():
        e=x[x.scale.eq('external')].sort_values(['confirmed_at','pivot_close']); anchors[role]=e.drop_duplicates('confirmed_at',keep='last'); rows=[]; prev=None
        for p in e.itertuples():
            if prev is not None and prev.side!=p.side and prev.pivot_close<p.pivot_close:
                rows.append((role,prev.pivot_close,p.pivot_close,p.confirmed_at,prev.price,p.price,'UP' if p.side=='high' else 'DOWN'))
            prev=p
        legs[role]=pd.DataFrame(rows,columns=['role','start_pivot','end_pivot','available_at','start_price','end_price','direction'])
        f=frames[role]; q=s.copy(); d=q.external_direction; i=q.internal_direction; prior=d.shift(); changed=d.isin(['UP','DOWN']) & prior.isin(['UP','DOWN']) & d.ne(prior)
        q['trend_state']=np.select([changed,q.state.eq('INSUFFICIENT'),d.eq('UNKNOWN'),q.state.eq('RANGE_CANDIDATE'),i.eq('UNKNOWN'),i.ne(d)],['EXTERNAL_REVERSAL_CANDIDATE','INSUFFICIENT','UNCERTAIN','RANGE_CANDIDATE','UNCERTAIN','PULLBACK_CANDIDATE'],default=d+'_ALIGNED')
        q['protected_low_prior']=q.external_low.shift().where(prior.eq('UP')); q['protected_high_prior']=q.external_high.shift().where(prior.eq('DOWN'))
        q['protected_candidate_broken']=(f.close<q.protected_low_prior)|(f.close>q.protected_high_prior)
        tr=pd.concat([f.high-f.low,(f.high-f.close.shift()).abs(),(f.low-f.close.shift()).abs()],axis=1).max(axis=1); q['body_atr']= (f.close-f.open).abs()/tr.rolling(14).mean().shift().replace(0,np.nan)
        q['pullback_bars']=q.trend_state.eq('PULLBACK_CANDIDATE').groupby(q.trend_state.ne(q.trend_state.shift()).cumsum()).cumsum(); states.append(q.loc[(q.index>start)&(q.index<=end)].assign(role=role).reset_index())
    for role,parent in zip(ROLES,ROLES[1:]):
        x=computed[role][0]; x=x.loc[x.confirmed_at.gt(start)&x.confirmed_at.le(end)].copy(); a=anchors[parent][['confirmed_at','pivot_close','side','price']].rename(columns={'confirmed_at':'anchor_available','pivot_close':'anchor_pivot','side':'anchor_side','price':'anchor_price'}); x=pd.merge_asof(x.sort_values('confirmed_at'),a.sort_values('anchor_available'),left_on='confirmed_at',right_on='anchor_available',direction='backward'); x['parent_role']=parent; x['role']=role; x['active_anchor_status']=np.where(x.anchor_available.isna(),'UNKNOWN',np.where(x.pivot_close>=x.anchor_pivot,'PROVISIONAL_OPEN_LEG','PIVOT_PRECEDES_ANCHOR')); assert (x.anchor_available.dropna()<=x.loc[x.anchor_available.notna(),'confirmed_at']).all()
        l=legs[parent].sort_values('start_pivot').drop_duplicates('start_pivot',keep='last'); x=pd.merge_asof(x.sort_values('pivot_close'),l.drop(columns='role'),left_on='pivot_close',right_on='start_pivot',direction='backward'); inside=x.pivot_close.le(x.end_pivot); x['retrospective_containment']=inside; x['containing_leg_known_at_signal']=inside & x.available_at.le(x.confirmed_at); mappings.append(x)
    m=pd.concat(mappings,ignore_index=True); st=pd.concat(states,ignore_index=True); l=pd.concat(legs.values(),ignore_index=True)
    return {'trend_legs.csv':l.to_csv(index=False),'trend_leg_mapping.csv':m.to_csv(index=False),'trend_states.csv':st.to_csv(index=False),'trend_status.json':json.dumps({'status':'EXPLORATORY','phase2_allowed':False,'mapped':len(m),'retrospective_containment':int(m.retrospective_containment.sum()),'known_at_signal':int(m.containing_leg_known_at_signal.sum()),'limitations':'Open anchor is provisional, retrospective columns must never drive signals. Protected levels and reversal candidates are heuristic. Strong/weak, pullback depth, false break diagnostics and independent accuracy pending.'},indent=2)}
