"""2.16 causal robust shape challenger; retains 2.15 output for comparison."""
import numpy as np
import pandas as pd
from phase2_shape_expansion import run as baseline, TARGET, shape
from phase1_ui import structure

PROFILES={'strict':(.8,.85),'balanced':(1.25,.70),'relaxed':(1.8,.60)}

def fit(p,y,i,atr,tol,fraction):
    # Deterministic pair consensus, then refit inliers. Require temporal coverage.
    if len(p)<2:return None
    x=p-i; best=None
    for j in range(len(x)-1):
        for k in range(j+1,len(x)):
            slope=(y[k]-y[j])/(x[k]-x[j]); intercept=y[j]-slope*x[j]
            err=abs(y-intercept-slope*x)/atr; keep=err<=tol
            if keep.sum()<max(2,int(np.ceil(fraction*len(x)))):continue
            if np.ptp(x[keep])<.5*np.ptp(x):continue
            score=(int(keep.sum()),-float(np.median(err[keep])))
            if best is None or score>best[0]:best=(score,keep)
    if best is None:return None
    keep=best[1]; slope,intercept=np.polyfit(x[keep],y[keep],1)
    err=abs(y-intercept-slope*x)/atr; keep=err<=tol
    if keep.sum()<max(2,int(np.ceil(fraction*len(x)))) or np.ptp(x[keep])<.5*np.ptp(x):return None
    return intercept,slope,p[keep],float(np.median(err[keep]))

def expand(b,d):
    idx=b.index; h=b.high.to_numpy(); l=b.low.to_numpy(); c=b.close.to_numpy(); prev=np.r_[c[0],c[:-1]]; atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14,min_periods=1).mean().to_numpy(); s=structure(b,2); piv={True:[],False:[]}
    for i,e in enumerate(s.event):
        for ev in e.split():piv[ev.endswith('H')].append(i-2)
    piv={k:np.array(v,dtype=int) for k,v in piv.items()}; rows=[]
    for r in d.itertuples():
        out=dict(geometry_status_216='NOT_EVALUATED',geometry_reason_216='',upper_216=np.nan,lower_216=np.nan,upper_slope_216=np.nan,lower_slope_216=np.nan,anchors_216='',formation_start_216=pd.NaT,impulse_216=np.nan,fit_error_216=np.nan,boundary_supported_216=r.boundary_supported_215,lifecycle_216=r.lifecycle_215,break_at_216=r.break_at_215,failure_at_216=r.failure_at_215,retest_at_216=r.retest_at_215,timing_216=r.timing_215)
        out.update({f'profile_{name}_216':'NOT_EVALUATED' for name in PROFILES})
        if r.pattern not in TARGET:rows.append(out);continue
        kind,side=TARGET[r.pattern]; i=idx.searchsorted(r.detected_at); a=idx.searchsorted(r.start); z=min(i-2,idx.searchsorted(r.end)); out.update(geometry_status_216='REJECT',geometry_reason_216='INSUFFICIENT_ANCHORS',boundary_supported_216=False,lifecycle_216='GEOMETRY_REJECTED',break_at_216=pd.NaT,failure_at_216=pd.NaT,retest_at_216=pd.NaT,timing_216='NONE')
        if i>=len(b) or z<a:rows.append(out);continue
        scale=max(atr[i],1e-9); starts=sorted(set([a,a+(z-a)//4,a+(z-a)//2])); selected=None
        for name,(tol,fraction) in PROFILES.items():
            reason='INSUFFICIENT_ANCHORS'; best=None
            for start in starts:
                p,q=[v[np.searchsorted(v,start):np.searchsorted(v,z,side='right')][-24:] for v in (piv[True],piv[False])]
                if min(len(p),len(q))<2:continue
                u=fit(p,h[p],i,scale,tol,fraction); v=fit(q,l[q],i,scale,tol,fraction)
                if u is None or v is None:reason='POOR_ROBUST_FIT';continue
                # Impulse measured before consolidation, not across it.
                before=c[max(0,start-24):start+1]; impulse=c[start]-(before.min() if side==1 else before.max()) if side else 0.
                span=max(1,i-min(u[2][0],v[2][0])); reason=shape(kind,side,u[:2],v[:2],scale,span,impulse)
                if reason!='PASS':continue
                score=(len(u[2])+len(v[2]),-u[3]-v[3],-start)
                if best is None or score>best[0]:best=(score,u,v,start,impulse)
            out[f'profile_{name}_216']='PASS' if best else reason
            if name=='balanced':selected=best;out['geometry_reason_216']='PASS' if best else reason
        if selected:
            _,u,v,start,impulse=selected; up,us=u[:2]; dn,ls=v[:2]; out.update(geometry_status_216='PASS',upper_216=up,lower_216=dn,upper_slope_216=us,lower_slope_216=ls,anchors_216=';'.join(str(idx[k]) for k in sorted(set(u[2])|set(v[2]))),formation_start_216=idx[start],impulse_216=impulse,fit_error_216=(u[3]+v[3])/2,boundary_supported_216=True)
            stop=min(len(b),i+51); status='EXPIRED' if stop==i+51 else 'CENSORED'; direction=0
            for k in range(i,stop):
                upper=up+us*(k-i); lower=dn+ls*(k-i)
                if upper<=lower:
                    if not direction:status='APEX_EXPIRED'
                    break
                if not direction:
                    direction=1 if side in (0,1) and c[k]>upper else -1 if side in (0,-1) and c[k]<lower else 0
                    if direction:out.update(break_at_216=idx[k],timing_216='AT_DETECTION' if k==i else 'AFTER_DETECTION');status='CONFIRMED'
                else:
                    level=upper if direction==1 else lower
                    if direction*(c[k]-level)<0:out['failure_at_216']=idx[k];status='FAILED';break
                    if pd.isna(out['retest_at_216']) and (l[k]<=level if direction==1 else h[k]>=level):out['retest_at_216']=idx[k]
            out['lifecycle_216']=status
        rows.append(out)
    return pd.concat([d.reset_index(drop=True),pd.DataFrame(rows)],axis=1)

def run(data,start,end,progress=lambda msg:None):
    b,d,s,g,m=baseline(data,start,end,progress);progress('2.16 robust shape profiles');out=expand(b,d)
    cols=[c for c in out if c.endswith('_216') and not c.startswith(('lifecycle','break_at','failure_at','retest_at','timing'))]
    for cut in (len(b)//2,len(b)*3//4):
        mask=d.detected_at<=b.index[cut-1];p=expand(b.iloc[:cut],d.loc[mask]);pd.testing.assert_frame_equal(out.loc[mask,cols].reset_index(drop=True),p[cols].reset_index(drop=True),check_dtype=False)
    g=out.groupby(['pattern','model','geometry_status_215','geometry_status_216','geometry_reason_216','profile_strict_216','profile_balanced_216','profile_relaxed_216','context_status','lifecycle_216'],dropna=False).size().reset_index(name='candidates')
    return b,out,s,g,dict(m,phase='2.16',robust_shape_prefix='passed two cutoffs',robust_shape_profiles=PROFILES,robust_shape_scope='existing candidates only; balanced primary; no independent accuracy')
