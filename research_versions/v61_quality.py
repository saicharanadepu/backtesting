"""Causal formation quality and event augmentation. No retrospective representative filter."""
import numpy as np
import pandas as pd

def prepare(frame,found,check_cancel,progress=None):
    t=frame.timestamp.to_numpy(); h,l,c,o=[frame[k].to_numpy(float) for k in ('high','low','close','open')]
    prev=np.r_[c[0],c[:-1]]
    atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14).mean().to_numpy()
    rows=[]; evidence=[]; active={}
    channels={'Ascending Channel':1,'Descending Channel':-1,'Horizontal Channel':0}
    for n,r in enumerate(found.sort_values(['detected_at','start'],kind='stable').to_dict('records')):
        if n%100==0:
            check_cancel()
            if progress: progress(n,len(found))
        i=int(np.searchsorted(t,r['detected_at'])); p=sorted(set(r['swing_indices']))
        if i>=len(t) or not p or min(p)<0 or max(p)>i or not np.isfinite(atr[i]) or atr[i]<=0: continue
        a=atr[i]; first=min(p); x=np.arange(first,i+1)-i
        u=r['boundary_upper']+r['upper_slope']*x; d=r['boundary_lower']+r['lower_slope']*x
        width=u-d; parallel=abs(r['upper_slope']-r['lower_slope'])*max(1,i-first)/max(a,abs(width[-1]))
        containment=float(np.mean((c[first:i+1]<=u+.25*a)&(c[first:i+1]>=d-.25*a)))
        touches_up=sum(abs(h[j]-(r['boundary_upper']+r['upper_slope']*(j-i)))<=.5*a for j in p)
        touches_dn=sum(abs(l[j]-(r['boundary_lower']+r['lower_slope']*(j-i)))<=.5*a for j in p)
        channel=r['pattern'] in channels
        sign=channels.get(r['pattern'],0)
        slope_ok=(sign*r['upper_slope']>0 and sign*r['lower_slope']>0) if sign else max(abs(r['upper_slope']),abs(r['lower_slope']))*max(1,i-first)<=a
        basic=bool(min(width)>0 and max(p)<=i)
        loose=basic and (not channel or (r['boundary_method']=='fitted pivot trendlines' and slope_ok and parallel<=.5 and containment>=.7 and min(touches_up,touches_dn)>=2))
        strict=basic and (not channel or (loose and parallel<=.3 and containment>=.8 and min(touches_up,touches_dn)>=3))
        key=(r['pattern'],r['side']); prior=active.setdefault(key,[])
        prior[:]=[(a0,b0) for a0,b0 in prior if b0>=first]
        duplicate=any((min(max(p),b0)-max(first,a0)+1)/max(1,max(max(p),b0)-min(first,a0)+1)>=.8 for a0,b0 in prior)
        if not duplicate: prior.append((first,max(p)))
        r.update(quality_loose=loose,quality_strict=strict,overlap_online=duplicate,parallel_error=parallel,containment=containment,touches_up=touches_up,touches_down=touches_dn,original_id=n)
        evidence.append(dict(pattern=r['pattern'],detected_at=r['detected_at'],quality_loose=loose,quality_strict=strict,overlap_online=duplicate,parallel_error=parallel,containment=containment,touches_up=touches_up,touches_down=touches_dn))
        rows.append(r)
        # Neutral channel early entry: boundary rejection at detection close only.
        if channel and r['side']==0 and loose:
            for side in (1,-1):
                boundary=d[-1] if side==1 else u[-1]
                touch=l[i] if side==1 else h[i]
                if abs(touch-boundary)<=.5*a and side*(c[i]-boundary)>=.2*a and side*(c[i]-o[i])>=.2*a:
                    z=dict(r,side=side,breakout_at=None,breakout_side=None,retest_at=None,strong_retest_at=None,breakout_strength=None,event_override='Early')
                    rows.append(z)
        # Delay one or three closed bars; require price still outside projected boundary.
        if pd.notna(r['breakout_at']) and r['breakout_side'] in (1,-1):
            b=int(np.searchsorted(t,r['breakout_at'])); side=int(r['breakout_side'])
            for delay in (1,3):
                j=b+delay
                if j>=len(t): continue
                level=r['boundary_upper'] if side==1 else r['boundary_lower']; slope=r['upper_slope'] if side==1 else r['lower_slope']
                if all(side*(c[k]-(level+slope*(k-i)))>0 for k in range(b,j+1)):
                    rows.append(dict(r,side=0,breakout_at=int(t[j]),breakout_strength=None,retest_at=None,strong_retest_at=None,event_override='Delayed '+str(delay)))
    return pd.DataFrame(rows),pd.DataFrame(evidence)
