"""V2.18 independent causal flag challenger; frozen V2.16/17 comparisons."""
import numpy as np
import pandas as pd
from phase1_ui import structure
from phase2_pattern_correction import run as baseline, profiles
from phase2_robust_shapes import fit

FIELDS=['pattern','model','side','start','end','detected_at','pole_start','pole_end','pole_atr','retracement','upper','lower','upper_slope','lower_slope','anchors','strict','balanced','relaxed']

def discover(b, progress=lambda msg:None):
    h,l,c=(b[k].to_numpy() for k in ('high','low','close')); idx=b.index
    if not len(b):return pd.DataFrame(columns=FIELDS)
    prev=np.r_[c[0],c[:-1]]; atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14,min_periods=14).mean().to_numpy()
    events=structure(b,2).event; major=structure(b,5).event
    piv={1:[], -1:[]}; poles={1:[], -1:[]}; rows=[]; seen=set()
    for i,(ev,me) in enumerate(zip(events,major)):
        for e in ev.split():piv[1 if e.endswith('H') else -1].append(i-2)
        for e in me.split():poles[1 if e.endswith('H') else -1].append(i-5)
        if i%2000==0:progress(f'Independent flags {i}/{len(b)}')
        if i<40 or not ev or not np.isfinite(atr[i]):continue
        scale=max(atr[i],1e-9)
        for side in (1,-1):
            for peak in reversed(poles[side]):
                age=i-peak
                if age>40:break
                if age<8:continue
                key=(side,peak)
                if key in seen:continue
                origins=[k for k in poles[-side][-30:] if peak-32<=k<peak]
                if not origins:continue
                origin=min(origins,key=lambda k:l[k]) if side==1 else max(origins,key=lambda k:h[k])
                strength=h[peak]-l[origin] if side==1 else h[origin]-l[peak]
                if strength<2*scale:continue
                retr=(h[peak]-min(l[peak:i+1]) if side==1 else max(h[peak:i+1])-l[peak])/strength
                if not .05<=retr<=.8:continue
                p,q=[np.array([k for k in piv[s][-60:] if peak<=k<=i-2],dtype=int) for s in (1,-1)]
                if min(len(p),len(q))<2:continue
                u=fit(p,h[p],i,scale,1.8,.6); v=fit(q,l[q],i,scale,1.8,.6)
                if u is None or v is None:continue
                up,us=u[:2]; dn,ls=v[:2]
                if min(up-dn,up-dn-(us-ls)*age)<=0 or up-dn>strength:continue
                if side*us>=0 or side*ls>=0 or abs(us-ls)*age>1.2*scale:continue
                ps=profiles([abs(h[p]-up-us*(p-i))/scale,abs(l[q]-dn-ls*(q-i))/scale])
                if not ps['balanced']:continue
                seen.add(key); rows.append(dict(pattern='Bull Flag Continuation' if side==1 else 'Bear Flag Continuation',model='Independent swing flag',side=side,start=idx[peak],end=idx[i-2],detected_at=idx[i],pole_start=idx[origin],pole_end=idx[peak],pole_atr=strength/scale,retracement=retr,upper=up,lower=dn,upper_slope=us,lower_slope=ls,anchors=';'.join(str(idx[k]) for k in sorted(set(p)|set(q))),**ps))
    out=pd.DataFrame(rows,columns=FIELDS)
    for k in ('start','end','detected_at','pole_start','pole_end'):out[k]=pd.to_datetime(out[k],utc=True)
    return out

def run(data,start,end,progress=lambda msg:None):
    b,d,s,g,m=baseline(data,start,end,progress)
    new=discover(b,progress)
    for cut in (len(b)//2,len(b)*3//4):
        prefix=discover(b.iloc[:cut]); pd.testing.assert_frame_equal(new[new.detected_at<=b.index[cut-1]].reset_index(drop=True),prefix,check_dtype=False)
    new=new[new.detected_at.between(start+pd.Timedelta(seconds=1),end)].copy()
    # Preserve V2.16 geometry for the nine target patterns, V2.17 diagnostics unchanged.
    for k in ('geometry_status','geometry_reason','boundary_supported','lifecycle','break_at','failure_at','retest_at','timing','upper','lower','upper_slope','lower_slope'):
        d[k+'_218']=d[k+'_216']
    a=d.geometry_status_216.eq('PASS'); z=d.geometry_status_217.eq('PASS')
    d['comparison_218']=np.select([a&z,a&~z,~a&z],['RETAINED','REMOVED','NEW'],default='OTHER')
    g=d.groupby(['pattern','model','comparison_218','lifecycle_216','lifecycle_217'],dropna=False).size().reset_index(name='candidates')
    # New detections remain a separate research ledger, not silently pooled with legacy candidates.
    m=dict(m,phase='2.18',independent_discovery_prefix='passed two cutoffs',independent_flag_count=len(new),independent_accuracy=None,primary_geometry='2.16 retained; 2.17 profile diagnostics retained',independent_scope='pivot-5 pole, pivot-2 channel; experimental; no trades')
    return b,d,s,g,m,new
