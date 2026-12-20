"""Development-only sensitivity and context audit; no trading results."""
from concurrent.futures import ProcessPoolExecutor
import argparse
from pathlib import Path
import pandas as pd
from rectangle_detector import Rules, detect, read

VARIANTS={
    'R001':Rules(),
    'R002-touch075':Rules(touch_atr=.75),
    'R003-width150':Rules(min_width_atr=1.5),
    'R004-touch075-width150':Rules(min_width_atr=1.5,touch_atr=.75),
}

def evaluate(args):
    root,name,rules=args
    bars=read(root/'price15.csv','utc_close')
    phases=[read(root/f'bars__{tf}_Q143_quality.csv','timestamp') for tf in (15,60,240)]
    x=detect(bars,*phases,rules=rules)
    br=x[x.event=='breakout'].copy()
    side=br.side.map({1:'bullish',-1:'bearish'})
    opp=side.map({'bullish':'bearish','bearish':'bullish'})
    cur=[p.trend.reindex(pd.DatetimeIndex(br['at']),method='ffill').to_numpy() for p in phases[1:]]
    htf=br.prior_1h.eq(side)&pd.Series(cur[0],index=br.index).eq(side)&~pd.Series(cur[1],index=br.index).eq(opp)
    strict=htf&br.prior_15m.eq(side)
    neutral=htf&(br.prior_15m.eq(side)|br.prior_15m.isin(['transitional','sideways']))
    end=x.groupby('rectangle_id').event.last()
    return dict(variant=name,formations=int(x.event.eq('rectangle_confirmed').sum()),breakouts=len(br),up=int(br.side.eq(1).sum()),down=int(br.side.eq(-1).sum()),
                strict_context=int(strict.sum()),neutral15_context=int(neutral.sum()),htf_only=int(htf.sum()),
                direct_sweep=int(sum('breakout' not in g.event.values and 'false_breakout' in g.event.values for _,g in x.groupby('rectangle_id'))),
                failed_after_break=int(sum('breakout' in g.event.values and 'false_breakout' in g.event.values for _,g in x.groupby('rectangle_id'))),
                retests=int(end.eq('retest').sum()),retest_expired=int(end.eq('retest_expired').sum()),unresolved=int(end.isin(['rectangle_confirmed','breakout']).sum()))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    if not pd.read_csv(a.report/'issues.csv').empty:raise ValueError('Phase 1 prefix audit failed')
    with ProcessPoolExecutor(max_workers=2) as pool:
        out=pd.DataFrame(pool.map(evaluate,[(a.report,n,r) for n,r in VARIANTS.items()]))
    out.to_csv(a.output,index=False);print(out.to_string(index=False))
