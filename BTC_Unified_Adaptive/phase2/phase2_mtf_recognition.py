"""2.09: frozen geometry, causal multi-timeframe routing and separate outcome audit."""
import numpy as np
import pandas as pd
from phase2_tuned_recognition import tune_context, classify
from phase2_contextual import context
from phase2_all_recognition import scan


def refine(f,q):
    x=tune_context(f,q)
    # Do not override an established trend or pullback with a width-only rule.
    x['regime_208']=x.regime
    x['regime']=q.regime
    unknown=q.regime.eq('UNKNOWN') & q.direction.isin(['UP','DOWN'])
    x.loc[unknown & x.width_atr.le(3) & q.efficiency.le(.20),'regime']='RANGE'
    x['swing_high']=f.last_high; x['swing_low']=f.last_low
    return x


def route(r):
    if r.group=='phase3_deferred': return 'PHASE3_DEFERRED','DEFERRED'
    major=r.context_direction; local=r.direction_direction; internal=r.direction_internal_direction
    regime=r.direction_regime; side=r.side
    if major not in ('UP','DOWN') or local not in ('UP','DOWN'): return 'UNKNOWN_CONTEXT','MISSING_DIRECTION'
    sign=1 if major=='UP' else -1; loc=1 if local=='UP' else -1
    if side not in (-1,1): return 'WATCH','NEUTRAL_AWAIT_BREAK'
    if r.group=='reversal':
        if side==loc and r.direction_reversal_stage in ('CONFIRMED_EVENT','CONFIRMED_WINDOW'): return 'MATCH','LOCAL_REVERSAL_CONFIRMED'
        if side!=loc or (side==sign and (local!=major or internal!=major)): return 'WATCH','REVERSAL_OR_PULLBACK_RECOVERY'
        return 'MISMATCH','NO_REVERSAL_CONTEXT'
    if r.group=='continuation':
        if side==sign==loc and regime in ('TREND','PULLBACK'): return 'MATCH','MAJOR_LOCAL_ALIGNED'
        if side==sign and (local!=major or internal!=major): return 'WATCH','MAJOR_TREND_RECOVERY'
        if side==loc and local!=major: return 'WATCH','COUNTER_MAJOR_LOCAL_TREND'
    if r.group=='breakout':
        if regime=='RANGE' or r.setup_regime=='RANGE': return 'WATCH','RANGE_BREAK_PENDING'
        if side==sign==loc: return 'WATCH','ALIGNED_BREAK_PENDING'
    if r.group in ('range_rejection','fakeout') and (regime=='RANGE' or r.setup_regime=='RANGE'): return 'MATCH','RANGE_CONTEXT'
    if r.group=='flip' and side==sign==loc: return 'MATCH','STRUCTURE_ALIGNED_FLIP'
    return 'MISMATCH','MTF_NOT_ALIGNED'


def attach(d,old,new):
    out=classify(d,old,new)
    prior={r:q.assign(regime=q.regime_208) for r,q in new.items()}
    out['context_status_208']=classify(d,old,prior).context_status
    for role,q in new.items():
        cols=['swing_high','swing_low','regime_208']
        x=q[cols].rename(columns={c:role+'_'+c for c in cols}).reset_index(names=role+'_closed_at')
        out=pd.merge_asof(out,x.rename(columns={role+'_closed_at':role+'_structure_closed_at'}),left_on='detected_at',right_on=role+'_structure_closed_at',direction='backward')
    out[['context_status','routing_reason']]=pd.DataFrame([route(r) for r in out.itertuples()],index=out.index,columns=['context_status','routing_reason'])
    return out


def lifecycle(b,d):
    # Fixed observed formation envelope, not a fitted neckline; separate from detection/routing.
    rows=[]; c=b.close.to_numpy(); h=b.high.to_numpy(); l=b.low.to_numpy(); idx=b.index
    for r in d.itertuples():
        i=idx.searchsorted(r.detected_at); a=idx.searchsorted(r.start); z=min(i,idx.searchsorted(r.end));
        upper=float(max(h[a:z+1])); lower=float(min(l[a:z+1])); stop=min(len(b),i+51)
        side=0; br=None; fail=None; retest=None
        for k in range(i+1,stop):
            s=1 if c[k]>upper else -1 if c[k]<lower else 0
            if not side and s and (r.side==0 or s==r.side): side=s; br=k
            elif side:
                level=upper if side==1 else lower
                if side*(c[k]-level)<0: fail=k; break
                if retest is None and (l[k]<=level if side==1 else h[k]>=level): retest=k
        status='FAILED' if fail is not None else 'CONFIRMED' if br is not None else 'EXPIRED' if stop==i+51 else 'CENSORED'
        rows.append(dict(envelope_upper=upper,envelope_lower=lower,lifecycle_status=status,observed_break_side=side,observed_break_at=idx[br] if br is not None else pd.NaT,observed_retest_at=idx[retest] if retest is not None else pd.NaT,observed_failure_at=idx[fail] if fail is not None else pd.NaT,observation_bars=stop-i-1,recognition_delay_bars=int((r.detected_at-r.end)/pd.Timedelta(minutes=15))))
    return pd.concat([d.reset_index(drop=True),pd.DataFrame(rows,index=range(len(d)))],axis=1)


def run(data,start,end,progress=lambda msg:None):
    from phase1_ui import audit,MAP
    from phase2_recognition import bars15
    frames,aligned,meta=audit(data,int(start.timestamp()),int(end.timestamp()),MAP['15M'],2,progress); del aligned
    old={}; new={}
    for role in ('direction','context','setup'):
        f=frames[role]; progress('Phase 1 MTF '+role); q=context(f); k=len(f)//2; p=context(f.iloc[:k]); pd.testing.assert_frame_equal(q.iloc[:k],p,check_dtype=False)
        old[role]=q; new[role]=refine(f,q); pd.testing.assert_frame_equal(new[role].iloc[:k],refine(f.iloc[:k],p),check_dtype=False)
    del frames
    b=bars15(data,int(start.timestamp()),int(end.timestamp())); d=scan(b,lambda n,t:progress(f'Phase 2 scan {n}/{t}')); k=len(b)//2; p=scan(b.iloc[:k],lambda n,t:progress(f'Phase 2 prefix {n}/{t}'))
    cols=['pattern','model','detected_at','start','end','side']; pd.testing.assert_frame_equal(d[d.detected_at<=b.index[k-1]][cols].reset_index(drop=True),p[cols].reset_index(drop=True),check_dtype=False)
    d=d[d.detected_at.between(start+pd.Timedelta(seconds=1),end)]; progress('MTF routing and retrospective envelope lifecycle'); d=attach(d,old,new); d=lifecycle(b,d)
    states=pd.concat([q.loc[(q.index>start)&(q.index<=end)].assign(role=r).reset_index(names='closed_at') for r,q in new.items()],ignore_index=True)
    groups=d.groupby(['group','context_direction','direction_direction','direction_regime','context_status','routing_reason','lifecycle_status'],dropna=False).size().reset_index(name='candidates')
    return b,d,states,groups,dict(meta,phase='2.09',trade_execution=False,independent_accuracy=None,context_prefix='passed',detection_prefix='passed',geometry='2.06 unchanged',lifecycle='retrospective fixed formation envelope, 50 bars; not pattern-specific confirmation')
