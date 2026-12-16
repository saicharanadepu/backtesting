import pandas as pd
from phase2_mtf_recognition import refine,attach,lifecycle

def test_mtf():
 t=pd.date_range('2020',periods=40,freq='15min',tz='UTC'); f=pd.DataFrame(dict(open=100,high=101,low=99,close=100,last_high=101,last_low=99),index=t)
 q=pd.DataFrame(dict(direction='UP',regime='TREND',internal_direction='UP',break_event='',efficiency=.1),index=t)
 x=refine(f,q); assert x.regime.iloc[-1]=='TREND'; assert x.regime_208.iloc[-1]=='RANGE'
 pd.testing.assert_frame_equal(x.iloc[:30],refine(f.iloc[:30],q.iloc[:30]))
 d=pd.DataFrame(dict(pattern=['Bull Flag Continuation'],side=[1],detected_at=[t[30]],start=[t[20]],end=[t[29]]))
 out=attach(d,{r:q for r in ['direction','context','setup']},{r:x for r in ['direction','context','setup']}); assert out.context_status.iloc[0]=='MATCH'; assert out.context_status_208.iloc[0]=='MISMATCH'
 f.loc[t[31],'close']=102; f.loc[t[32],'close']=100
 a=lifecycle(f,out); assert a.lifecycle_status.iloc[0]=='FAILED'; assert a.observed_break_at.iloc[0]==t[31]
