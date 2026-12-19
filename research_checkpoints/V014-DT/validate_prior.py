"""Verify prior snapshot at first peak minus one complete 15m bar."""
from pathlib import Path
import argparse
import pandas as pd
def main(replay,out):
 p=pd.read_csv(replay/'selected_patterns.csv');p=p[p.pattern.eq('Double Top')].set_index('review_id')
 e=pd.read_csv(out/'prior_context.csv').set_index('review_id')
 t=pd.read_csv(out/'trades.csv');ctx=pd.read_csv(replay/'bars__15_Q143_quality.csv',usecols=['timestamp','trend'])
 ctx.index=pd.to_datetime(ctx.pop('timestamp'),utc=True)
 prior=pd.DatetimeIndex(pd.to_datetime(e.prior_snapshot,utc=True))
 assert len(e)==2327 and set(e.index)==set(p.index)
 assert prior.equals(pd.DatetimeIndex(pd.to_datetime(p.start.reindex(e.index),utc=True)-pd.Timedelta(minutes=15)))
 expect=ctx.trend.reindex(prior,method='ffill',tolerance=pd.Timedelta(minutes=15)-pd.Timedelta(seconds=1))
 assert expect.tolist()==e.prior_trend.tolist()
 assert e.eligible.tolist()==expect.eq('bullish').tolist()
 assert set(t.review_id).issubset(e.index[e.eligible])
 print(f'PASS: exact causal prior snapshots for {len(e)} candidates, {int(e.eligible.sum())} prior-bullish eligible; all {len(t)} trade rows satisfy formation precondition.')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--replay',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.replay,a.out)
