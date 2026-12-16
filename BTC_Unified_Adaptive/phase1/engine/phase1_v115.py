"""Experimental persistent structure; never grants trading permission."""
import io,json
import numpy as np
import pandas as pd
from phase1_hierarchy import compute

def states(f):
    swings,_,_=compute(f)
    events={t:list(g.itertuples()) for t,g in swings.groupby('confirmed_at')}
    levels={}; used=set(); trend='UNKNOWN'; protected=None; anchor=None; extreme=np.nan; rows=[]; transition=None
    for t,b in f.iterrows():
        event=''; invalid=False
        if protected is not None and ((trend=='UP' and b.close<protected.price) or (trend=='DOWN' and b.close>protected.price)):
            transition='DOWN' if trend=='UP' else 'UP'; trend='UNCERTAIN'; protected=None; event='PROTECTED_BREAK'
        for side,e in list(levels.items()):
            key=(side,e.pivot_close)
            if key in used or not (b.close>e.price if side=='high' else b.close<e.price): continue
            used.add(key); new='UP' if side=='high' else 'DOWN'; opp=levels.get('low' if new=='UP' else 'high')
            if opp is None or not (opp.price<b.close if new=='UP' else opp.price>b.close): continue
            if event=='PROTECTED_BREAK': continue
            if trend in ('UP','DOWN') and trend!=new: event='COUNTER_BREAK'; continue
            if transition and new!=transition: event='TRANSITION_CONFLICT'; continue
            event='BOS' if trend==new else 'INITIAL_OR_REVERSAL_BREAK'; trend=new; transition=None
            if protected is None or (opp.price>protected.price if new=='UP' else opp.price<protected.price): protected=opp
        candidates=events.get(t,[]); ext=[e for e in candidates if e.scale=='external']
        for e in ext: levels[e.side]=e
        if len(candidates)==1:
            e=candidates[0]
            if anchor is None or e.side!=anchor.side or (e.price>anchor.price if e.side=='high' else e.price<anchor.price):
                anchor=e; w=f.loc[e.pivot_close:t]; extreme=w.low.min() if e.side=='high' else w.high.max()
        raw=np.nan; retr=np.nan; leg='UNKNOWN'; status='NO_ANCHOR'
        if anchor is not None:
            extreme=min(extreme,b.low) if anchor.side=='high' else max(extreme,b.high); span=abs(extreme-anchor.price)
            raw=((b.close-extreme) if anchor.side=='high' else (extreme-b.close))/span if span else np.nan
            invalid=bool(b.close>anchor.price if anchor.side=='high' else b.close<anchor.price)
            status='INVALIDATED' if invalid else 'ACTIVE' if span else 'ZERO_SPAN'
            if not invalid and span: retr=raw; leg='DOWN' if anchor.side=='high' else 'UP'
        condition='TRANSITION' if transition else 'INSUFFICIENT_STRUCTURE' if trend=='UNKNOWN' else 'UNCERTAIN' if trend=='UNCERTAIN' else 'PULLBACK' if leg in ('UP','DOWN') and leg!=trend else 'ALIGNED' if leg==trend else 'NO_ACTIVE_LEG'
        rows.append(dict(market_direction=trend,active_leg_direction=leg,condition=condition,leg_status=status,anchor_pivot=anchor.pivot_close if anchor else pd.NaT,anchor_available=anchor.confirmed_at if anchor else pd.NaT,anchor_price=anchor.price if anchor else np.nan,running_extreme=extreme,raw_retracement=raw,retracement=retr,protected_candidate=protected.price if protected else np.nan,protected_available=protected.confirmed_at if protected else pd.NaT,break_event=event))
        if invalid: anchor=None; extreme=np.nan
    return pd.DataFrame(rows,index=f.index)

