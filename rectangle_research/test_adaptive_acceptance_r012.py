import unittest
from unittest.mock import patch
import pandas as pd
from adaptive_acceptance_r012 import acceptance_signals
from rectangle_trade_replay import Config

class TestAcceptance(unittest.TestCase):
    def data(self):
        t=pd.date_range('2025-01-01',periods=6,freq='5min',tz='UTC')
        x=pd.DataFrame(dict(close=[104,106,107,107,107,107],open=[104,105.5,106.5,107,107,107],low=[103,105.5,106.6,106.7,106.7,106.7],high=[105,106.5,107.3,107.4,107.4,107.4],atr=[1]*6,trend60=['bullish']*6,trend240=['bullish']*6,st15=[1]*6),index=t); x=x.astype({'close':float,'open':float,'low':float,'high':float})
        e=pd.DataFrame([dict(rectangle_id='A',at=t[0],event='rectangle_confirmed',lower=95,upper=105)])
        return t,x,e

    @patch('adaptive_acceptance_r012.signal',return_value=True)
    def test_requires_acceptance_after_cross(self,_):
        t,x,e=self.data()
        s,_=acceptance_signals(x.iloc[:3],e,Config())
        self.assertTrue(s.empty)
        s,_=acceptance_signals(x,e,Config())
        self.assertEqual(len(s),3)
        self.assertTrue(s.decision.eq(t[2]).all())
        self.assertTrue(s.stage.eq('acceptance').all())

    @patch('adaptive_acceptance_r012.signal',return_value=True)
    def test_retest_distinct(self,_):
        t,x,e=self.data()
        x.loc[t[2],['open','low','high','close']]=[106,105,106.2,105.4]
        x.loc[t[3],['open','low','high','close']]=[105.5,105.4,107,106.8]
        s,_=acceptance_signals(x,e,Config())
        self.assertEqual(len(s),3)
        self.assertTrue(s.stage.eq('retest_acceptance').all())
        self.assertTrue(s.decision.eq(t[3]).all())

    @patch('adaptive_acceptance_r012.signal',return_value=True)
    def test_invalidated_at_acceptance_close(self,_):
        t,x,e=self.data()
        e=pd.concat([e,pd.DataFrame([dict(rectangle_id='A',at=t[2],event='false_breakout',lower=95,upper=105)])])
        s,_=acceptance_signals(x,e,Config())
        self.assertTrue(s.empty)

if __name__=='__main__':unittest.main()
