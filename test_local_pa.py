import unittest
import numpy as np
import pandas as pd
from local_price_action import MODELS, detect_price_action
from local_pa_comparison import compare_volume

class AdaptivePATests(unittest.TestCase):
    def test_all_models(self):
        rng=np.random.default_rng(42)
        c=100+np.cumsum(rng.normal(0,.4,160))
        o=np.r_[c[0],c[:-1]]
        d=pd.DataFrame(dict(timestamp=np.arange(len(c))*900,open=o,close=c,high=np.maximum(o,c)+.2,low=np.minimum(o,c)-.2,volume=rng.uniform(10,100,len(c))))
        self.assertEqual(len(MODELS),39)
        for model in MODELS:
            for side in (1,-1):
                for volume in (True,False):
                    for n in (50,80,120,160):
                        result=detect_price_action(d.iloc[:n],side,model,use_volume=volume)
                        if "Reference entry" in result:
                            e,s,t=(result[k] for k in ("Reference entry","Stop","TP2"))
                            self.assertGreater(side*(e-s),0)
                            self.assertAlmostEqual(side*(t-e),2*side*(e-s))
                            self.assertEqual(pd.Timestamp(result["Signal UTC"]).timestamp(),d.timestamp.iloc[n-1])
    def test_comparison(self):
        row=dict(setup_id="a",status="TP2",trade_direction="BUY",reference_entry=100,stop=99,tp2_price=102,net_r=1.8)
        report=compare_volume([row],[row])
        self.assertEqual(report["on"]["wins"],1)
        self.assertAlmostEqual(report["on"]["estimated_net_R"],1.8)
        self.assertEqual(report["off_only_wins"],0)

if __name__=="__main__":
    unittest.main()
