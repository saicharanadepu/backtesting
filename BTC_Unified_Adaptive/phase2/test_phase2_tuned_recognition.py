import pandas as pd
from phase2_tuned_recognition import classify,tune_context

def test_routes():
    t=pd.date_range('2020',periods=3,freq='h',tz='UTC'); q=pd.DataFrame(dict(direction=['UP','DOWN','DOWN'],regime=['TREND','REVERSAL','TREND'],internal_direction=['UP','DOWN','DOWN'],reversal_stage=['NONE','CONFIRMED_EVENT','NONE'],baseline_regime=['TREND','REVERSAL','TREND']),index=t)
    d=pd.DataFrame(dict(pattern=['Double Top','Double Top','Ascending Channel'],side=[-1,-1,0],detected_at=t))
    out=classify(d,{r:q for r in ['direction','context','setup']},{r:q for r in ['direction','context','setup']}); assert list(out.context_status)==['WATCH','MATCH','WATCH']; assert list(out.baseline_context_status)==['MISMATCH','MATCH','UNKNOWN_SIDE']

def test_prefix():
    t=pd.date_range('2020',periods=40,freq='h',tz='UTC'); f=pd.DataFrame(dict(open=100,high=101,low=99,close=100),index=t); q=pd.DataFrame(dict(direction='UP',regime='TREND',internal_direction='UP',break_event='',efficiency=.1),index=t)
    a=tune_context(f,q); pd.testing.assert_frame_equal(a.iloc[:30],tune_context(f.iloc[:30],q.iloc[:30])); assert a.regime.iloc[-1]=='RANGE'
