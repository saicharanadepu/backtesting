import numpy as np
from phase2_pattern_correction import profiles,pole

def test_nested():
    rng=np.random.default_rng(17)
    for _ in range(100):
        p=profiles([rng.uniform(0,3,10),rng.uniform(0,3,10)])
        assert not p['strict'] or p['balanced']
        assert not p['balanced'] or p['relaxed']

def test_pole():
    h=np.array([10,12,15,14]);l=h-1
    assert pole(h,l,2,1,2)==(3.,0)
