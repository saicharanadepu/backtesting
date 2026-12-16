import pandas as pd
import numpy as np
from phase2_engine import features,signals,replay,run
from phase1_ui import structure

def test_prefix():
    rng=np.random.default_rng(3); c=100+rng.normal(0,.5,300).cumsum(); f=pd.DataFrame(dict(open=c,high=c+.3,low=c-.3,close=c),index=pd.date_range('2020-01-01',periods=300,freq='15min',tz='UTC')); q=features(f); pd.testing.assert_frame_equal(q.iloc[:150],features(f.iloc[:150])); a=signals(f,q); pd.testing.assert_frame_equal(a[a.i<150].reset_index(drop=True),signals(f.iloc[:150],q.iloc[:150]).reset_index(drop=True),check_dtype=False); result=run({'setup':f,'direction':structure(f,2)},f.index[30],f.index[-1]); assert 'summary' in result

def test_stop_first():
    f=pd.DataFrame(dict(open=[100,100,100],high=[101,130,101],low=[99,80,99],close=[100]*3),index=pd.date_range('2020-01-01',periods=3,freq='15min',tz='UTC')); s=pd.DataFrame([(f.index[0],0,'early',90,1)],columns=['signal_time','i','method','stop','formation_id']); t,_=replay(f,s,f.index[0]-pd.Timedelta(minutes=1),f.index[-1]); assert t.iloc[0].outcome=='SL' and t.iloc[0].net_r<0
