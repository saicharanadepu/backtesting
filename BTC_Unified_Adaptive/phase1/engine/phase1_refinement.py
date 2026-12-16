"""Causal structural leg and break linkage research; no baseline promotion."""
import io,json
import pandas as pd
import numpy as np
ROLES=('entry','setup','direction','context')
def refine(extra):
    x=pd.read_csv(io.StringIO(extra['hierarchy_swings.csv'])); b=pd.read_csv(io.StringIO(extra['structural_breaks.csv'])); s=pd.read_csv(io.StringIO(extra['hierarchy_states.csv']))
    for f in (x,b,s): f['confirmed_at']=pd.to_datetime(f.confirmed_at,utc=True)
    x['pivot_close']=pd.to_datetime(x.pivot_close,utc=True)
    # Link cross-scale records, preserve all original observations.
    keys=['role','confirmed_at','side','level','pivot_close']; b['event_group']=b.groupby(keys,dropna=False,sort=False).ngroup(); b['linked_scales']=b.groupby('event_group').scale.transform('nunique')
    legs=[]; mappings=[]; states=[]
    for role in ROLES:
        e=x[(x.role==role)&(x.scale=='external')].sort_values(['confirmed_at','pivot_close','side']); prev=None
        for row in e.itertuples():
            if prev is not None and row.side!=prev.side:
                legs.append(dict(role=role,leg_id=f'{role}:{len(legs)}',start_pivot=prev.pivot_close,end_pivot=row.pivot_close,available_at=row.confirmed_at,start_price=prev.price,end_price=row.price,direction='UP' if row.side=='high' else 'DOWN'))
            prev=row
        q=s[s.role==role].sort_values('confirmed_at').copy(); d=q.external_direction; internal=q.internal_direction
        # A protected level is a candidate until independent structural validation.
        q['protected_low_candidate']=q.external_low.where(d.eq('UP')); q['protected_high_candidate']=q.external_high.where(d.eq('DOWN'))
        q['refined_state']=np.select([q.state.eq('INSUFFICIENT'),q.state.eq('RANGE_CANDIDATE'),d.eq('UNKNOWN'),internal.eq('UNKNOWN'),internal.ne(d),d.ne(d.shift())],['INSUFFICIENT','RANGE_CANDIDATE','UNCERTAIN','UNCERTAIN','PULLBACK_CANDIDATE','EXTERNAL_DIRECTION_CHANGE'],default=d)
        states.append(q)
    l=pd.DataFrame(legs,columns=['role','leg_id','start_pivot','end_pivot','available_at','start_price','end_price','direction'])
    for i,role in enumerate(ROLES[:-1]):
        q=x[x.role==role].sort_values('confirmed_at').copy(); p=l[l.role==ROLES[i+1]].sort_values('available_at').drop_duplicates('available_at',keep='last')
        if len(p):
            q=pd.merge_asof(q,p[['leg_id','available_at','start_pivot','end_pivot']],left_on='confirmed_at',right_on='available_at',direction='backward'); q['association']='NO_CONFIRMED_LEG'; known=q.available_at.notna(); q.loc[known,'association']='LAST_COMPLETED_LEG'; q.loc[known & q.pivot_close.between(q.start_pivot,q.end_pivot),'association']='WITHIN_CONFIRMED_LEG'; assert (q.loc[known,'available_at']<=q.loc[known,'confirmed_at']).all()
        else: q['association']='NO_CONFIRMED_LEG'
        mappings.append(q)
    return {'refined_legs.csv':l.to_csv(index=False),'refined_leg_associations.csv':pd.concat(mappings,ignore_index=True).to_csv(index=False),'refined_break_links.csv':b.to_csv(index=False),'refined_states.csv':pd.concat(states,ignore_index=True).to_csv(index=False),'refinement_status.json':json.dumps({'status':'EXPLORATORY','phase2_allowed':False,'legs':len(l),'break_records':len(b),'break_groups':int(b.event_group.nunique()),'limitations':'Completed legs from in-window confirmed opposite external pivots only; no warmup legs. Last completed leg is not necessarily containing leg. Protected levels and pullback/range labels are candidates, not validated. Independent labels pending.'},indent=2)}
