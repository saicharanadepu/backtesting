import unittest,tempfile,json
from pathlib import Path
from run_recovery import KEYS,validate_recovery,recovery_issues
class RecoveryTests(unittest.TestCase):
    def test_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); scope=dict.fromkeys(KEYS,False); scope['timeframes']=['15M','1H']; f=p/'research_scope.json'; f.write_text(json.dumps(scope))
            self.assertTrue(validate_recovery(p,p,scope,True))
            self.assertFalse(validate_recovery(p,p,scope,False))
            self.assertTrue(validate_recovery(p,p,dict(scope,timeframes=['1H','15M']),True))
            self.assertFalse(validate_recovery(p,p,dict(scope,timeframes=['5M']),True))
            self.assertFalse(validate_recovery(p,p/'new',scope,True))
            del scope['timeframes']; f.write_text(json.dumps(scope)); self.assertTrue(recovery_issues(p,scope)); self.assertFalse(validate_recovery(p,p,scope,True))
