import unittest
import pandas as pd
from flag_swing_identity import dedup
from test_flag_identity_challenger import TestFlagIdentity
class TestSwingIdentity(unittest.TestCase):
    def data(self):
        t,b,p=TestFlagIdentity().data()
        b['atr']=1.;b['micro_threshold']=.8
        s=pd.DataFrame({f'{scale}_{side}_origin':pd.Series(pd.NaT,index=t,dtype='datetime64[ns, UTC]') for scale in ('micro','minor') for side in ('high','low')})
        return t,b,p,s
    def test_same_structure(self):
        t,b,p,s=self.data();k,d=dedup(p,b,s)
        self.assertEqual(len(k),1)
    def test_adaptive_pullback_preserved(self):
        t,b,p,s=self.data();b.loc[t[4],'close']=6
        k,d=dedup(p,b,s);self.assertEqual(len(k),2)
    def test_scale_adapts(self):
        t,b,p,s=self.data();b.loc[t[4],'close']=6;b['atr']=2
        k,d=dedup(p,b,s);self.assertEqual(len(k),1)
    def test_missing_threshold_preserved(self):
        t,b,p,s=self.data();b.loc[t[4],'micro_threshold']=float('nan')
        k,d=dedup(p,b,s);self.assertEqual(len(k),2)
if __name__=='__main__':unittest.main()
