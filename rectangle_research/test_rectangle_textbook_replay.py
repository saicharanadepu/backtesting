import unittest
import pandas as pd
from rectangle_textbook_replay import execute,Config
class TestTextbook(unittest.TestCase):
    def data(self):
        i=pd.date_range('2025-01-01',periods=3,freq='5min',tz='UTC')
        x=pd.DataFrame(dict(open=[105.,105.,108.],high=[105.,111.,109.],low=[105.,104.5,107.],close=[105.,110.,108.]),index=i)
        s=pd.DataFrame([dict(stage='breakout',maturity='developing',model='textbook',rectangle_id='A',side=1,decision=i[0],entry_index=1,stop=103.,lower=100.,upper=105.)])
        return x,s,{('breakout','developing','textbook'):1}
    def test_target(self):
        x,s,n=self.data();r,t=execute(x,s,n,Config(fee=0,slip=0));self.assertEqual(t.target.iloc[0],110.)
    def test_insufficient_remaining_reward(self):
        x,s,n=self.data();x.iloc[1,0]=109.
        r,t=execute(x,s,n,Config(fee=0,slip=0));self.assertEqual(r.trades.iloc[0],0);self.assertEqual(r.invalid_risk_skips.iloc[0],1)
if __name__=='__main__':unittest.main()
