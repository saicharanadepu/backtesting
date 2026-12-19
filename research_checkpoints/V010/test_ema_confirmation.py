import unittest
from ema_confirmation import ema_ok,aligned_emas,ema_gate
class EMATests(unittest.TestCase):
    def test_direction(self):
        self.assertTrue(ema_ok(1,110,100))
        self.assertTrue(ema_ok(-1,90,100))
        self.assertFalse(ema_ok(1,100,100))
        self.assertFalse(ema_ok(1,110,float('nan')))
    def test_stack(self):
        self.assertTrue(aligned_emas(1,120,110,100,90))
        self.assertTrue(aligned_emas(-1,80,90,100,110))
        self.assertFalse(aligned_emas(1,120,110,90,100))
        self.assertFalse(aligned_emas(1,120,110,100,float('nan')))
    def test_isolation(self):
        self.assertTrue(ema_gate('ema20',False,False,False,False,True,False,False,False))
        self.assertFalse(ema_gate('ema_stack_momentum',False,False,False,False,True,True,True,True))
        self.assertTrue(ema_gate('ema_stack_momentum',False,True,False,False,True,True,True,True))
        self.assertTrue(ema_gate('rvol',False,False,False,True,False,False,False,False))
        self.assertTrue(ema_gate('none',False,False,False,False,False,False,False,False))
if __name__=='__main__':unittest.main()
