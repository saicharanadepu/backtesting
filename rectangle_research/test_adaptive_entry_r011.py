import unittest
import pandas as pd
from adaptive_entry_r011 import earlier_signals
from rectangle_trade_replay import Config
class TestEarlyCross(unittest.TestCase):
    def data(self):
        t=pd.date_range('2025-01-01',periods=5,freq='5min',tz='UTC')
        x=pd.DataFrame(dict(close=[104,106,106,107,108],open=[104,105,106,106,107],low=[103,105,105,106,107],high=[105,107,107,108,109],atr=[1]*5,rv=[2]*5,vwap=[100]*5,trend60=['bullish']*5,trend240=['bullish']*5),index=t)
        e=pd.DataFrame([dict(rectangle_id='A',at=t[0],event='rectangle_confirmed',lower=95,upper=105,side=0,maturity='developing')])
        return t,x,e
    def test_no_future_breakout_required(self):
        t,x,e=self.data();s,n=earlier_signals(x,e,Config())
        self.assertEqual(len(s),2);self.assertTrue(s.decision.eq(t[1]).all())
    def test_opposed_direction(self):
        t,x,e=self.data();x['trend60']='bearish';s,n=earlier_signals(x,e,Config())
        self.assertTrue(s.empty)
    def test_invalidated_same_close(self):
        t,x,e=self.data();e=pd.concat([e,pd.DataFrame([dict(rectangle_id='A',at=t[1],event='false_breakout',lower=95,upper=105,side=-1,maturity='developing')])])
        s,n=earlier_signals(x,e,Config());self.assertTrue(s.empty)
if __name__=='__main__':unittest.main()
