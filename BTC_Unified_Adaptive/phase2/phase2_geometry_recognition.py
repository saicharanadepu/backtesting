"""2.13 causal swing-shape challenger for reversal formations; legacy candidates retained."""
import numpy as np
import pandas as pd
from phase1_ui import structure
from phase2_correctness_recognition import run as baseline

TARGET={'Double Top':(2,-1,False),'Double Bottom':(2,1,False),'Triple Top':(3,-1,False),'Triple Bottom':(3,1,False),'Head and Shoulders':(3,-1,True),'Inverse Head and Shoulders':(3,1,True)}

def geometry(b,d):
    s=structure(b,2); idx=b.index; h=b.high.to_numpy(); l=b.low.to_numpy(); c=b.close.to_numpy(); atr=pd.Series(h-l).rolling(14,min_periods=1).mean().to_numpy(); piv={True:[],False:[]}
    for i,e in enumerate(s.event):
        for ev in e.split(): piv[ev.endswith('H')].append(i-2)
    piv={k:np.array(v,dtype=int) for k,v in piv.items()}; rows=[]
    for r in d.itertuples():
        result=dict(geometry_status_213='NOT_EVALUATED',geometry_reason_213='CHALLENGER_NOT_IMPLEMENTED',neckline_213=np.nan,neckline_slope_213=np.nan,anchor_count_213=0,anchor_times_213='',geometry_stage_213='UNKNOWN')
        if r.pattern in TARGET:
            n,side,head=TARGET[r.pattern]; i=idx.searchsorted(r.detected_at); a=idx.searchsorted(r.start); z=min(i-2,idx.searchsorted(r.end)); p=piv[side==-1]; q=piv[side==1]; p=p[np.searchsorted(p,a):np.searchsorted(p,z,side='right')]; arr=h if side==-1 else -l; opp=l if side==-1 else -h; scale=max(atr[i],1e-9); reason='INSUFFICIENT_CONFIRMED_PEAKS'
            for j in range(len(p)-n,-1,-1):
                peaks=p[j:j+n]; mids=[]
                for x,y in zip(peaks,peaks[1:]):
                    candidates=q[np.searchsorted(q,x,side='right'):np.searchsorted(q,y)];
                    if len(candidates): mids.append(candidates[np.argmin(opp[candidates])])
                if len(mids)!=n-1: reason='MISSING_INTERVENING_SWING'; continue
                vals=arr[peaks]; shoulders=vals[[0,-1]] if head else vals
                if np.ptp(shoulders)>1.5*scale: reason='UNEQUAL_PEAKS'; continue
                if head and vals[1]-max(shoulders)<.5*scale: reason='HEAD_NOT_PROMINENT'; continue
                if min(vals)-max(opp[mids])<scale: reason='INSUFFICIENT_DEPTH'; continue
                slope=(opp[mids[-1]]-opp[mids[0]])/(mids[-1]-mids[0]) if len(mids)>1 else 0.; line=opp[mids[-1]]+slope*(i-mids[-1]); line*= -side; slope*= -side
                result.update(geometry_status_213='PASS',geometry_reason_213='SWING_SHAPE_VALID',neckline_213=line,neckline_slope_213=slope,anchor_count_213=n+len(mids),anchor_times_213=';'.join(str(idx[k]) for k in sorted(list(peaks)+mids)),geometry_stage_213='ALREADY_BROKEN' if side*(c[i]-line)>0 else 'FORMING'); break
            else: result.update(geometry_status_213='REJECT',geometry_reason_213=reason)
        rows.append(result)
    return pd.concat([d.reset_index(drop=True),pd.DataFrame(rows)],axis=1)

def run(data,start,end,progress=lambda msg:None):
    b,d,s,g,m=baseline(data,start,end,progress); progress('2.13 causal swing geometry'); out=geometry(b,d); cols=[x for x in out if x.endswith('_213')]
    for cut in (len(b)//2,len(b)*3//4):
        mask=d.detected_at<=b.index[cut-1]; p=geometry(b.iloc[:cut],d.loc[mask]); pd.testing.assert_frame_equal(out.loc[mask,cols].reset_index(drop=True),p[cols].reset_index(drop=True),check_dtype=False)
    g=out.groupby(['pattern','model','geometry_status_213','geometry_reason_213','geometry_stage_213','context_status'],dropna=False).size().reset_index(name='candidates')
    return b,out,s,g,dict(m,phase='2.13',geometry='six reversal pattern candidate shape challenger; remaining patterns not evaluated; no independent discovery or accuracy claim',geometry_prefix='passed two cutoffs')
