"""Experimental external-leg state, causal parent mapping and baseline comparison."""
import json
import numpy as np
import pandas as pd
from phase1_hierarchy import compute


def states(f, hierarchy=None):
    swings, _, _ = compute(f) if hierarchy is None else hierarchy
    ext = swings[swings.scale.eq('external')]
    events = iter(ext.groupby('confirmed_at', sort=True))
    pending = next(events, None)
    anchor = None; extreme = np.nan; levels = {}; broken=set(); direction='UNKNOWN'; protected=None; rows=[]
    for i,(t,b) in enumerate(f.iterrows()):
        event=''; prior=direction
        for side,(price,pivot) in levels.items():
            key=(side,pivot)
            if key in broken: continue
            if (b.close>price if side=='high' else b.close<price):
                broken.add(key); new='UP' if side=='high' else 'DOWN'
                event='INITIAL_BREAK' if prior=='UNKNOWN' else 'BOS' if prior==new else 'CHOCH_CANDIDATE'
                if protected is not None and prior!=new and (b.close<protected if prior=='UP' else b.close>protected): event='PROTECTED_BREAK'
                direction=new; opposite=levels.get('low' if new=='UP' else 'high'); protected=opposite[0] if opposite else None
        while pending is not None and pending[0] < t:
            pending = next(events, None)
        candidates = []
        if pending is not None and pending[0] == t:
            candidates = list(pending[1].itertuples())
            pending = next(events, None)
        for e in candidates: levels[e.side]=(e.price,e.pivot_close)
        # Outside bars are ambiguous: record both levels but do not infer pivot ordering.
        if len(candidates)==1:
            e=candidates[0]
            if anchor is None or e.side!=anchor.side or (e.price>anchor.price if e.side=='high' else e.price<anchor.price):
                anchor=e; window=f.loc[e.pivot_close:t]; extreme=window.low.min() if e.side=='high' else window.high.max()
        if anchor is not None:
            extreme=min(extreme,b.low) if anchor.side=='high' else max(extreme,b.high)
            span=abs(extreme-anchor.price); retr=(b.close-extreme)/span if anchor.side=='high' and span else (extreme-b.close)/span if span else np.nan
        else: retr=np.nan
        rows.append(dict(anchor_pivot=anchor.pivot_close if anchor else pd.NaT,anchor_available=anchor.confirmed_at if anchor else pd.NaT,anchor_side=anchor.side if anchor else 'UNKNOWN',anchor_price=anchor.price if anchor else np.nan,running_extreme=extreme,retracement=retr,external_direction=direction,protected_candidate=protected if protected is not None else np.nan,break_event=event,ambiguous_pivot=len(candidates)>1))
    return pd.DataFrame(rows,index=f.index)


def build(frames,report,extra):
    start=pd.Timestamp(report['start'],unit='s',tz='UTC'); end=pd.Timestamp(report['end_exclusive'],unit='s',tz='UTC'); computed={k:states(f) for k,f in frames.items()}; out=[]; checks=[]; mappings=[]
    for role,f in frames.items():
        q=computed[role]
        for cut in (len(f)//3,2*len(f)//3):
            if cut: pd.testing.assert_frame_equal(q.iloc[:cut],states(f.iloc[:cut]),check_dtype=False)
        q=q.copy(); q['baseline_direction']=f.trend; q['role']=role; q['direction_agreement']=q.external_direction.eq(q.baseline_direction); out.append(q.loc[(q.index>start)&(q.index<=end)].reset_index(names='confirmed_at')); checks.append({'role':role,'prefix':'PASS'})
    for child,parent in zip(list(frames),list(frames)[1:]):
        x=compute(frames[child])[0]; x=x[(x.confirmed_at>start)&(x.confirmed_at<=end)].copy(); p=computed[parent].reset_index(names='parent_close'); p=p[['parent_close','anchor_pivot','anchor_available','anchor_side','anchor_price','running_extreme']]; x=pd.merge_asof(x.sort_values('confirmed_at'),p,left_on='confirmed_at',right_on='parent_close',direction='backward'); x['role']=child; x['parent_role']=parent; x['containment']=np.select([x.anchor_pivot.isna(),x.pivot_close.lt(x.anchor_pivot)],['UNKNOWN','PRECEDES_ACTIVE_ANCHOR'],default='PROVISIONAL_ACTIVE_LEG'); assert (x.parent_close.dropna()<=x.loc[x.parent_close.notna(),'confirmed_at']).all(); mappings.append(x)
    d=pd.concat(out,ignore_index=True); ref=d[['role','confirmed_at']].copy(); ref['expected_direction']=''; ref['expected_anchor_side']=''; ref['notes']=''; summary=d.groupby('role').agg(bars=('role','size'),baseline_agreement=('direction_agreement','mean'),ambiguous_pivots=('ambiguous_pivot','sum')).reset_index()
    return {'v113_active_states.csv':d.to_csv(index=False),'v113_parent_mapping.csv':pd.concat(mappings,ignore_index=True).to_csv(index=False),'v113_baseline_comparison.csv':summary.to_csv(index=False),'v113_blind_reference.csv':ref.to_csv(index=False),'v113_status.json':json.dumps({'version':'Phase1.13','prefix_checks':checks,'phase2_allowed':False,'independent_accuracy':None,'status':'EXPERIMENTAL','limitations':['External pivots retain existing trailing-extreme heuristic','Protected levels are candidates, not validated','Baseline agreement is not accuracy','Parent containment is provisional, not finalized']},indent=2)}
