import numpy as np
import pandas as pd
from phase2_complete_recognition import enrich, CAUSAL

def test_event_boundaries_and_prefix():
    t=pd.date_range('2020',periods=100,freq='15min',tz='UTC'); c=100+np.sin(np.arange(100)); b=pd.DataFrame(dict(open=c,high=c+1,low=c-1,close=c),index=t)
    q=pd.DataFrame(dict(direction='UP'),index=t); states={r:q for r in ('context','direction','setup')}
    names=['Accumulation Breakout','Bear Trap','Resistance to Support Flip','Bull Flag Continuation','Rounded Bottom','Equal Highs','Diamond Top','Liquidity Sweep Reversal']
    d=pd.DataFrame([dict(pattern=n,model='Legacy geometry',side=1,start=t[10],end=t[40],detected_at=t[40]) for n in names]); a=enrich(b,d,states); p=enrich(b.iloc[:41],d,{r:q.iloc[:41] for r in states}); pd.testing.assert_frame_equal(a[CAUSAL],p[CAUSAL]); assert a.boundary_supported_211.iloc[:-1].all(); assert not a.boundary_supported_211.iloc[-1]; assert a.upper_211.iloc[0]==b.high.iloc[20:40].max()
