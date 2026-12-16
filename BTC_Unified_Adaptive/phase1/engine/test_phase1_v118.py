import pandas as pd
import numpy as np
from phase1_v118 import challenger

def test_prefix():
    rng=np.random.default_rng(42); c=100+rng.normal(size=120).cumsum(); f=pd.DataFrame({'high':c+1,'low':c-1,'close':c},index=pd.date_range('2020',periods=120,freq='h',tz='UTC'))
    pd.testing.assert_frame_equal(challenger(f).iloc[:80],challenger(f.iloc[:80]))
