"""Causal pole/pullback state audit, not an approved flag detector."""
import argparse
from pathlib import Path
import pandas as pd
from flag_identity_challenger import FLAGS
from flag_pole_anchor_audit import events

def audit(p,ev,b):
    rows=[]
    for scale,g in ev.groupby('scale'):
        g=g.sort_values('confirmed');ts=pd.DatetimeIndex(g.confirmed)
        for r in p[p.pattern.isin(FLAGS)].itertuples():
            hi=ts.searchsorted(r.detected_at,side='right')
            # Follow current confirmed state, with no fixed duration or number of candles.
            # Latest directional pivot with eligible origin inside existing candidate's window.
            j=hi-1
            while j>=0 and g.iloc[j].side!=r.side:j-=1
            state='no_current_pole';record={}
            if j>0:
                pole=g.iloc[j];base=g.iloc[j-1]
                if base.side==-r.side and base.origin<pole.origin and r.start<=pole.origin<=r.end:
                    width=r.side*(pole.price-base.price)
                    if width>0:
                        # Use the whole available price path after the pole, no post-decision data.
                        path=b.iloc[b.index.searchsorted(pole.origin,side="right"):b.index.searchsorted(r.detected_at,side="right")]
                        retr=r.side*(pole.price-(path.low.min() if r.side==1 else path.high.max())) if len(path) else 0.
                        record=dict(pole_start=base.origin,pole_end=pole.origin,prior_to_window=base.origin<r.start,pole_size=width,retracement=retr/width)
                        if retr>=width:state='invalidated'
                        elif retr<=0:state='no_pullback'
                        elif j+1<hi and g.iloc[j+1].side==-r.side and g.iloc[j+1].origin>pole.origin:
                            pull=g.iloc[j+1];state='confirmed_pullback';record['pullback_origin']=pull.origin
                        else:state='developing_pullback'
            rows.append(dict(review_id=r.review_id,pattern=r.pattern,scale=scale,decision=r.detected_at,state=state,**record))
    return pd.DataFrame(rows)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('candidates');p.add_argument('origins');p.add_argument('candles');p.add_argument('out',type=Path);a=p.parse_args()
    c=pd.read_csv(a.candidates,parse_dates=['start','end','detected_at'])
    cols=[f'{scale}_{side}_origin' for scale in ('micro','minor','major') for side in ('high','low')]
    s=pd.read_csv(a.origins,parse_dates=['timestamp']+cols).set_index('timestamp')
    b=pd.read_csv(a.candles,parse_dates=['utc_close']).set_index('utc_close')
    e=events(s);d=audit(c,e,b);a.out.mkdir(exist_ok=False,parents=True);d.to_csv(a.out/'states.csv',index=False)
    summary=d.groupby(['pattern','scale','state']).size().unstack(fill_value=0);summary.to_csv(a.out/'summary.csv');print(summary.to_string())
    cut=pd.Timestamp('2021-06-30',tz='UTC');z=audit(c[c.detected_at<=cut],e[e.confirmed<=cut],b.loc[:cut])
    pd.testing.assert_frame_equal(z.reset_index(drop=True),d[d.decision<=cut].reset_index(drop=True));print('prefix passed',len(z))
