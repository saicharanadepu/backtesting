"""2.11 experimental boundary challenger; no trade execution or accuracy claims."""
import numpy as np
import pandas as pd
from phase1_ui import structure
from phase2_structural_recognition import enrich as old_enrich
from phase2_mtf_recognition import run as baseline
from local_price_action import SCENARIOS

EVENTS={'Rejection Without Sweep','Consolidation Fakeout','Bull Trap','Bear Trap','Support to Resistance Flip','Resistance to Support Flip','Accumulation Breakout','Distribution Breakdown','Volatility Compression and Expansion'}
CURVES={'Rounded Bottom','Rounded Top','Cup and Handle','Inverse Cup and Handle'}
FLAGS={'Bull Flag Continuation','Bear Flag Continuation'}

def enrich(b,d,states):
    out=old_enrich(b,d,states); idx=b.index; h=b.high.to_numpy(); l=b.low.to_numpy(); c=b.close.to_numpy(); rows=[]; seen={}
    for r in out.itertuples():
        i=idx.searchsorted(r.detected_at); a=idx.searchsorted(r.start); z=min(i,idx.searchsorted(r.end)); side=r.side; u=r.structural_upper; v=r.structural_lower; us=r.upper_slope; vs=r.lower_slope; kind=r.boundary_model
        if r.pattern=='Liquidity Sweep Reversal': kind='DEFERRED'
        elif r.pattern in EVENTS and i>=30:
            n=25 if r.pattern=='Volatility Compression and Expansion' else 20
            u=float(max(h[i-n:i])); v=float(min(l[i-n:i])); us=vs=0.; kind='PRIOR_RANGE'
            if 'Flip' in r.pattern:
                level=float(max(h[i-30:i-10]) if side==1 else min(l[i-30:i-10])); u=level if side==1 else u; v=level if side==-1 else v; kind='FLIP_LEVEL'
            elif r.pattern in {'Rejection Without Sweep','Consolidation Fakeout','Bull Trap','Bear Trap'}:
                u,v=v,u; kind='RECLAIM_LEVEL' # directional trigger is the reclaimed edge; opposite edge not used
        elif r.pattern in FLAGS and not kind.startswith('PHASE1'):
            if r.model=='Flag challenger' and pd.notna(getattr(r,'flag_start',None)):
                f=idx.searchsorted(r.flag_start); span=max(1,z-f); us=(r.upper_end-r.upper_start)/span; vs=(r.lower_end-r.lower_start)/span; u=r.upper_end+us*(i-z); v=r.lower_end+vs*(i-z); kind='FLAG_FITTED'
            elif i>=6:
                u=float(max(h[i-5:i])); v=float(min(l[i-5:i])); us=vs=0.; kind='FLAG_COMPRESSION_RANGE'
        elif r.pattern in CURVES:
            n=max(2,(z-a+1)//5); left=slice(a,min(z+1,a+n)); right=slice(max(a,z-n+1),z+1)
            u=float(max(np.max(h[left]),np.max(h[right]))); v=float(min(np.min(l[left]),np.min(l[right]))); us=vs=0.; kind='CURVE_RIM'
        elif r.pattern in {'Equal Highs','Equal Lows'}:
            u=float(max(h[a:z+1])); v=float(min(l[a:z+1])); us=vs=0.; kind='EQUAL_LEVEL_RANGE'
        elif r.pattern in {'Diamond Top','Diamond Bottom'}:
            mid=(a+z)//2; u=float(max(h[mid:z+1])); v=float(min(l[mid:z+1])); us=vs=0.; kind='DIAMOND_CONTRACTION_RANGE'
        supported=kind.startswith('PHASE1') or kind in {'PRIOR_RANGE','FLIP_LEVEL','RECLAIM_LEVEL','FLAG_FITTED','FLAG_COMPRESSION_RANGE','CURVE_RIM','EQUAL_LEVEL_RANGE','DIAMOND_CONTRACTION_RANGE'}
        if not np.isfinite([u,v,us,vs]).all(): supported=False
        if u<=v and kind!='RECLAIM_LEVEL': supported=False
        # Keep model-specific evidence, flag cross-model overlaps without deleting candidates.
        key=(r.pattern,side); prev=[p for p in seen.get(key,[]) if p[1]>=a]; overlap=any((min(z,y)-max(a,x)+1)/max(1,max(z,y)-min(a,x)+1)>=.8 for x,y in prev); prev.append((a,z)); seen[key]=prev
        prior=r.prior_15m; major=r.prior_4h; target='UP' if side==1 else 'DOWN' if side==-1 else 'UNKNOWN'; scope='UNKNOWN' if target=='UNKNOWN' or prior not in ('UP','DOWN') or major not in ('UP','DOWN') else 'MAJOR_REVERSAL_CANDIDATE' if target!=major and target!=prior else 'LOCAL_REVERSAL_CANDIDATE' if target!=prior else 'ALIGNED_LOCAL_DIRECTION'
        br=fail=ret=None; direction=0; stop=min(len(b),i+51); status='DEFERRED' if kind=='DEFERRED' else 'UNSUPPORTED'
        if supported:
            for k in range(i,stop):
                up=u+us*(k-i); dn=v+vs*(k-i)
                if up<=dn and kind!='RECLAIM_LEVEL': break
                if not direction:
                    cross=1 if side in (0,1) and c[k]>up else -1 if side in (0,-1) and c[k]<dn else 0
                    if cross: direction=cross; br=k
                else:
                    level=up if direction==1 else dn
                    if direction*(c[k]-level)<0: fail=k; break
                    if ret is None and (l[k]<=level if direction==1 else h[k]>=level): ret=k
            status='FAILED' if fail is not None else 'CONFIRMED' if br is not None else 'EXPIRED' if stop==i+51 else 'CENSORED'
        rows.append(dict(boundary_model_211=kind,boundary_supported_211=supported,upper_211=u,lower_211=v,upper_slope_211=us,lower_slope_211=vs,overlap_211=overlap,reversal_scope_211=scope,lifecycle_211=status,break_at_211=idx[br] if br is not None else pd.NaT,failure_at_211=idx[fail] if fail is not None else pd.NaT,retest_at_211=idx[ret] if ret is not None else pd.NaT))
    return pd.concat([out,pd.DataFrame(rows,index=out.index)],axis=1)

CAUSAL=['boundary_model_211','boundary_supported_211','upper_211','lower_211','upper_slope_211','lower_slope_211','overlap_211','reversal_scope_211']
def run(data,start,end,progress=lambda msg:None):
    b,d,s,g,m=baseline(data,start,end,progress); states={r:q.set_index('closed_at') for r,q in s.groupby('role')}; progress('Phase 2.11 structural challenger'); out=enrich(b,d,states)
    for cut in (len(b)//2, len(b)*3//4):
        t=b.index[cut-1]; mask=d.detected_at<=t; progress('Phase 2.11 structural prefix validation'); p=enrich(b.iloc[:cut],d.loc[mask],{r:q.loc[:t] for r,q in states.items()}); pd.testing.assert_frame_equal(out.loc[mask,CAUSAL].reset_index(drop=True),p[CAUSAL].reset_index(drop=True),check_dtype=False)
    g=out.groupby(['pattern','model','boundary_model_211','boundary_supported_211','context_status','lifecycle_211'],dropna=False).size().reset_index(name='candidates')
    return b,out,s,g,dict(m,phase='2.11',structural_prefix='passed at two cutoffs',structural_model='experimental boundary proxies; original geometry unchanged; outcomes retrospective')
