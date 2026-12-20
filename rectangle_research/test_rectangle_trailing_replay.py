import unittest
from rectangle_trailing_replay import tighten_stop
class TestTrailing(unittest.TestCase):
    def test_not_active_before_one_R(self):self.assertEqual(tighten_stop(1,99,100,1,100.8,0.2,100.8,'adaptive'),99)
    def test_breakeven(self):self.assertEqual(tighten_stop(1,99,100,1,101,0.2,101,'adaptive'),100)
    def test_adaptive_ratchet(self):self.assertAlmostEqual(tighten_stop(1,100,100,1,101.8,.2,101.8,'adaptive'),101.4)
    def test_no_stop_loosening(self):self.assertEqual(tighten_stop(1,101.4,100,1,101.5,2,101.8,'adaptive'),101.4)
    def test_short_ratchet(self):self.assertAlmostEqual(tighten_stop(-1,100,100,1,98.2,.2,98.2,'adaptive'),98.6)
    def test_short_no_loosening(self):self.assertEqual(tighten_stop(-1,98.6,100,1,98.5,2,98.2,'adaptive'),98.6)
if __name__=='__main__':unittest.main()
