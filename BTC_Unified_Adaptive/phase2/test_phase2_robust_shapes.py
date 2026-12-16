import numpy as np
from phase2_robust_shapes import fit

def test_outlier():
    p=np.arange(6); y=100+2*p.astype(float); y[3]+=20
    r=fit(p,y,5,1,1.25,.7)
    assert r is not None and abs(r[1]-2)<1e-8 and len(r[2])==5

def test_insufficient():
    assert fit(np.array([1]),np.array([10]),2,1,1,.7) is None
