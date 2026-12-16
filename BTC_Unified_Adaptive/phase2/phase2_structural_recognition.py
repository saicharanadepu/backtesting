"""2.10 challenger: causal Phase 1 pivots and pattern-specific boundary audit."""
import numpy as np
import pandas as pd
from phase1_ui import structure
from phase2_mtf_recognition import run as baseline

NECK={'Double Top','Double Bottom','Triple Top','Triple Bottom','Head and Shoulders','Inverse Head and Shoulders'}
LINES={'Ascending Triangle','Descending Triangle','Symmetrical Triangle','Bullish Pennant','Bearish Pennant','Rising Wedge','Falling Wedge','Ascending Channel','Descending Channel','Horizontal Channel','Bullish Rectangle','Bearish Rectangle','Broadening Formation'}

def enrich(b,d,states):
    states={role:q.sort_index() for role,q in states.items()}; s=structure(b,2); idx=b.index; h=b.high.to_numpy(); l=b.low.to_numpy(); c=b.close.to_numpy()
    piv=[]
    for i,r in enumerate(s.itertuples()):
        for ev in r.event.split():
            piv.append((i,i-2,ev.endswith('H') or ev=='H'))
    ph=np.array([p[0] for p in piv],dtype=int); rows=[]; active={}
    for r in d.itertuples():
        i=idx.searchsorted(r.detected_at); a=idx.searchsorted(r.start); z=min(i,idx.searchsorted(r.end)); p=[v for v in piv[np.searchsorted(ph,a):np.searchsorted(ph,i,side='right')] if a<=v[1]<=z]; hi=[v[1] for v in p if v[2]]; lo=[v[1] for v in p if not v[2]]
        prior={}
        for role in ('context','direction','setup'):
            q=states[role]; k=q.index.searchsorted(r.start,side='left')-1; prior[role]=q.direction.iloc[k] if k>=0 else 'UNKNOWN'
        upper=(float(max(h[a:z+1])),0.); lower=(float(min(l[a:z+1])),0.); kind='UNSUPPORTED_ENVELOPE'; side=r.side
        if r.pattern in NECK:
            peaks=lo if side==1 else hi; opp=hi if side==1 else lo; need=3 if 'Triple' in r.pattern or 'Shoulders' in r.pattern else 2
            if len(peaks)>=need:
                peaks=peaks[-need:]; mid=[]
                for x,y in zip(peaks,peaks[1:]):
                    v=[k for k in opp if x<k<y]
                    if v: mid.append(max(v,key=lambda k:h[k]) if side==1 else min(v,key=lambda k:l[k]))
                if len(mid)==need-1:
                    arr=h if side==1 else l; slope=(arr[mid[-1]]-arr[mid[0]])/(mid[-1]-mid[0]) if len(mid)>1 else 0.; line=(float(arr[mid[-1]]+slope*(i-mid[-1])),float(slope));
                    if side==1: upper=line
                    else: lower=line
                    kind='PHASE1_NECKLINE'
        elif r.pattern in LINES or 'Flag Continuation' in r.pattern:
            if 'Flag Continuation' in r.pattern:
                cutoff=a+(z-a)//2; hi=[k for k in hi if k>=cutoff]; lo=[k for k in lo if k>=cutoff]
            if len(hi)>=2 and len(lo)>=2:
                def fit(points,arr):
                    slope,intercept=np.polyfit(np.array(points)-i,arr[points],1); return float(intercept),float(slope)
                upper=fit(hi,h); lower=fit(lo,l); kind='PHASE1_TRENDLINES' if upper[0]>lower[0] else 'INVALID_CROSSED_LINES'
        key=(r.pattern,r.model,side); prev=active.get(key,[]); prev=[v for v in prev if v[1]>=a]; dup=any((min(z,y)-max(a,x)+1)/max(1,max(z,y)-min(a,x)+1)>=.8 for x,y in prev); prev.append((a,z)); active[key]=prev
        br=None; fail=None; ret=None; direction=0; stop=min(len(b),i+51); status='UNSUPPORTED'
        if kind.startswith('PHASE1'):
            for k in range(i,stop):
                u=upper[0]+upper[1]*(k-i); v=lower[0]+lower[1]*(k-i)
                if u<=v: break
                if not direction:
                    cross=1 if c[k]>u else -1 if c[k]<v else 0
                    if cross and side in (0,cross): direction=cross; br=k
                else:
                    level=u if direction==1 else v
                    if direction*(c[k]-level)<0: fail=k; break
                    if ret is None and (l[k]<=level if direction==1 else h[k]>=level): ret=k
            status='FAILED' if fail is not None else 'CONFIRMED' if br is not None else 'EXPIRED' if stop==i+51 else 'CENSORED'
        rows.append(dict(boundary_model=kind,structural_upper=upper[0],structural_lower=lower[0],upper_slope=upper[1],lower_slope=lower[1],phase1_high_anchors=len(hi),phase1_low_anchors=len(lo),prior_4h=prior['context'],prior_1h=prior['direction'],prior_15m=prior['setup'],overlap_candidate_210=dup,structural_lifecycle=status,structural_break_at=idx[br] if br is not None else pd.NaT,structural_failure_at=idx[fail] if fail is not None else pd.NaT,structural_retest_at=idx[ret] if ret is not None else pd.NaT,structural_break_side=direction))
    return pd.concat([d.reset_index(drop=True),pd.DataFrame(rows)],axis=1)

def run(data,start,end,progress=lambda msg:None):
    b,d,s,g,m=baseline(data,start,end,progress); states={r:q.set_index('closed_at') for r,q in s.groupby('role')}; progress('Phase 2.10 structural boundaries'); d=enrich(b,d,states)
    g=d.groupby(['pattern','model','boundary_model','structural_lifecycle','context_status'],dropna=False).size().reset_index(name='candidates')
    return b,d,s,g,dict(m,phase='2.10',structural_model='experimental pivot neckline and trendline challenger; unsupported patterns retained; outcomes retrospective',structural_prefix='not yet validated')
