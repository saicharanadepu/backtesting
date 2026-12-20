import unittest
import pandas as pd
from rectangle_r008 import advance_maturity,Rules

class TestMaturity(unittest.TestCase):
    def setup(self):
        t=pd.date_range('2025-01-01',periods=12,freq='15min',tz='UTC')
        b=pd.DataFrame({'close':[98,102,98,102,98,102,98,102,98,102,98,102]},index=t)
        r=dict(upper=103.,lower=97.,touches={'high':2,'low':2},last_origin=t[0],last_side='low',touch_log=[],maturity_at=None)
        return t,b,r
    def test_matures_only_following_two_reactions(self):
        t,b,r=self.setup()
        first=(t[1],'high',103.,t[2],'micro')
        self.assertFalse(advance_maturity(r,[first],b,2,t[2],Rules()))
        self.assertEqual(r['touches'],{'high':3,'low':2})
        second=(t[4],'low',97.,t[5],'minor')
        self.assertTrue(advance_maturity(r,[second],b,2,t[5],Rules()))
        self.assertEqual(r['maturity_at'],t[5])
        self.assertEqual((r['lower'],r['upper']),(97.,103.))
    def test_cross_scale_duplicates(self):
        t,b,r=self.setup()
        a=(t[1],'high',103.,t[2],'micro')
        z=(t[1],'high',103.,t[2],'minor')
        self.assertFalse(advance_maturity(r,[a,z],b,2,t[2],Rules()))
        self.assertEqual(r['touches']['high'],3)
    def test_same_side_not_independent(self):
        t,b,r=self.setup()
        events=[(t[1],'high',103.,t[3],'micro'),(t[2],'high',103.,t[3],'minor')]
        advance_maturity(r,events,b,2,t[3],Rules())
        self.assertEqual(r['touches']['high'],3)
    def test_interior_not_a_boundary_reaction(self):
        t,b,r=self.setup()
        advance_maturity(r,[(t[1],'high',101.,t[2],'micro')],b,2,t[2],Rules())
        self.assertEqual(r['touches'],{'high':2,'low':2})
    def test_old_origin_does_not_rewrite_state(self):
        t,b,r=self.setup()
        r['last_origin']=t[4]
        advance_maturity(r,[(t[1],'high',103.,t[5],'minor')],b,2,t[5],Rules())
        self.assertEqual(r['touches'],{'high':2,'low':2})
    def test_ambiguous_same_origin_ignored(self):
        t,b,r=self.setup()
        advance_maturity(r,[(t[1],'high',103.,t[2],'micro'),(t[1],'low',97.,t[2],'minor')],b,2,t[2],Rules())
        self.assertEqual(r['touches'],{'high':2,'low':2})
if __name__=='__main__':unittest.main()
