import zipfile, pandas as pd
from phase1_v119 import build,dimensions
from phase1_v117 import read

def test_dimensions():
    d=pd.DataFrame(dict(role=['context'],confirmed_at=['2020-01-01'],v116=['DOWN'],candidate_direction=['SIDEWAYS'],condition=['TREND'],external_event=['']))
    q=dimensions(d); assert q.structure_direction.iloc[0]=='DOWN'; assert q.market_regime.iloc[0]=='SIDEWAYS'

def test_prefix():
    d=pd.DataFrame(dict(role=['entry']*2,confirmed_at=['2020-01-01','2020-01-02'],v116=['DOWN','UP'],candidate_direction=['UP','DOWN'],condition=['TREND']*2,external_event=['','']))
    pd.testing.assert_frame_equal(dimensions(d).iloc[:1],dimensions(d.iloc[:1]))
