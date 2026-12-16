"""2.15 experimental causal trendline shape challenger and lifecycle integration."""
import numpy as np
import pandas as pd
from phase1_ui import structure
from phase2_integrated_geometry import run as baseline
TARGET={'Bull Flag Continuation':('flag',1),'Bear Flag Continuation':('flag',-1),'Bullish Pennant':('pennant',1),'Bearish Pennant':('pennant',-1),'Ascending Triangle':('triangle',1),'Descending Triangle':('triangle',-1),'Symmetrical Triangle':('triangle',0),'Rising Wedge':('wedge',-1),'Falling Wedge':('wedge',1)}

def shape(kind,side,upper,lower,scale,span,impulse):
    u,us=upper; l,ls=lower; a=max(scale,1e-9); du=us*span/a; dl=ls*span/a; width=u-l; old=width-(us-ls)*span
    if width<=0 or old<=0: return 'CROSSED_LINES'
    converges=width<.85*old
    if kind=='flag': ok=side*impulse>=2*a and side*du<-.15 and side*dl<-.15 and abs(du-dl)<=.8 and width<=abs(impulse)
    elif kind=='pennant': ok=side*impulse>=2*a and du<-.15 and dl>.15 and converges
    elif kind=='triangle': ok=converges and (abs(du)<=.6 and dl>.3 if side==1 else abs(dl)<=.6 and du<-.3 if side==-1 else du<-.15 and dl>.15)
    else: ok=converges and (du>.15 and dl>du if side==-1 else dl<-.15 and du<dl)
    return 'PASS' if ok else 'SHAPE_OR_IMPULSE_MISMATCH'

def expand(b,d):
    idx=b.index; h=b.high.to_numpy(); l=b.low.to_numpy(); c=b.close.to_numpy(); scale=pd.Series(h-l).rolling(14,min_periods=1).mean().to_numpy(); s=structure(b,2); piv={True:[],False:[]}
    for i,e in enumerate(s.event):
        for ev in e.split():
            if i>=2:piv[ev.endswith('H')].append(i-2)
    piv={k:np.array(v,dtype=int) for k,v in piv.items()}; rows=[]
    for r in d.itertuples():
        result=dict(geometry_status_215='NOT_EVALUATED',geometry_reason_215='',upper_215=np.nan,lower_215=np.nan,upper_slope_215=np.nan,lower_slope_215=np.nan,anchors_215='',boundary_supported_215=r.boundary_supported_214,lifecycle_215=r.lifecycle_214,break_at_215=r.break_at_214,failure_at_215=r.failure_at_214,retest_at_215=r.retest_at_214,timing_215=r.confirmation_timing_214)
        if r.pattern in TARGET:
            kind,side=TARGET[r.pattern]; i=idx.searchsorted(r.detected_at); a=idx.searchsorted(r.start); z=min(i-2,idx.searchsorted(r.end)); result.update(geometry_status_215='REJECT',geometry_reason_215='INSUFFICIENT_ANCHORS',boundary_supported_215=False,lifecycle_215='GEOMETRY_REJECTED',break_at_215=pd.NaT,failure_at_215=pd.NaT,retest_at_215=pd.NaT,timing_215='NONE')
            p,q=[v[np.searchsorted(v,a):np.searchsorted(v,z,side='right')] for v in (piv[True],piv[False])]
            if i<len(b) and len(p)>=2 and len(q)>=2:
                us,u=np.polyfit(p-i,h[p],1); ls,v=np.polyfit(q-i,l[q],1); span=max(1,i-min(p[0],q[0])); impulse=c[a]-c[max(0,a-12)]; reason=shape(kind,side,(u,us),(v,ls),scale[i],span,impulse)
                if max(np.max(abs(h[p]-(u+us*(p-i)))),np.max(abs(l[q]-(v+ls*(q-i)))))>1.0*scale[i]:reason='POOR_LINE_FIT'
                result.update(geometry_reason_215=reason,upper_215=u,lower_215=v,upper_slope_215=us,lower_slope_215=ls,anchors_215=';'.join(str(idx[k]) for k in sorted(set(p)|set(q))))
                if reason=='PASS':
                    result.update(geometry_status_215='PASS',boundary_supported_215=True); stop=min(len(b),i+51); status='EXPIRED' if stop==i+51 else 'CENSORED'; direction=0
                    for k in range(i,stop):
                        up=u+us*(k-i); dn=v+ls*(k-i)
                        if not direction:
                            if up<=dn:status='BOUNDARY_CROSSED';break
                            direction=1 if side in (0,1) and c[k]>up else -1 if side in (0,-1) and c[k]<dn else 0
                            if direction:result.update(break_at_215=idx[k],timing_215='AT_DETECTION' if k==i else 'AFTER_DETECTION');status='CONFIRMED'
                        else:
                            level=up if direction==1 else dn
                            if direction*(c[k]-level)<0:result['failure_at_215']=idx[k];status='FAILED';break
                            if pd.isna(result['retest_at_215']) and (l[k]<=level if direction==1 else h[k]>=level):result['retest_at_215']=idx[k]
                    result['lifecycle_215']=status
        rows.append(result)
    return pd.concat([d.reset_index(drop=True),pd.DataFrame(rows)],axis=1)

def run(data,start,end,progress=lambda msg:None):
    b,d,s,g,m=baseline(data,start,end,progress);progress('2.15 nine-pattern shape and lifecycle challenger');out=expand(b,d);cols=['geometry_status_215','geometry_reason_215','upper_215','lower_215','upper_slope_215','lower_slope_215','anchors_215','boundary_supported_215']
    for cut in (len(b)//2,len(b)*3//4):
        mask=d.detected_at<=b.index[cut-1];p=expand(b.iloc[:cut],d.loc[mask]);pd.testing.assert_frame_equal(out.loc[mask,cols].reset_index(drop=True),p[cols].reset_index(drop=True),check_dtype=False)
    g=out.groupby(['pattern','model','geometry_status_215','geometry_reason_215','context_status','lifecycle_215'],dropna=False).size().reset_index(name='candidates')
    return b,out,s,g,dict(m,phase='2.15',shape_expansion='nine additional candidate validators; no independent discovery',shape_prefix='passed two cutoffs',shape_thresholds='experimental')
