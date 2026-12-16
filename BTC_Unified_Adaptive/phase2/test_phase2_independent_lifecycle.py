from types import SimpleNamespace
import pandas as pd
from phase2_independent_lifecycle import observe,enrich

def fixture():
    idx=pd.date_range('2020-01-01',periods=60,freq='15min',tz='UTC'); c=[9,9,11]+[11]*57
    b=pd.DataFrame(dict(close=c,high=[x+.2 for x in c],low=[x-.2 for x in c]),index=idx)
    r=SimpleNamespace(detected_at=idx[3],end=idx[1],side=1,upper=10,lower=8,upper_slope=0,lower_slope=0)
    return b,r

def test_before_detection():
    b,r=fixture(); o=observe(b,r);assert o['break_timing']=='BEFORE_DETECTION' and o['lifecycle']=='CONFIRMED'
def test_failure():
    b,r=fixture();b.iloc[4,b.columns.get_loc('close')]=9;assert observe(b,r)['lifecycle']=='FAILED'
def test_censored():
    b,r=fixture();assert observe(b.iloc[:10],r)['lifecycle']=='CENSORED'
