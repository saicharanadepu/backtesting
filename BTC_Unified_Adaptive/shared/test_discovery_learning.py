import unittest
import numpy as np
import pandas as pd
from research_versions.discovery_learning import predict,trailing
class LearningTests(unittest.TestCase):
    def test_future_labels_excluded(self):
        x=pd.DataFrame({'exit_at':np.arange(80),'trend':np.arange(80)%2,'net_r':np.where(np.arange(80)%2,2.,-1.)})
        q=pd.DataFrame({'trend':[0,1]})
        for mode in ('logistic','similarity'):
            a=predict(x,q,60,1,mode); x2=x.copy(); x2.loc[x2.exit_at>=60,'net_r']=100
            np.testing.assert_allclose(a,predict(x2,q,60,1,mode)); self.assertGreater(a[1],a[0])
    def test_trail_next_bar(self):
        f=pd.DataFrame({'timestamp':[0,1,2],'open':[100,102,101],'high':[103,103,102],'low':[99,101,99],'close':[102,102,100]})
        q=pd.DataFrame([dict(entry_at=0,exit_at=2,entry=100,sl=98,tp=106,side=1,exit_price=100,net_r=0,status='TIMEOUT')])
        r=trailing(q,f,1,0,0); self.assertEqual(r.iloc[0].exit_at,2); self.assertEqual(r.iloc[0].exit_price,100)
