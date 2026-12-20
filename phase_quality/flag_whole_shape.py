"""Whole-shape feature audit and provisional gate for independent flag prototype."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

def assess(d,b):
    out=[]
    for r in d.itertuples():
        pole=b.loc[r.pole_start:r.pole_end];pull=b.loc[r.pole_end:r.detected_at]
        if len(pole)<2 or len(pull)<2:continue
        pc=pole.close;qc=pull.close
        # Close-path efficiency avoids assuming same-bar wick sequence.
        eff=r.side*(pc.iloc[-1]-pc.iloc[0])/max(pc.diff().abs().sum(),1e-12)
        pole_width=pole.high.max()-pole.low.min();pull_width=pull.high.max()-pull.low.min()
        # Whole-pullback drift and normalized channel residual vs directional pole.
        t=(pull.index-pull.index[0]).total_seconds().to_numpy()
        norm=t/max(t[-1],1);slope,intercept=np.polyfit(norm,qc.to_numpy(),1)
        residual=np.abs(qc.to_numpy()-(slope*norm+intercept))
        pbar=(pole.high-pole.low).median();qbar=(pull.high-pull.low).median()
        metrics=dict(pole_efficiency=eff,pull_width_ratio=pull_width/max(pole_width,1e-12),
            pull_direction=r.side*slope/max(pole_width,1e-12),
            channel_residual_ratio=np.quantile(residual,.9)/max(pull_width,1e-12),
            volatility_ratio=qbar/max(pbar,1e-12))
        # Explicit exploratory geometry gate; normalized, no fixed formation length.
        passed=eff>=.55 and metrics['pull_width_ratio']<=.65 and metrics['pull_direction']<=.05 and metrics['channel_residual_ratio']<=.35 and metrics['volatility_ratio']<=1.0
        out.append(dict(detected_at=r.detected_at,pattern=r.pattern,pole_start=r.pole_start,pole_end=r.pole_end,**metrics,passed=passed))
    return pd.DataFrame(out)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('events');p.add_argument('candles');p.add_argument('out',type=Path);a=p.parse_args()
    d=pd.read_csv(a.events,parse_dates=['detected_at','pole_start','pole_end'])
    b=pd.read_csv(a.candles,parse_dates=['utc_close']).set_index('utc_close')
    q=assess(d,b);a.out.mkdir(exist_ok=False,parents=True);q.to_csv(a.out/'whole_shape.csv',index=False)
    summary=q.groupby(['pattern','passed']).size().unstack(fill_value=0);summary.to_csv(a.out/'summary.csv');print(summary)
    cut=pd.Timestamp('2021-06-30',tz='UTC');z=assess(d[d.detected_at<=cut],b.loc[:cut]);pd.testing.assert_frame_equal(z.reset_index(drop=True),q[q.detected_at<=cut].reset_index(drop=True));print('prefix passed',len(z))