def build(frames,report,extra,progress=lambda name:None):
    start=pd.Timestamp(report['start'],unit='s',tz='UTC'); end=pd.Timestamp(report['end_exclusive'],unit='s',tz='UTC'); out=[]; computed={}; warm=[]
    for role,f in frames.items():
        progress('Phase 1.15 '+role+' persistent structure'); q=states(f); computed[role]=q
        for cut in (len(f)//3,2*len(f)//3):
            if cut: pd.testing.assert_frame_equal(q.iloc[:cut],states(f.iloc[:cut]),check_dtype=False)
        assert q.retracement.dropna().between(0,1).all()
        mask=(q.index>start)&(q.index<=end); out.append(q.loc[mask].assign(role=role,baseline_direction=f.trend).reset_index(names='confirmed_at')); warm.append(dict(role=role,warmup_bars=int((f.index<=start).sum()),first_available=str(f.index[0]),initial_state=q.loc[mask].market_direction.iloc[0] if mask.any() else 'NO_DATA'))
    progress('Phase 1.15 comparison and containment'); d=pd.concat(out,ignore_index=True)
    for file,col,version in [('v113_active_states.csv','external_direction','v113'),('v114_states.csv','market_direction','v114')]:
        old=pd.read_csv(io.StringIO(extra[file])); old.confirmed_at=pd.to_datetime(old.confirmed_at,utc=True); d=d.merge(old[['role','confirmed_at',col]].rename(columns={col:version}),on=['role','confirmed_at'],validate='one_to_one',how='left')
    for col in ('baseline_direction','v113','v114'): d[col+'_agreement']=d.market_direction.eq(d[col])
    summary=d.groupby('role').agg(bars=('role','size'),up=('market_direction',lambda x:x.eq('UP').sum()),down=('market_direction',lambda x:x.eq('DOWN').sum()),uncertain=('market_direction',lambda x:x.isin(['UNKNOWN','UNCERTAIN']).sum()),baseline_agreement=('baseline_direction_agreement','mean'),v113_agreement=('v113_agreement','mean'),v114_agreement=('v114_agreement','mean')).reset_index()
    maps=[]
    for child,parent in zip(list(frames),list(frames)[1:]):
        x=d[d.role.eq(child)][['confirmed_at','anchor_pivot','anchor_price']].copy(); p=computed[parent].reset_index(names='parent_close')[['parent_close','anchor_pivot','anchor_price','running_extreme','leg_status']].rename(columns={'anchor_pivot':'parent_anchor','anchor_price':'parent_price'}); x=pd.merge_asof(x.sort_values('confirmed_at'),p,left_on='confirmed_at',right_on='parent_close',direction='backward'); lo=x[['parent_price','running_extreme']].min(axis=1); hi=x[['parent_price','running_extreme']].max(axis=1); x['containment']=np.select([x.parent_anchor.isna()|x.anchor_pivot.isna(),x.leg_status.ne('ACTIVE'),x.anchor_pivot.lt(x.parent_anchor),x.anchor_pivot.gt(x.parent_close),~x.anchor_price.between(lo,hi)],['UNKNOWN','PARENT_NOT_ACTIVE','BEFORE_PARENT','AFTER_PARENT_CLOSE','OUTSIDE_ENVELOPE'],default='PROVISIONAL_CONTAINED'); maps.append(x.assign(role=child,parent_role=parent))
    ref=d[['role','confirmed_at']].copy(); ref['expected_direction']=''; ref['notes']=''
    return {'v115_states.csv':d.to_csv(index=False),'v115_comparison.csv':summary.to_csv(index=False),'v115_warmup.csv':pd.DataFrame(warm).to_csv(index=False),'v115_containment.csv':pd.concat(maps).to_csv(index=False),'v115_blind_reference.csv':ref.to_csv(index=False),'v115_status.json':json.dumps(dict(phase2_allowed=False,independent_accuracy=None,status='EXPERIMENTAL',prefix_checks='PASS',limitations=['External pivot heuristic retained','Existing available warmup reused, not guaranteed sufficient','Containment provisional','Range classification and independent accuracy pending']),indent=2)}
