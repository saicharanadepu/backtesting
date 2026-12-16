"""2.14: integrate accepted swing necklines with forward lifecycle; preserve baseline."""
import numpy as np
import pandas as pd
from phase2_geometry_recognition import run as baseline, TARGET

def integrate(b,d):
    rows=[]; idx=b.index; c=b.close.to_numpy(); h=b.high.to_numpy(); l=b.low.to_numpy()
    for r in d.itertuples():
        status=r.lifecycle_212; timing=r.confirmation_timing_212; br=r.break_at_212; fail=r.failure_at_212; ret=r.retest_at_212; source='BASELINE'; supported=r.boundary_supported_212
        if r.pattern in TARGET:
            source='SWING_NECKLINE'; br=fail=ret=pd.NaT; timing='NONE'; supported=False
            if r.geometry_status_213!='PASS': status='GEOMETRY_REJECTED'
            else:
                i=idx.searchsorted(r.detected_at); side=TARGET[r.pattern][1]; line=r.neckline_213; slope=r.neckline_slope_213
                supported=bool(i<len(b) and np.isfinite([line,slope]).all()); status='UNSUPPORTED'
                if supported:
                    stop=min(len(b),i+51); status='EXPIRED' if stop==i+51 else 'CENSORED'
                    for k in range(i,stop):
                        level=line+slope*(k-i); distance=side*(c[k]-level)
                        if pd.isna(br):
                            if distance>0: br=idx[k]; timing='AT_DETECTION' if k==i else 'AFTER_DETECTION'; status='CONFIRMED'
                        elif distance<0: fail=idx[k]; status='FAILED'; break
                        elif pd.isna(ret) and (l[k]<=level if side==1 else h[k]>=level): ret=idx[k]
        rows.append(dict(boundary_source_214=source,boundary_supported_214=supported,lifecycle_214=status,confirmation_timing_214=timing,break_at_214=br,failure_at_214=fail,retest_at_214=ret))
    return pd.concat([d.reset_index(drop=True),pd.DataFrame(rows)],axis=1)

def run(data,start,end,progress=lambda msg:None):
    b,d,s,g,m=baseline(data,start,end,progress); progress('2.14 neckline lifecycle integration'); out=integrate(b,d)
    for cut in (len(b)//2,len(b)*3//4):
        mask=d.detected_at<=b.index[cut-1]; p=integrate(b.iloc[:cut],d.loc[mask]); cols=['boundary_source_214','boundary_supported_214']; pd.testing.assert_frame_equal(out.loc[mask,cols].reset_index(drop=True),p[cols].reset_index(drop=True),check_dtype=False)
    g=out.groupby(['pattern','model','context_status','boundary_source_214','boundary_supported_214','lifecycle_214','confirmation_timing_214'],dropna=False).size().reset_index(name='candidates')
    return b,out,s,g,dict(m,phase='2.14',integration='six reversal necklines; remaining patterns unchanged',integration_prefix='boundary source/support checked at two cutoffs; outcomes are retrospective')
