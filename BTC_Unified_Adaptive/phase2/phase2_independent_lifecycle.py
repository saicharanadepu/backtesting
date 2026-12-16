"""V2.19: separate retrospective outcomes from causal discovery and context."""
import numpy as np
import pandas as pd
from phase2_independent_discovery import run as baseline

def observe(b,r,horizon=50):
    idx=b.index; i=idx.get_loc(r.detected_at); a=idx.get_loc(r.end); side=int(r.side)
    out=dict(break_at=pd.NaT,retest_at=pd.NaT,failure_at=pd.NaT,break_timing='NONE',lifecycle='CENSORED',observation_bars=min(horizon,len(b)-1-i))
    # Back-projected boundaries are retrospective, not signals available before detection.
    stop=min(len(b),i+horizon+1); broken=False
    for k in range(a+1,stop):
        u=r.upper+r.upper_slope*(k-i); l=r.lower+r.lower_slope*(k-i); c=b.close.iloc[k]
        if u<=l:
            out['lifecycle']='BOUNDARY_CROSSED';break
        level=u if side==1 else l
        if not broken:
            if side*(c-level)>0:
                broken=True;out.update(break_at=idx[k],break_timing='BEFORE_DETECTION' if k<i else 'AT_DETECTION' if k==i else 'AFTER_DETECTION')
            elif (side==1 and c<l) or (side==-1 and c>u):
                out.update(lifecycle='OPPOSITE_BREAK',failure_at=idx[k]);break
        elif side*(c-level)<0:
            out.update(lifecycle='FAILED',failure_at=idx[k]);break
        elif pd.isna(out['retest_at']) and (b.low.iloc[k]<=level if side==1 else b.high.iloc[k]>=level):out['retest_at']=idx[k]
    else:
        out['lifecycle']=('CONFIRMED' if broken else 'EXPIRED') if stop==i+horizon+1 else 'CENSORED'
    return out

def enrich(b,new,states,legacy):
    out=new.copy().reset_index(drop=True)
    if out.empty:return out.assign(lifecycle=pd.Series(dtype=str),context_status=pd.Series(dtype=str),overlap_iou=pd.Series(dtype=float))
    out=pd.concat([out,pd.DataFrame([observe(b,r) for r in out.itertuples()])],axis=1)
    for role in ('context','direction','setup'):
        q=states[states.role.eq(role)][['closed_at','direction','regime']].sort_values('closed_at').rename(columns={k:role+'_'+k for k in ('closed_at','direction','regime')})
        out=pd.merge_asof(out.sort_values('detected_at'),q,left_on='detected_at',right_on=role+'_closed_at',direction='backward')
    sign=out.side.map({1:'UP',-1:'DOWN'}); major=out.context_direction.eq(sign); local=out.direction_direction.eq(sign)
    known=out.context_direction.isin(['UP','DOWN'])&out.direction_direction.isin(['UP','DOWN'])
    out['context_status']=np.select([~known,major&local&out.direction_regime.isin(['TREND','PULLBACK']),major|local],['UNKNOWN','MATCH','WATCH'],default='MISMATCH')
    scores=[]; matches=[]
    for r in out.itertuples():
        q=legacy[legacy.pattern.eq(r.pattern)&(legacy.start<r.end)&(legacy.end>r.start)]
        best=0.; match=''
        for x in q.itertuples():
            v=(min(r.end,x.end)-max(r.start,x.start))/(max(r.end,x.end)-min(r.start,x.start))
            if v>best:best=v;match=f'{x.model}|{x.detected_at}|{x.start}|{x.end}'
        scores.append(best);matches.append(match)
    out['overlap_iou']=scores;out['overlap_legacy_id']=matches;out['overlap_status']=np.select([out.overlap_iou.ge(.5),out.overlap_iou.gt(0)],['STRONG','PARTIAL'],default='NONE')
    out['review_id']=[f'{r.pattern}|{r.pole_start}|{r.detected_at}' for r in out.itertuples()]
    return out

def run(data,start,end,progress=lambda msg:None):
    b,d,s,g,m,new=baseline(data,start,end,progress);progress('2.19 independent lifecycle and MTF overlap audit')
    new=enrich(b,new,s,d)
    for role in ('context','direction','setup'):
        if not new.empty:assert not (new[role+'_closed_at']>new.detected_at).any()
    m=dict(m,phase='2.19',independent_lifecycle='50 bars after detection; pre-detection break retrospective; incomplete horizons censored',independent_overlap='same-pattern interval IoU diagnostic, not verified duplicates',independent_context='backward closed-state join',independent_accuracy=None)
    return b,d,s,g,m,new
