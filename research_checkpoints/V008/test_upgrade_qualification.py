import unittest
from upgrade_qualification import structure_ok,momentum_ok,qualifies
class QualificationTests(unittest.TestCase):
    def test_structure_long_short(self):
        self.assertTrue(structure_ok(1,'bullish','bullish','bullish'))
        self.assertTrue(structure_ok(-1,'bearish','bearish','bearish'))
        self.assertFalse(structure_ok(1,'bullish','transitional','bullish'))
        self.assertFalse(structure_ok(-1,'bearish','bearish','bullish'))
        self.assertFalse(structure_ok(1,float('nan'),'bullish','bullish'))
    def test_momentum(self):
        self.assertTrue(momentum_ok(1,110,108,106))
        self.assertTrue(momentum_ok(-1,90,92,94))
        self.assertFalse(momentum_ok(1,110,108,111))
        self.assertFalse(momentum_ok(-1,90,90,94))
        self.assertFalse(momentum_ok(1,float('nan'),108,106))
    def test_modes(self):
        self.assertTrue(qualifies('none',False,False))
        self.assertTrue(qualifies('structure',True,False))
        self.assertTrue(qualifies('momentum',False,True))
        self.assertFalse(qualifies('both',False,True))
        self.assertTrue(qualifies('both',True,True))
        with self.assertRaises(ValueError): qualifies('invalid',True,True)
if __name__=='__main__':unittest.main()
