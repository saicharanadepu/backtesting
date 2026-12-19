import unittest
from volume_confirmation import vwap_ok,rvol_ok,volume_gate
class VolumeTests(unittest.TestCase):
    def test_direction_and_session(self):
        self.assertTrue(vwap_ok(1,110,100,True))
        self.assertTrue(vwap_ok(-1,90,100,True))
        self.assertFalse(vwap_ok(1,110,100,False))
        self.assertFalse(vwap_ok(-1,100,100,True))
        self.assertFalse(vwap_ok(1,float('nan'),100,True))
    def test_rvol(self):
        self.assertTrue(rvol_ok(1.2))
        self.assertFalse(rvol_ok(1.1999))
        self.assertFalse(rvol_ok(float('nan')))
    def test_volume_modes(self):
        self.assertTrue(volume_gate('vwap',False,False,True,False))
        self.assertTrue(volume_gate('rvol',False,False,False,True))
        self.assertFalse(volume_gate('vwap_momentum',False,False,True,True))
        self.assertTrue(volume_gate('rvol_momentum',False,True,False,True))
        self.assertFalse(volume_gate('all_volume_momentum',True,True,True,False))
        self.assertTrue(volume_gate('all_volume_momentum',False,True,True,True))
        self.assertTrue(volume_gate('momentum',False,True,False,False))
        self.assertTrue(volume_gate('none',False,False,False,False))
if __name__=='__main__': unittest.main()
