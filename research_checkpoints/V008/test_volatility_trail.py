import unittest
from volatility_trail import volatility_multiplier,next_trailing_stop
class VolatilityTests(unittest.TestCase):
    def test_regime_bounds(self):
        self.assertEqual(volatility_multiplier(10,10),1.5)
        self.assertEqual(volatility_multiplier(5,20),.75)
        self.assertEqual(volatility_multiplier(20,5),2.25)
        self.assertEqual(volatility_multiplier(float('nan'),10),1.5)
    def test_long(self):
        self.assertEqual(next_trailing_stop(90,110,109,4,1,1.5),104)
        self.assertEqual(next_trailing_stop(105,110,109,4,1,1.5),105)
        self.assertEqual(next_trailing_stop(100,110,103,4,1,1.5),100)
    def test_short(self):
        self.assertEqual(next_trailing_stop(110,90,91,4,-1,1.5),96)
        self.assertEqual(next_trailing_stop(95,90,91,4,-1,1.5),95)
        self.assertEqual(next_trailing_stop(100,90,97,4,-1,1.5),100)
    def test_invalid_atr(self):
        self.assertEqual(next_trailing_stop(90,110,109,float('nan'),1,1.5),90)
        self.assertEqual(next_trailing_stop(90,110,109,0,1,1.5),90)
if __name__=='__main__': unittest.main()
