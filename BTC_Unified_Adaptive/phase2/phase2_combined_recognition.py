"""Combined recognition baseline: unchanged detectors, causal context, no trades."""
import pandas as pd
from phase1_ui import audit, MAP
from phase2_contextual import context, allowed, CATALOG
from phase2_recognition import bars15
from phase2_all_recognition import scan, FIELDS


def attach_context(d, contexts):
    d=d.copy().sort_values('detected_at').reset_index(drop=True)
    for role,q in contexts.items():
        x=q[['direction','regime']].copy().reset_index(names=role+'_closed_at').rename(columns={'direction':role+'_direction','regime':role+'_regime'})
        d=pd.merge_asof(d,x,left_on='detected_at',right_on=role+'_closed_at',direction='backward')
        assert (d[role+'_closed_at'].dropna()<=d.loc[d[role+'_closed_at'].notna(),'detected_at']).all()
    d['group']=d.pattern.map(CATALOG).fillna('unknown')
    def route(r):
        if r.group=='phase3_deferred': return 'PHASE3_DEFERRED'
        if pd.isna(r.direction_direction) or r.direction_regime in ('UNKNOWN','TRANSITION'): return 'UNKNOWN_CONTEXT'
        if r.side not in (-1,1): return 'UNKNOWN_SIDE'
        # Formation suitability, not proof of an actual breakout or entry.
        return 'MATCH' if allowed(r.group,r.side,r.direction_direction,r.direction_regime,r.setup_regime,'Breakout') else 'MISMATCH'
    d['context_status']=[route(r) for r in d.itertuples()]
    return d


def run(data,start,end,progress=lambda msg:None):
    a,z=int(start.timestamp()),int(end.timestamp())
    frames,aligned,meta=audit(data,a,z,MAP['15M'],2,progress)
    del aligned
    contexts={}
    for role in ('direction','context','setup'):
        f=frames[role]; progress('Phase 1 regime '+role); q=context(f); cut=len(f)//2
        pd.testing.assert_frame_equal(q.iloc[:cut],context(f.iloc[:cut]),check_dtype=False); contexts[role]=q
    # Preserve exact 2.06 detector input and 30-day warmup for comparison.
    b=bars15(data,a,z); del frames
    progress('Phase 2 full scan'); d=scan(b,lambda n,t:progress(f'Phase 2 scan {n}/{t}'))
    cut=len(b)//2; progress('Phase 2 prefix scan'); p=scan(b.iloc[:cut],lambda n,t:progress(f'Phase 2 prefix {n}/{t}'))
    cols=['pattern','model','detected_at','start','end','side']
    pd.testing.assert_frame_equal(d[d.detected_at<=b.index[cut-1]][cols].reset_index(drop=True),p[cols].reset_index(drop=True),check_dtype=False)
    d=attach_context(d[d.detected_at.between(start+pd.Timedelta(seconds=1),end)],contexts)
    states=pd.concat([q.loc[(q.index>start)&(q.index<=end)].assign(role=r).reset_index(names='closed_at') for r,q in contexts.items()],ignore_index=True)
    groups=d.groupby(['group','direction_direction','direction_regime','context_status'],dropna=False).size().reset_index(name='candidates')
    return b,d,states,groups,dict(meta,phase='2.07',recognition_baseline='2.06 unchanged',trade_execution=False,independent_accuracy=None,context_accuracy=None,context_prefix='passed',detection_prefix='passed',routing='2.04 formation suitability using breakout eligibility; not entry confirmation',recognition_warmup_days=30)
