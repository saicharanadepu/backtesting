import unittest,tempfile
from pathlib import Path
import pandas as pd
from unified_reports import evaluate
class Reporting(unittest.TestCase):
 def test_baseline_and_rejections(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)
   pd.DataFrame([dict(pattern='A',rule='baseline',fold='train',side=1,method='Early',net_r=-1,closed=2)]).to_csv(p/'baseline_summary.csv',index=False)
   pd.DataFrame([dict(reason='TRAIN_TOO_FEW')]).to_csv(p/'candidate_decisions.csv',index=False)
   pd.DataFrame([dict(trade_id='x'),dict(trade_id='x')]).to_csv(p/'baseline_trades.csv',index=False)
   r=evaluate(p); self.assertEqual(r['candidate_decisions'],{'TRAIN_TOO_FEW':1}); self.assertEqual(r['baseline_trade_evidence']['unique_trade_signatures'],1); self.assertEqual(len(r['baselines']),1)
