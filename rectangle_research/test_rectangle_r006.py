import unittest
import pandas as pd
from rectangle_r006 import candidate, Rules, detect
class TestR006(unittest.TestCase):
    def data(self):
        t=pd.date_range('2025-01-01',periods=10,freq='15min',tz='UTC')
        b=pd.DataFrame({'open':[100]*10,'high':[101,103,101,101,103,101,101,101,101,101],
                        'low':[99,99,99,97,99,99,97,99,99,99],'close':[100,102,100,98,102,100,98,100,100,100],'volume':[10]*10},index=t)
        a=[(t[1],'high',103.,t[2],'minor'),(t[3],'low',97.,t[4],'micro'),(t[4],'high',103.,t[5],'micro'),(t[6],'low',97.,t[7],'minor')]
        return t,b,a
    def test_valid(self):
        t,b,a=self.data();self.assertIsNotNone(candidate(a,b,2,t[7],Rules()))
    def test_confirmation_needed(self):
        t,b,a=self.data();self.assertIsNone(candidate(a[:-1],b,2,t[6],Rules()))
    def test_sloping(self):
        t,b,a=self.data();a[2]=(t[4],'high',105.,t[5],'micro')
        self.assertIsNone(candidate(a,b,2,t[7],Rules()))
    def test_duplicate(self):
        t,b,a=self.data();self.assertIsNone(candidate([a[0],a[0],a[1],a[2]],b,2,t[5],Rules()))
    def test_broken_before_confirmation(self):
        t,b,a=self.data();b.loc[t[7],'close']=104
        self.assertIsNone(candidate(a,b,2,t[7],Rules()))
    def test_three_touch_requires_six_anchors(self):
        t,b,a=self.data();self.assertIsNone(candidate(a,b,2,t[7],Rules(touches_per_side=3)))
    def test_asymmetric_duration(self):
        t,b,a=self.data();self.assertIsNone(candidate(a,b,2,t[7],Rules(max_leg_time_fraction=.25)))
    def test_range_drift_filter(self):
        t,b,a=self.data();self.assertIsNone(candidate(a,b,2,t[7],Rules(min_half_occupancy=.49)))
if __name__=='__main__':unittest.main()
