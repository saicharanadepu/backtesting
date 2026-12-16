import pandas as pd
import numpy as np
from phase2_recognition import detect,metrics,review_windows

def test_prefix():
    rng=np.random.default_rng(5); c=100+np.cumsum(rng.normal(0,.4,200)); b=pd.DataFrame(dict(open=c,high=c+.2,low=c-.2,close=c),index=pd.date_range('2020-01-01',periods=200,freq='15min',tz='UTC')); d=detect(b); pd.testing.assert_frame_equal(d[d.detected_at<=b.index[119]].reset_index(drop=True),detect(b.iloc[:120])); w=review_windows(b,d,b.index[0],b.index[-1]); assert w.detected.sum()==len(d)
def test_metrics():
    q=pd.DataFrame([dict(complete=True,tp=8,fp=2,fn=4),dict(complete=False,tp=100,fp=0,fn=0)]); m=metrics(q); assert m['precision']==.8 and m['recall']==8/12
    assert metrics(q.iloc[:0])['precision'] is None
