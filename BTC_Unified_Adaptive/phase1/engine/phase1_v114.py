"""Corrective candidate; closed-candle diagnostics only, no trade permissions."""
import io,json
import numpy as np
import pandas as pd
from phase1_hierarchy import compute


def states(f):
    swings,_,_=compute(f)
    events={t:list(g.itertuples()) for t,g in swings[swings.scale.eq('external')].groupby('confirmed_at')}
    levels={}; history={'high':[],'low':[]}; used=set(); anchor=None; extreme=np.nan; trend='UNKNOWN'; protected=None; rows=[]
    for t,b in f.iterrows():
        event=''; invalid=False
        if protected is not None and ((trend=='UP' and b.close<protected) or (trend=='DOWN' and b.close>protected)):
            trend='UNCERTAIN'; protected=None; event='PROTECTED_BREAK'
        for side,e in levels.items():
            key=(side,e.pivot_close)
            if key in used or not (b.close>e.price if side=='high' else b.close<e.price): continue
            used.add(key); new='UP' if side=='high' else 'DOWN'
            if trend in ('UP','DOWN') and trend!=new:
                trend='UNCERTAIN'; protected=None; event=event or 'CHOCH_CANDIDATE'
            else:
                h,l=history['high'],history['low']; aligned=len(h)>=2 and len(l)>=2 and ((h[-1]>h[-2] and l[-1]>l[-2]) if new=='UP' else (h[-1]<h[-2] and l[-1]<l[-2]))
                opposite=levels.get('low' if new=='UP' else 'high')
                if aligned and opposite is not None and (opposite.price<b.close if new=='UP' else opposite.price>b.close) and not event:
                    event='BOS' if trend==new else 'CONFIRMED_BREAK_CANDIDATE'; trend=new; protected=opposite.price
                elif not event: event='UNCONFIRMED_BREAK'; trend='UNCERTAIN'; protected=None
        candidates=events.get(t,[])
        for e in candidates:
            levels[e.side]=e; history[e.side]=(history[e.side]+[e.price])[-2:]
        if len(candidates)==1:
            e=candidates[0]
            if anchor is None or e.side!=anchor.side or (e.price>anchor.price if e.side=='high' else e.price<anchor.price):
                anchor=e; w=f.loc[e.pivot_close:t]; extreme=w.low.min() if e.side=='high' else w.high.max()
        raw=np.nan; retr=np.nan; leg='UNKNOWN'; status='NO_ANCHOR'
        if anchor is not None:
            extreme=min(extreme,b.low) if anchor.side=='high' else max(extreme,b.high)
            span=abs(extreme-anchor.price); raw=((b.close-extreme) if anchor.side=='high' else (extreme-b.close))/span if span else np.nan
            invalid=bool(b.close>anchor.price if anchor.side=='high' else b.close<anchor.price)
            status='INVALIDATED' if invalid else 'ACTIVE' if span else 'ZERO_SPAN'
            if not invalid and span:
                retr=raw; leg='DOWN' if anchor.side=='high' else 'UP'
        rows.append(dict(market_direction=trend,active_leg_direction=leg,leg_status=status,anchor_pivot=anchor.pivot_close if anchor else pd.NaT,anchor_available=anchor.confirmed_at if anchor else pd.NaT,anchor_price=anchor.price if anchor else np.nan,running_extreme=extreme,raw_retracement=raw,retracement=retr,protected_candidate=protected,break_event=event,ambiguous_pivot=len(candidates)>1))
        if invalid: anchor=None; extreme=np.nan
    return pd.DataFrame(rows,index=f.index)


def build(frames,report,extra,progress=lambda name:None):
    start=pd.Timestamp(report['start'],unit='s',tz='UTC'); end=pd.Timestamp(report['end_exclusive'],unit='s',tz='UTC'); out=[]; computed={}; maps=[]; charts=[]
    old=pd.read_csv(io.StringIO(extra['v113_active_states.csv'])); old.confirmed_at=pd.to_datetime(old.confirmed_at,utc=True)
    for role,f in frames.items():
        progress('Phase 1.14 '+role+' correction and prefix checks'); q=states(f); computed[role]=q
        for cut in (len(f)//3,2*len(f)//3):
            if cut: pd.testing.assert_frame_equal(q.iloc[:cut],states(f.iloc[:cut]),check_dtype=False)
        assert q.retracement.dropna().between(0,1).all()
        mask=(q.index>start)&(q.index<=end); d=q.loc[mask].assign(role=role,baseline_direction=f.trend).reset_index(names='confirmed_at'); out.append(d)
        charts.append(f.loc[mask,['open','high','low','close']].assign(role=role).reset_index(names='confirmed_at'))
    progress('Phase 1.14 containment and comparison')
    for child,parent in zip(list(frames),list(frames)[1:]):
        x=compute(frames[child])[0]; x=x[(x.confirmed_at>start)&(x.confirmed_at<=end)].copy(); p=computed[parent].reset_index(names='parent_close'); x=pd.merge_asof(x.sort_values('confirmed_at'),p[['parent_close','anchor_pivot','anchor_available','anchor_price','running_extreme','leg_status']],left_on='confirmed_at',right_on='parent_close',direction='backward'); lo=x[['anchor_price','running_extreme']].min(axis=1); hi=x[['anchor_price','running_extreme']].max(axis=1); x['containment']=np.select([x.parent_close.isna()|x.anchor_pivot.isna(),x.leg_status.ne('ACTIVE'),x.pivot_close.lt(x.anchor_pivot),x.pivot_close.gt(x.parent_close),~x.price.between(lo,hi)],['UNKNOWN','PARENT_NOT_ACTIVE','BEFORE_ANCHOR','AFTER_PARENT_CLOSE','OUTSIDE_PRICE_ENVELOPE'],default='PROVISIONAL_CONTAINED'); maps.append(x.assign(role=child,parent_role=parent))
    d=pd.concat(out,ignore_index=True).merge(old[['role','confirmed_at','external_direction']],on=['role','confirmed_at'],validate='one_to_one',how='left'); d['baseline_agreement']=d.market_direction.eq(d.baseline_direction); d['v113_agreement']=d.market_direction.eq(d.external_direction); summary=d.groupby('role').agg(bars=('role','size'),baseline_agreement=('baseline_agreement','mean'),v113_agreement=('v113_agreement','mean'),uncertain=('market_direction',lambda x:x.eq('UNCERTAIN').sum()),invalidated=('leg_status',lambda x:x.eq('INVALIDATED').sum())).reset_index(); ref=d[['role','confirmed_at']].copy(); ref['expected_direction']=''; ref['expected_leg_direction']=''; ref['notes']=''
    return {'v114_states.csv':d.to_csv(index=False),'v114_comparison.csv':summary.to_csv(index=False),'v114_containment.csv':pd.concat(maps,ignore_index=True).to_csv(index=False),'v114_blind_reference.csv':ref.to_csv(index=False),'v114_reference_candles.csv':pd.concat(charts,ignore_index=True).to_csv(index=False),'v114_status.json':json.dumps({'phase2_allowed':False,'independent_accuracy':None,'status':'EXPERIMENTAL','prefix_checks':'PASS','limitations':['External pivot heuristic retained','Protected levels and containment provisional','Independent labels must be supplied; baseline agreement is not accuracy']},indent=2)}
