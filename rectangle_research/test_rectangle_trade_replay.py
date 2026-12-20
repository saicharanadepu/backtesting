import unittest
import pandas as pd
from rectangle_trade_replay import Config,execute,signal

class TestReplay(unittest.TestCase):
    def setup(self):
        i=pd.date_range('2025-01-01',periods=3,freq='5min',tz='UTC')
        x=pd.DataFrame({'open':[100.,100.,100.],'high':[100.,103.,100.],'low':[100.,98.,100.],'close':[100.,100.,100.]},index=i)
        s=pd.DataFrame([dict(stage='breakout',maturity='developing',model='context',rectangle_id='a',side=1,decision=i[0],entry_index=1,stop=99.,lower=95.,upper=99.)])
        return x,s,{('breakout','developing','context'):1}
    def test_same_bar_pessimistic(self):
        x,s,n=self.setup();r,t=execute(x,s,n,Config(fee=0,slip=0))
        self.assertEqual(t.reason.iloc[0],'stop');self.assertAlmostEqual(t.net_usdt.iloc[0],-100)
        self.assertEqual(t.entry_at.iloc[0],s.decision.iloc[0])
    def test_stop_gap(self):
        x,s,n=self.setup();x.iloc[1]=[100,100.5,99.5,100];x.iloc[2]=[98,100,97,99]
        r,t=execute(x,s,n,Config(fee=0,slip=0))
        self.assertAlmostEqual(t.net_usdt.iloc[0],-200)
    def test_costs(self):
        x,s,n=self.setup();r,t=execute(x,s,n,Config(fee=.001,slip=0))
        self.assertLess(t.net_usdt.iloc[0],-100)
    def test_context_rejects_countertrend(self):
        q=pd.Series(dict(trend60='bullish',trend240='bullish',atr=1.,open=100.,close=99.,low=98.,high=101.,rv=2.,vwap=101.))
        self.assertFalse(signal(q,-1,'breakout',98.,102.,'full',Config()))
    def test_fakeout_inside(self):
        q=pd.Series(dict(trend60='bearish',trend240='bearish',atr=1.,open=103.,close=102.,low=101.,high=104.,rv=2.,vwap=104.))
        self.assertTrue(signal(q,-1,'fakeout',98.,104.,'full',Config()))
    def test_no_trade_overlap(self):
        x,s,n=self.setup();s=pd.concat([s,s.assign(rectangle_id='b')],ignore_index=True)
        r,t=execute(x,s,n,Config(fee=0,slip=0));self.assertEqual(len(t),1);self.assertEqual(r.overlap_skips.iloc[0],1)
if __name__=='__main__':unittest.main()
