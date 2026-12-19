import unittest
from regime_filter import regime_ok
class TestRegime(unittest.TestCase):
    def state(self,trend='bullish',dow='bullish',movement='bullish_recovery',range_state='outside_range',conflict172=False):
        return locals() | {'trend':trend,'dow':dow,'movement':movement,'range_state':range_state,'conflict172':conflict172}
    def test_direction(self):
        h=self.state(); q=self.state('transitional','transitional')
        self.assertTrue(regime_ok('Double Bottom',1,'direction',h,q))
        self.assertFalse(regime_ok('Bull Flag Continuation',1,'direction',h,q))
        self.assertTrue(regime_ok('Bull Flag Continuation',1,'nonconflict',h,q))
    def test_opposite(self):
        self.assertFalse(regime_ok('Double Bottom',1,'nonconflict',self.state(),self.state('bearish','bearish')))
    def test_short(self):
        h=self.state('bearish','bearish','bearish_recovery')
        self.assertTrue(regime_ok('Bear Flag Continuation',-1,'lifecycle',h,h))
    def test_lifecycle(self):
        h=self.state(movement='bullish_pullback')
        self.assertFalse(regime_ok('Double Bottom',1,'lifecycle',h,h))
        self.assertTrue(regime_ok('Bull Flag Continuation',1,'lifecycle',h,h))
    def test_range(self):
        h=self.state(range_state='independent_range_candidate')
        self.assertFalse(regime_ok('Double Bottom',1,'lifecycle',h,h))
    def test_missing_conflict(self):
        h=self.state()
        for q in ({},self.state(conflict172=True),self.state('insufficient','insufficient')):
            self.assertFalse(regime_ok('Double Bottom',1,'nonconflict',h,q))
