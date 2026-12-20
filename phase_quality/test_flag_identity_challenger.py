import unittest
import pandas as pd
from flag_identity_challenger import dedup
class TestFlagIdentity(unittest.TestCase):
    def data(self):
        t=pd.date_range('2025-01-01',periods=6,freq='15min',tz='UTC')
        b=pd.DataFrame(dict(high=[9,10,9,9,9,9],low=[6,6,5,6,6,6],close=[7]*6),index=t)
        p=pd.DataFrame([dict(pattern='Bull Flag Continuation',side=1,upper=10,lower=5,start=t[0],end=t[3],detected_at=t[3],review_id=1),dict(pattern='Bull Flag Continuation',side=1,upper=10,lower=5,start=t[1],end=t[4],detected_at=t[4],review_id=2)])
        return t,b,p
    def test_exact_anchor_repeat(self):
        t,b,p=self.data();k,d=dedup(p,b)
        self.assertEqual(k.review_id.tolist(),[1]);self.assertEqual(d.review_id.tolist(),[2])
    def test_new_high_anchor_ambiguity_kept(self):
        t,b,p=self.data();b.loc[t[4],'high']=10;k,d=dedup(p,b)
        self.assertEqual(len(k),2);self.assertTrue(d.empty)
    def test_closing_break_resets(self):
        t,b,p=self.data();b.loc[t[4],'close']=11;b.loc[t[4],'high']=12;k,d=dedup(p,b)
        self.assertEqual(len(k),2);self.assertTrue(d.empty)
    def test_other_patterns_unchanged(self):
        t,b,p=self.data();p['pattern']='Double Top';k,d=dedup(p,b)
        self.assertEqual(len(k),2);self.assertTrue(d.empty)
if __name__=='__main__':unittest.main()
