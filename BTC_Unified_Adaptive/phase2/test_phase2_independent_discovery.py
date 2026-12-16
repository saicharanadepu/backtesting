import numpy as np
import pandas as pd
from phase2_independent_discovery import discover
from phase2_pattern_correction import profiles

def test_prefix():
    rng=np.random.default_rng(18); c=100+np.cumsum(rng.normal(0,1,600)); b=pd.DataFrame(dict(open=c,high=c+.5,low=c-.5,close=c),index=pd.date_range('2020-01-01',periods=len(c),freq='15min',tz='UTC'))
    a=discover(b); z=discover(b.iloc[:400]); pd.testing.assert_frame_equal(a[a.detected_at<=b.index[399]].reset_index(drop=True),z,check_dtype=False)

def test_nested():
    p=profiles([np.array([0.,.7,1.]),np.array([0.,.7,1.])]); assert not p['strict'] or p['balanced']; assert not p['balanced'] or p['relaxed']
