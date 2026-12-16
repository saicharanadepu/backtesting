import numpy as np
import pandas as pd
from phase1_ui import structure
from phase2_contextual import run,allowed,CATALOG

def test_routing():
    assert len(CATALOG)==39
    assert allowed('continuation',1,'UP','PULLBACK','TREND','Early')
    assert not allowed('continuation',-1,'UP','TREND','TREND','Early')
    assert allowed('reversal',-1,'DOWN','REVERSAL','TREND','Retest')
    assert not allowed('reversal',-1,'DOWN','TREND','TREND','Retest')
    assert not allowed('breakout',1,'UP','RANGE','RANGE','Early')
    assert not allowed('phase3_deferred',1,'UP','REVERSAL','RANGE','Early')

def test_integrated():
    rng=np.random.default_rng(5); idx=pd.date_range('2020-01-01',periods=3600,freq='5min',tz='UTC'); c=100+rng.normal(0,.3,len(idx)).cumsum(); f=pd.DataFrame(dict(open=c,high=c+.2,low=c-.2,close=c),index=idx); frames={}
    for role,m in [('entry',5),('setup',15),('direction',60),('context',240)]:
        b=f.resample(f'{m}min',label='right',closed='right').agg(dict(open='first',high='max',low='min',close='last')); frames[role]=structure(b,2)
    r=run(frames,idx[1000],idx[-1]); assert len(r['catalog'])==39; assert len(r['trades'])>0
    for x in r['trades'].itertuples():
        assert allowed(x.group,x.side,x.direction,x.regime,x.setup_regime,x.method)
        assert x.entry_at>=x.signal_at and x.side*(x.entry-x.sl)>0
    p=r['portfolio']; assert (p.entry_at.iloc[1:].to_numpy()>p.exit_at.iloc[:-1].to_numpy()).all()
