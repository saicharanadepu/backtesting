"""2.08 challenger: causal regime and formation suitability, no trading."""
import numpy as np
import pandas as pd
from phase2_contextual import context, CATALOG
from phase2_combined_recognition import attach_context

NEUTRAL={'Ascending Channel','Descending Channel','Horizontal Channel','Symmetrical Triangle','Broadening Formation'}

def tune_context(f,base):
    q=base.copy(); d=q.direction; internal=q.internal_direction
    atr=pd.concat([f.high-f.low,(f.high-f.close.shift()).abs(),(f.low-f.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean().shift()
    width=(f.high.rolling(20).max()-f.low.rolling(20).min())/atr
    q['width_atr']=width; q['baseline_regime']=q.regime
    valid=d.isin(['UP','DOWN']); changed=valid & d.shift().isin(['UP','DOWN']) & d.ne(d.shift())
    confirmed=changed & q.break_event.eq('PROTECTED_BREAK')
    conflict=valid & internal.isin(['UP','DOWN']) & d.ne(internal)
    # Preserve confirmed events; distinguish a developing conflict from a confirmed reversal.
    q['reversal_stage']=np.select([confirmed,q.regime.eq('REVERSAL'),changed,conflict],['CONFIRMED_EVENT','CONFIRMED_WINDOW','DIRECTION_CHANGE','DEVELOPING'],default='NONE')
    range_candidate=width.le(5)&q.efficiency.le(.30)
    eligible=q.regime.isin(['UNKNOWN','TREND','PULLBACK','RANGE']) & valid
    q.loc[eligible & range_candidate,'regime']='RANGE'
    q.loc[eligible & ~range_candidate & conflict & width.notna(),'regime']='PULLBACK'
    q.loc[q.regime.eq('UNKNOWN') & valid & d.eq(internal)&width.notna(),'regime']='TREND'
    return q

def classify(d,old,new):
    baseline=attach_context(d,old); out=attach_context(d,new)
    out['baseline_context_status']=baseline.context_status
    for role in new:
        x=new[role][['reversal_stage','internal_direction','baseline_regime']].reset_index(names=role+'_closed_at').rename(columns={k:role+'_'+k for k in ['reversal_stage','internal_direction','baseline_regime']})
        out=pd.merge_asof(out,x,left_on='detected_at',right_on=role+'_closed_at',direction='backward')
    def route(r):
        if r.group=='phase3_deferred': return 'PHASE3_DEFERRED','DEFERRED'
        direction=r.direction_direction; regime=r.direction_regime; side=r.side
        if direction not in ('UP','DOWN') or pd.isna(regime) or regime=='UNKNOWN': return 'UNKNOWN_CONTEXT','NO_CONTEXT'
        if side not in (-1,1):
            if r.pattern in NEUTRAL: return 'WATCH','DIRECTION_NEUTRAL_GEOMETRY'
            return 'UNKNOWN_SIDE','NO_DIRECTION'
        aligned=(direction=='UP' and side==1) or (direction=='DOWN' and side==-1)
        if r.group=='reversal':
            if aligned and r.direction_reversal_stage in ('CONFIRMED_EVENT','CONFIRMED_WINDOW'): return 'MATCH','CONFIRMED_REVERSAL_CONTEXT'
            if not aligned and regime in ('TREND','PULLBACK','RANGE','TRANSITION'): return 'WATCH','POTENTIAL_REVERSAL_AGAINST_PRIOR_TREND'
        if r.group=='continuation' and aligned and regime in ('TREND','PULLBACK'): return 'MATCH','TREND_ALIGNED'
        if r.group=='breakout' and (regime=='RANGE' or r.setup_regime=='RANGE'): return 'WATCH','BREAKOUT_DIRECTION_NOT_CONFIRMED'
        if r.context_status=='MATCH': return 'MATCH','BASELINE_ELIGIBLE'
        return 'MISMATCH','CONTEXT_NOT_ALIGNED'
    out[['context_status','routing_reason']]=pd.DataFrame([route(r) for r in out.itertuples()],index=out.index,columns=['context_status','routing_reason'])
    return out

def run(data,start,end,progress=lambda msg:None):
    from phase1_ui import audit,MAP
    from phase2_recognition import bars15
    from phase2_all_recognition import scan
    frames,aligned,meta=audit(data,int(start.timestamp()),int(end.timestamp()),MAP['15M'],2,progress); del aligned
    old={}; new={}
    for role in ('direction','context','setup'):
        f=frames[role]; progress('Phase 1 baseline and tuned regime '+role); q=context(f); k=len(f)//2; p=context(f.iloc[:k]); pd.testing.assert_frame_equal(q.iloc[:k],p,check_dtype=False)
        old[role]=q; new[role]=tune_context(f,q); pd.testing.assert_frame_equal(new[role].iloc[:k],tune_context(f.iloc[:k],p),check_dtype=False)
    del frames
    b=bars15(data,int(start.timestamp()),int(end.timestamp())); progress('Phase 2 unchanged geometry scan'); d=scan(b,lambda n,t:progress(f'Phase 2 scan {n}/{t}')); k=len(b)//2; p=scan(b.iloc[:k],lambda n,t:progress(f'Phase 2 prefix {n}/{t}'))
    cols=['pattern','model','detected_at','start','end','side']; pd.testing.assert_frame_equal(d[d.detected_at<=b.index[k-1]][cols].reset_index(drop=True),p[cols].reset_index(drop=True),check_dtype=False)
    d=classify(d[d.detected_at.between(start+pd.Timedelta(seconds=1),end)],old,new)
    states=pd.concat([q.loc[(q.index>start)&(q.index<=end)].assign(role=r).reset_index(names='closed_at') for r,q in new.items()],ignore_index=True)
    groups=d.groupby(['group','direction_direction','direction_regime','baseline_context_status','context_status','routing_reason'],dropna=False).size().reset_index(name='candidates')
    return b,d,states,groups,dict(meta,phase='2.08',trade_execution=False,independent_accuracy=None,context_accuracy=None,context_prefix='passed',detection_prefix='passed',geometry='2.06 unchanged',regime_thresholds={'width_atr':5,'efficiency':.30},watch='potential formation only, not confirmed or eligible trade')
