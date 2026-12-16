import pandas as pd
import numpy as np
from phase2_structural_recognition import enrich

def test_neckline_and_prefix():
    t=pd.date_range('2020',periods=24,freq='15min',tz='UTC')
    c=np.array([100,102,105,110,105,102,98,102,105,110,105,102,101,97,96,95,94,93,92,91,90,89,88,87],float)
    b=pd.DataFrame(dict(open=c,high=c+1,low=c-1,close=c),index=t)
    d=pd.DataFrame([dict(pattern='Double Top',model='Legacy geometry',side=-1,start=t[0],end=t[11],detected_at=t[12])])
    q=pd.DataFrame(dict(direction='UP'),index=t); states={r:q for r in ('context','direction','setup')}
    a=enrich(b,d,states); p=enrich(b.iloc[:13],d,states)
    assert a.boundary_model.iloc[0]=='PHASE1_NECKLINE'
    assert a.structural_lower.iloc[0]==97
    assert a.structural_break_at.iloc[0]==t[14]
    cols=['boundary_model','structural_upper','structural_lower','upper_slope','lower_slope','phase1_high_anchors','phase1_low_anchors','prior_4h','prior_1h','prior_15m']
    pd.testing.assert_frame_equal(a[cols],p[cols])
