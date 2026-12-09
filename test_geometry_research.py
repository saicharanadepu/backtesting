import unittest
import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries
from local_geometry_optimization import confirmation_features
from local_adaptive_validation import capital_simulation
from local_geometry_validation import metrics

class ResearchTests(unittest.TestCase):
    def candles(self):
        n=100
        return pd.DataFrame(dict(timestamp=np.arange(n)*900,open=np.full(n,100.),high=np.full(n,101.),low=np.full(n,99.),close=np.full(n,100.),volume=np.arange(n)+100.))

    def test_confirmation_prefix_invariance(self):
        f=self.candles()
        prefix=confirmation_features(f.iloc[:60])
        changed=f.copy()
        changed.loc[60:,["close","high","volume"]]=10000.
        pd.testing.assert_frame_equal(prefix,confirmation_features(changed).iloc[:60])

    def test_next_open_and_stop_first(self):
        f=self.candles()
        f.loc[31,["high","low"]]=[110.,90.]
        found=pd.DataFrame([dict(pattern="Test",detected_at=27000,side=1,breakout_at=np.nan,breakout_side=0,breakout_strength="",retest_at=np.nan,strong_retest_at=np.nan,swing_indices=[25,30],start=22500,geometry_score=.8)])
        x=simulate_entries(f,found).iloc[0]
        self.assertEqual(x.entry_at,27900)
        self.assertEqual(x.status,"SL")
        self.assertLess(x.net_r,-1)

    def test_censored_excluded(self):
        g=pd.DataFrame(dict(status=["TP","SL","CENSORED"],net_r=[2.,-1.,np.nan],exit_at=[1,2,3]))
        self.assertEqual(metrics(g)["closed"],2)
        self.assertEqual(metrics(g)["net_r"],1.)

    def test_portfolio_overlap(self):
        g=pd.DataFrame([dict(candidate_id=i,entry_at=a,exit_at=b,status="TP",net_r=2.,entry=100.,sl=99.) for i,a,b in [(0,1,5),(1,2,4),(2,6,8)]])
        x=capital_simulation(g)
        self.assertEqual(len(x),2)
        self.assertAlmostEqual(x.balance.iloc[-1],104.04)

    def test_open_position_blocks_later_entries(self):
        g=pd.DataFrame([dict(candidate_id=0,entry_at=1,exit_at=10,status="CENSORED",net_r=np.nan,entry=100.,sl=99.),dict(candidate_id=1,entry_at=2,exit_at=4,status="TP",net_r=2.,entry=100.,sl=99.)])
        self.assertTrue(capital_simulation(g).empty)

    def test_pattern_prefix_invariance(self):
        from local_pattern_geometry import scan_geometry
        rng=np.random.default_rng(42)
        c=100+np.cumsum(rng.normal(0,.8,350))
        f=pd.DataFrame(dict(timestamp=np.arange(len(c))*900,open=c-.1,high=c+.5,low=c-.5,close=c,volume=100.))
        prefix=scan_geometry(f.iloc[:250])
        full=scan_geometry(f)
        cols=["pattern","side","detected_at","start","end","geometry_score","boundary_upper","boundary_lower"]
        self.assertGreater(len(prefix),0)
        pd.testing.assert_frame_equal(prefix[cols].reset_index(drop=True),full.loc[full.detected_at<f.timestamp.iloc[250],cols].reset_index(drop=True),check_dtype=False)

if __name__=="__main__":
    unittest.main()
