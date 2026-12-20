"""Read-only reconstruction of frozen M138 swing origin times with price parity."""
import argparse
from pathlib import Path
import sys
import pandas as pd

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report',type=Path);p.add_argument('frozen_engine_dir',type=Path)
    p.add_argument('output',type=Path);args=p.parse_args()
    sys.path.insert(0,str(args.frozen_engine_dir.resolve()))
    from momentum138 import features,swings
    if not pd.read_csv(args.report/'issues.csv').empty:raise ValueError('Frozen prefix audit failed')
    b=pd.read_csv(args.report/'price15.csv',parse_dates=['utc_close']).set_index('utc_close')
    q=pd.read_csv(args.report/'bars__15_Q143_quality.csv',parse_dates=['timestamp']).set_index('timestamp')
    _,a=swings(b,features(b))
    for scale in ('micro','minor','major'):
        for side in ('high','low'):
            col=f'{scale}_{side}_price'
            pd.testing.assert_series_equal(q[col],a[col],check_names=False,check_exact=False,rtol=1e-12,atol=1e-8)
            mask=a[col].notna()
            if not (a.loc[mask,f'{scale}_{side}_origin']<a.index[mask]).all():raise ValueError('Noncausal origin')
    a[[c for c in a if c.endswith('_price') or c.endswith('_origin')]].to_csv(args.output,index_label='timestamp')
    print('Six swing streams match frozen confirmation rows and prices.')
if __name__=='__main__':main()
