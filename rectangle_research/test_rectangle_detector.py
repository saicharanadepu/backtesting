import unittest
import pandas as pd
from rectangle_detector import detect

class TestRectangle(unittest.TestCase):
    def data(self, mode):
        idx=pd.date_range("2025-01-01",periods=35,freq="15min",tz="UTC")
        b=pd.DataFrame(dict(open=100.,high=101.,low=99.,close=100.,volume=10.),index=idx)
        p=pd.DataFrame(dict(trend="bullish",minor_high_price=float("nan"),minor_low_price=float("nan")),index=idx)
        for i,side,price in [(20,"high",103),(22,"low",97),(24,"high",103.1),(26,"low",97.1)]:
            p.loc[idx[i],f"minor_{side}_price"]=price
        if mode=="sloped":p.loc[idx[24],"minor_high_price"]=105
        if mode=="duplicate":p.loc[idx[22],"minor_low_price"]=float("nan")
        if mode in ("retest","failed","prefix"):
            b.loc[idx[27],["open","high","low","close"]]=[103,105,103,104]
            b.loc[idx[28],["open","high","low","close"]]=[104,105,103,104] if mode!="failed" else [104,104,101,102]
        if mode=="sweep":b.loc[idx[27],["open","high","low","close"]]=[100,104,99,100]
        return b,p,p,p
    def test_retest(self):
        r=detect(*self.data("retest"))
        self.assertEqual(r.event.tolist(),["rectangle_confirmed","breakout","retest"])
        self.assertEqual(r.side.tolist(),[0,1,1])
    def test_failure(self):
        self.assertEqual(detect(*self.data("failed")).event.tolist(),["rectangle_confirmed","breakout","false_breakout"])
    def test_sweep(self):
        r=detect(*self.data("sweep"));self.assertEqual(r.event.tolist(),["rectangle_confirmed","false_breakout"])
        self.assertEqual(r.side.iloc[-1],-1)
    def test_channel(self):
        self.assertTrue(detect(*self.data("sloped")).empty)
    def test_repeated_same_boundary(self):
        self.assertTrue(detect(*self.data("duplicate")).empty)
    def test_prefix(self):
        full=self.data("prefix")
        for n in range(15,36):
            part=detect(*(q.iloc[:n] for q in full))
            expected=detect(*full);expected=expected[expected["at"]<=full[0].index[n-1]].reset_index(drop=True)
            pd.testing.assert_frame_equal(part,expected,check_dtype=False)

if __name__=="__main__":unittest.main()
