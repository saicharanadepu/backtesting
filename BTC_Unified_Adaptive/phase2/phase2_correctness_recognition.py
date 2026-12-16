"""2.12: explicit directional triggers and causal event timing; retain 2.11 evidence."""
import numpy as np
import pandas as pd
from phase2_complete_recognition import run as baseline, enrich as old_enrich


def correct(b,d):
    idx=b.index; c=b.close.to_numpy(); h=b.high.to_numpy(); l=b.low.to_numpy(); rows=[]; seen={}
    for r in d.itertuples():
        i=idx.searchsorted(r.detected_at); a=idx.searchsorted(r.start); z=min(i,idx.searchsorted(r.end)); u,v=r.upper_211,r.lower_211; us,vs=r.upper_slope_211,r.lower_slope_211
        reclaim=r.boundary_model_211=='RECLAIM_LEVEL'; tu,tv=u,v; tsu,tsv=us,vs
        if reclaim: u,v=v,u; us,vs=vs,us
        valid=bool(r.boundary_supported_211 and np.isfinite([u,v,us,vs]).all() and u>v)
        key=(r.pattern,r.model,r.side); prev=[p for p in seen.get(key,[]) if p[1]>=a]; duplicate=next((p[2] for p in prev if (min(z,p[1])-max(a,p[0])+1)/max(1,max(z,p[1])-min(a,p[0])+1)>=.8),None)
        if duplicate is None: prev.append((a,z,r.Index))
        seen[key]=prev
        br=fail=ret=None; side=0; timing='NONE'; stop=min(len(b),i+51); status='DEFERRED' if r.boundary_model_211=='DEFERRED' else 'UNSUPPORTED'; reason='' if valid else ('PHASE3_DEFERRED' if status=='DEFERRED' else 'MISSING_OR_INVALID_STRUCTURAL_ANCHORS')
        if valid:
            for k in range(i,stop):
                up=tu+tsu*(k-i); dn=tv+tsv*(k-i)
                if u+us*(k-i)<=v+vs*(k-i): status='BOUNDARY_CROSSED'; break
                if not side:
                    bull=r.side in (0,1) and c[k]>up; bear=r.side in (0,-1) and c[k]<dn
                    if bull and bear: status='AMBIGUOUS_TRIGGER'; break
                    if bull or bear:
                        side=1 if bull else -1; br=k; timing='AT_DETECTION' if k==i else 'AFTER_DETECTION'
                else:
                    level=up if side==1 else dn
                    if side*(c[k]-level)<0: fail=k; break
                    if ret is None and (l[k]<=level if side==1 else h[k]>=level): ret=k
            if status not in ('BOUNDARY_CROSSED','AMBIGUOUS_TRIGGER'):
                status='FAILED' if fail is not None else 'CONFIRMED' if br is not None else 'EXPIRED' if stop==i+51 else 'CENSORED'
        rows.append(dict(upper_212=u,lower_212=v,upper_slope_212=us,lower_slope_212=vs,bull_trigger_212=tu,bear_trigger_212=tv,boundary_supported_212=valid,unsupported_reason_212=reason,duplicate_of_212=duplicate,canonical_212=duplicate is None,formation_start_212=r.start,formation_end_212=r.end,confirmation_timing_212=timing,lifecycle_212=status,break_at_212=idx[br] if br is not None else pd.NaT,failure_at_212=idx[fail] if fail is not None else pd.NaT,retest_at_212=idx[ret] if ret is not None else pd.NaT,confirmation_delay_212=br-i if br is not None else np.nan))
    return pd.concat([d.reset_index(drop=True),pd.DataFrame(rows)],axis=1)

CAUSAL=['upper_212','lower_212','bull_trigger_212','bear_trigger_212','boundary_supported_212','canonical_212','unsupported_reason_212']
def run(data,start,end,progress=lambda msg:None):
    b,d,s,g,m=baseline(data,start,end,progress); progress('Phase 2.12 event timing and boundary correction'); out=correct(b,d)
    for cut in (len(b)//2,len(b)*3//4):
        mask=d.detected_at<=b.index[cut-1]; p=correct(b.iloc[:cut],d.loc[mask]); pd.testing.assert_frame_equal(out.loc[mask,CAUSAL].reset_index(drop=True),p[CAUSAL].reset_index(drop=True),check_dtype=False)
    g=out.groupby(['pattern','model','context_status','canonical_212','confirmation_timing_212','lifecycle_212'],dropna=False).size().reset_index(name='candidates')
    return b,out,s,g,dict(m,phase='2.12',correctness_prefix='passed two cutoffs',geometry='unchanged; unsupported anchors retained',dedup='same model overlap diagnostic canonical subset; not independently validated')
