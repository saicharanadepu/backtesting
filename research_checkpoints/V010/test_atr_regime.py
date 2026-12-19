import unittest
import pandas as pd
import numpy as np
from atr_regime import atr_ratio,eligible,parent_variant
class TestATR(unittest.TestCase):
    def test_bands(self):
        for r,m in [(0.79,'low'),(.8,'normal'),(1.25,'normal'),(1.26,'high')]:
            self.assertEqual([mode for mode in ('low','normal','high') if eligible('Double Bottom',mode,r,1)], [m])
    def test_pattern(self):
        self.assertTrue(eligible('Double Bottom','pattern',.7,2))
        self.assertFalse(eligible('Bull Flag Continuation','pattern',.7,1))
        self.assertTrue(eligible('Bear Flag Continuation','pattern',1.4,1))
        self.assertFalse(eligible('Double Bottom','pattern',1.4,1))
    def test_dual(self):
        self.assertFalse(eligible('Bull Flag Continuation','dual',1,2))
        self.assertTrue(eligible('Bull Flag Continuation','dual',1,1))
        self.assertFalse(eligible('Double Bottom','dual',1,float('nan')))
    def test_missing(self):
        for m in ('low','normal','high','pattern','dual'):
            self.assertFalse(eligible('Double Bottom',m,float('nan'),1))
            self.assertFalse(eligible('Double Bottom',m,0,1))
    def test_prefix(self):
        close=pd.Series(np.linspace(100,130,150))
        f=pd.DataFrame({'close':close,'high':close+1,'low':close-1})
        v=atr_ratio(f,24)
        self.assertTrue(v.iloc[:37].isna().all())
        for n in [40,75,100,150]:
            pd.testing.assert_series_equal(v.iloc[:n],atr_ratio(f.iloc[:n],24))
    def test_parent(self):
        self.assertEqual(parent_variant('BF-L01','watch'),'regime_nonconflict_watch')
        self.assertEqual(parent_variant('BEF-L01','baseline'),'baseline')
