import pandas as pd
from phase2_combined_recognition import attach_context

def test_causal_routing():
    t=pd.date_range('2020-01-01',periods=3,freq='h',tz='UTC')
    q=pd.DataFrame({'direction':['UP','DOWN','DOWN'],'regime':['TREND','TREND','RANGE']},index=t)
    d=pd.DataFrame({'pattern':['Bull Flag Continuation']*3,'side':[1]*3,'detected_at':[t[0]+pd.Timedelta(minutes=15),t[1],t[2]]})
    out=attach_context(d,{r:q for r in ['direction','context','setup']})
    assert list(out.context_status)==['MATCH','MISMATCH','MISMATCH']
    assert out.direction_closed_at.iloc[0]==t[0]
