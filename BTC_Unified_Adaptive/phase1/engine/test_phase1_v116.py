import numpy as np,pandas as pd
from phase1_ui import structure
from phase1_v116 import states

def test_prefix():
    i=pd.date_range('2025-01-01',periods=240,freq='h',tz='UTC'); c=100+np.sin(np.arange(240)/4)*10+np.arange(240)*.03
    f=structure(pd.DataFrame(dict(open=c,high=c+1,low=c-1,close=c),index=i),2); q=states(f)
    pd.testing.assert_frame_equal(q.iloc[:120],states(f.iloc[:120]),check_dtype=False)
    assert (q.protected_available.dropna()<=q.protected_available.dropna().index).all()


def test_shortened_warmup():
    from phase1_v116 import build
    from phase1_v113 import build as b13
    from phase1_v114 import build as b14
    from phase1_v115 import build as b15
    i=pd.date_range('2025-01-01',periods=240,freq='h',tz='UTC'); c=100+np.sin(np.arange(240)/4)*10
    f=structure(pd.DataFrame(dict(open=c,high=c+1,low=c-1,close=c),index=i),2)
    # Choose a boundary that cuts between pivot and confirmation.
    event=f[f.event.ne('')].iloc[5]; boundary=f.index.get_loc(event.pivot_close)+1
    start=i[min(2*boundary-1,len(i)-2)]
    frames={k:f for k in ('entry','setup','direction','context')}
    r={'start':int(start.timestamp()),'end_exclusive':int(i[-1].timestamp()),'pivot':2}
    extra=b13(frames,r,{}); extra.update(b14(frames,r,extra)); extra.update(b15(frames,r,extra))
    result=build(frames,r,extra,lambda _:None)
    assert 'v116_warmup.csv' in result
