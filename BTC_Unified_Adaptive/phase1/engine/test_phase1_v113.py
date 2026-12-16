import numpy as np
import pandas as pd
from phase1_ui import structure
from phase1_v113 import states,build

def test_prefix_and_mapping():
    idx=pd.date_range('2025-01-01',periods=240,freq='h',tz='UTC'); c=100+np.sin(np.arange(240)/4)*10+np.arange(240)*.03
    f=structure(pd.DataFrame({'open':c,'high':c+1,'low':c-1,'close':c},index=idx),2)
    q=states(f); assert q.anchor_price.notna().any(); pd.testing.assert_frame_equal(q.iloc[:120],states(f.iloc[:120]),check_dtype=False)
    r={'start':int(idx[40].timestamp()),'end_exclusive':int(idx[-1].timestamp())}; out=build({k:f for k in ('entry','setup','direction','context')},r,{}); assert 'v113_parent_mapping.csv' in out
