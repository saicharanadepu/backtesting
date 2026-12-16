"""2.17 fixed geometry profile comparison and dedicated flag segmentation."""
import numpy as np
import pandas as pd
from phase2_robust_shapes import run as baseline, PROFILES, fit, TARGET, shape
from phase1_ui import structure

def profiles(errors):
    return {name: all(np.mean(e<=tol)>=fraction and np.sum(e<=tol)>=2 for e in errors) for name,(tol,fraction) in PROFILES.items()}

def pole(h,l,start,side,scale):
    a=max(0,start-32)
    if start<=a:return 0.,a
    k=a+int(np.argmin(l[a:start]) if side==1 else np.argmax(h[a:start]))
    return (h[start]-l[k] if side==1 else h[k]-l[start])/scale,k

def expand(b,d):
    idx=b.index; h=b.high.to_numpy(); l=b.low.to_numpy(); c=b.close.to_numpy(); prev=np.r_[c[0],c[:-1]]
    atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14,min_periods=1).mean().to_numpy()
    s=structure(b,2); piv={True:[],False:[]}
    for j,e in enumerate(s.event):
        for ev in e.split():
            if j>=2:piv[ev.endswith('H')].append(j-2)
    piv={k:np.array(v,dtype=int) for k,v in piv.items()}; rows=[]
    for r in d.itertuples():
        o={f'{k}_217':getattr(r,f'{k}_216') for k in ['geometry_status','geometry_reason','boundary_supported','lifecycle','break_at','failure_at','retest_at','timing','upper','lower','upper_slope','lower_slope']}
        o.update({f'profile_{n}_217':'NOT_EVALUATED' for n in PROFILES}); o.update(pole_atr_217=np.nan,retracement_217=np.nan,formation_start_217=pd.NaT,pole_start_217=pd.NaT,fit_error_217=np.nan)
        if r.pattern not in TARGET:rows.append(o);continue
        kind,side=TARGET[r.pattern]; i=idx.searchsorted(r.detected_at); a=idx.searchsorted(r.start); z=min(i-2,idx.searchsorted(r.end)); best=None; reasons=set()
        o.update(geometry_status_217='REJECT',boundary_supported_217=False,lifecycle_217='GEOMETRY_REJECTED',break_at_217=pd.NaT,failure_at_217=pd.NaT,retest_at_217=pd.NaT,timing_217='NONE')
        if i<len(b) and z>=a:
            scale=max(atr[i],1e-9)
            starts=sorted(set([a,a+(z-a)//4,a+(z-a)//2]+([max(a,z-n) for n in (8,12,16,24,32)] if kind=='flag' else [])))
            for start in starts:
                p,q=[v[np.searchsorted(v,start):np.searchsorted(v,z,side='right')][-24:] for v in (piv[True],piv[False])]
                if min(len(p),len(q))<2:reasons.add('INSUFFICIENT_ANCHORS');continue
                u=fit(p,h[p],i,scale,1.8,.6); v=fit(q,l[q],i,scale,1.8,.6)
                if u is None or v is None:reasons.add('POOR_ROBUST_FIT');continue
                up,us=u[:2]; dn,ls=v[:2]; span=max(1,i-start); strength,k=pole(h,l,start,side,scale) if side else (0.,start)
                retr=(h[start]-min(l[start:z+1]) if side==1 else max(h[start:z+1])-l[start])/max(strength*scale,1e-9) if side else np.nan
                reason=shape(kind,side,u[:2],v[:2],scale,span,side*strength*scale)
                if kind=='flag' and reason!='CROSSED_LINES':
                    du,dl=us*span/scale,ls*span/scale
                    reason='PASS' if strength>=2 and .05<=retr<=.8 and side*du<0 and side*dl<0 and abs(du-dl)<=1.2 and up-dn<=strength*scale else 'FLAG_POLE_OR_CHANNEL_MISMATCH'
                if reason!='PASS':reasons.add(reason);continue
                errors=[abs(h[p]-up-us*(p-i))/scale,abs(l[q]-dn-ls*(q-i))/scale]; ps=profiles(errors)
                score=(sum(ps.values()),min(np.mean(e<=1.25) for e in errors),-sum(np.median(e) for e in errors),-start)
                if best is None or score>best[0]:best=(score,up,us,dn,ls,start,k,strength,retr,ps,errors)
        if best:
            _,up,us,dn,ls,start,k,strength,retr,ps,errors=best
            o.update(upper_217=up,lower_217=dn,upper_slope_217=us,lower_slope_217=ls,formation_start_217=idx[start],pole_start_217=idx[k],pole_atr_217=strength,retracement_217=retr,fit_error_217=sum(np.median(e) for e in errors)/2)
            o.update({f'profile_{n}_217':'PASS' if yes else 'REJECT' for n,yes in ps.items()})
            o['geometry_reason_217']='PASS' if ps['balanced'] else 'BALANCED_FIT_REJECT'
            if ps['balanced']:
                o.update(geometry_status_217='PASS',boundary_supported_217=True); stop=min(len(b),i+51); status='EXPIRED' if stop==i+51 else 'CENSORED'; direction=0
                for j in range(i,stop):
                    upper=up+us*(j-i); lower=dn+ls*(j-i)
                    if upper<=lower and not direction:status='APEX_EXPIRED';break
                    if not direction:
                        direction=1 if side in (0,1) and c[j]>upper else -1 if side in (0,-1) and c[j]<lower else 0
                        if direction:o.update(break_at_217=idx[j],timing_217='AT_DETECTION' if j==i else 'AFTER_DETECTION');status='CONFIRMED'
                    else:
                        level=upper if direction==1 else lower
                        if direction*(c[j]-level)<0:o['failure_at_217']=idx[j];status='FAILED';break
                        if pd.isna(o['retest_at_217']) and (l[j]<=level if direction==1 else h[j]>=level):o['retest_at_217']=idx[j]
                o['lifecycle_217']=status
        else:
            o['geometry_reason_217']=';'.join(sorted(reasons)) or 'NO_VALID_WINDOW';o.update({f'profile_{n}_217':'REJECT' for n in PROFILES})
        rows.append(o)
    return pd.concat([d.reset_index(drop=True),pd.DataFrame(rows)],axis=1)

def run(data,start,end,progress=lambda msg:None):
    b,d,s,g,m=baseline(data,start,end,progress);progress('2.17 fixed geometry and flag segmentation');out=expand(b,d)
    cols=[c for c in out if c.endswith('_217') and not c.startswith(('lifecycle','break_at','failure_at','retest_at','timing'))]
    for cut in (len(b)//2,len(b)*3//4):
        mask=d.detected_at<=b.index[cut-1];p=expand(b.iloc[:cut],d.loc[mask]);pd.testing.assert_frame_equal(out.loc[mask,cols].reset_index(drop=True),p[cols].reset_index(drop=True),check_dtype=False)
    g=out.groupby(['pattern','model','geometry_status_216','geometry_status_217','geometry_reason_217','profile_strict_217','profile_balanced_217','profile_relaxed_217','context_status','lifecycle_217'],dropna=False).size().reset_index(name='candidates')
    return b,out,s,g,dict(m,phase='2.17',correction_prefix='passed two cutoffs',correction_scope='existing candidates; fixed geometry profiles; experimental flag segmentation; independent discovery pending')
