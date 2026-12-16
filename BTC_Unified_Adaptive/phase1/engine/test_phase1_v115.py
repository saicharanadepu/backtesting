import numpy as np
import pandas as pd
from phase1_ui import structure
from phase1_v115 import states,build
from phase1_v113 import build as b13
from phase1_v114 import build as b14

def test_candidate():
    idx=pd.date_range('2025-01-01',periods=240,freq='h',tz='UTC'); c=100+np.sin(np.arange(240)/4)*10+np.arange(240)*.03
    f=structure(pd.DataFrame({'open':c,'high':c+1,'low':c-1,'close':c},index=idx),2)
    q=states(f); assert q.retracement.dropna().between(0,1).all(); pd.testing.assert_frame_equal(q.iloc[:120],states(f.iloc[:120]),check_dtype=False)
    frames={k:f for k in ('entry','setup','direction','context')}; r={'start':int(idx[40].timestamp()),'end_exclusive':int(idx[-1].timestamp())}; extra=b13(frames,r,{}); extra.update(b14(frames,r,extra)); assert 'v115_comparison.csv' in build(frames,r,extra)
