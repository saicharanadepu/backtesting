import unittest
import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries
from exit_entry_experiments import run
class TestExperiments(unittest.TestCase):
    def test_replay(self):
        n=120; t=np.arange(n)*3600; c=np.full(n,100.); c[21]=101; c[22:]=102
        f=pd.DataFrame(dict(timestamp=t,open=c-.1,high=c+.3,low=c-.3,close=c,volume=1.))
        form=pd.DataFrame([dict(pattern='0',detected_at=t[19],side=1,breakout_at=t[20],breakout_side=1,breakout_strength='strong',retest_at=t[22],strong_retest_at=t[22],swing_indices=[15,18],start=t[15],geometry_score=80)])
        base=simulate_entries(f,form,horizon=6,nearest=True)
        self.assertTrue(len(base)>0)
        delayed=simulate_entries(f,form,horizon=12,delay=True)
        self.assertEqual(delayed.iloc[0].entry_at,t[22]); self.assertEqual(delayed.iloc[0].method,'Delayed')
        rows,selected,held=run(f,form,'test',3600,[0,t[60],t[90],t[-1]+3600],6,lambda:None)
        self.assertTrue(any(r['policy']=='hold_48_bars' for r in rows)); self.assertFalse(selected)
        self.assertFalse(held)
if __name__=='__main__':unittest.main()
