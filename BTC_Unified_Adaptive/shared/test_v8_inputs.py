import unittest,tempfile,os
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from research_versions.v8_inputs import lower_features,footprint
class V8Inputs(unittest.TestCase):
    def test_closed_lower(self):
        base=pd.DataFrame({'timestamp':[0,60,120,180,240,300,360],'close':[1,2,3,4,5,6,100]})
        out=lower_features(base,pd.DataFrame({'timestamp':[0,180]}),180)
        self.assertTrue(pd.isna(out.ltf_momentum.iloc[0]))
        self.assertEqual(out.ltf_momentum.iloc[1],1.)
    def test_footprint(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'trades.csv'; p.write_text('timestamp,price,quantity,is_buyer_maker\n1,100,3,false\n2,100,1,true\n61,101,2,true\n')
            with patch.dict(os.environ,{'BTC_TRADE_FILE':str(p)}):
                x=footprint(pd.DataFrame({'timestamp':[0,60,120]}),60)
            self.assertEqual(x.footprint_ratio.iloc[0],.5)
            self.assertEqual(x.footprint_ratio.iloc[1],-1.)
            self.assertTrue(pd.isna(x.footprint_ratio.iloc[2]))
