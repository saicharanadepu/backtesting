import unittest
from protection import target_floor, extends_target

class ProtectionTests(unittest.TestCase):
    def test_long(self):
        self.assertEqual(target_floor(110, 4, 1), 109)
        self.assertTrue(extends_target(120, 110, 1))
        self.assertFalse(extends_target(109, 110, 1))
    def test_short(self):
        self.assertEqual(target_floor(90, 4, -1), 91)
        self.assertTrue(extends_target(80, 90, -1))
        self.assertFalse(extends_target(91, 90, -1))
    def test_invalid(self):
        self.assertIsNone(target_floor(100, float('nan'), 1))
        self.assertIsNone(target_floor(100, 0, -1))
        self.assertFalse(extends_target(100, 100, 1))
        self.assertFalse(extends_target(float('nan'), 100, -1))

if __name__ == '__main__':
    unittest.main()
