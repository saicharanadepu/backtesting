"""Generate development-only deterministic blind samples with no detector overlays."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

def prepare(root, baseline, challenger, out):
    out.mkdir(parents=True,exist_ok=False)
    rng=np.random.default_rng(20261219)
    b=pd.read_csv(root/'price15.csv',parse_dates=['utc_close']).set_index('utc_close')
    x=pd.read_csv(baseline,parse_dates=['at']);z=pd.read_csv(challenger,parse_dates=['at'])
    a=x[x.event=='rectangle_confirmed'].copy();c=z[z.event=='rectangle_confirmed'].copy()
    old=pd.read_csv(root/'patterns.csv',usecols=['pattern','detected_at','start','end'],parse_dates=['detected_at','start','end'])
    old=old[old.pattern=='Bullish Rectangle'].sort_values('detected_at').drop_duplicates('detected_at')
    def forms(q):
        t=q.anchor_confirmations.str.split('|').str[0].map(pd.Timestamp)
        return pd.DataFrame({'start':t,'end':q['at']}).reset_index(drop=True)
    af,cf=forms(a),forms(c)
    def overlaps(r,q):return ((q.start<=r.end)&(q.end>=r.start)).any()
    only=cf[~cf.apply(lambda r:overlaps(r,af),axis=1)]
    oldf=old[['start','detected_at']].rename(columns={'detected_at':'end'})
    oldonly=oldf[~oldf.apply(lambda r:overlaps(r,pd.concat([af,cf])),axis=1)]
    known=pd.concat([af,cf,oldf])
    rows=[]
    for year in (2020,2021,2022):
        for kind,q in [('R001',af),('R002_only',only),('legacy_only',oldonly)]:
            eligible=q[q.end.dt.year.eq(year)]
            for _,r in eligible.sample(n=2,random_state=year+len(kind)).iterrows():
                rows.append(dict(stratum=kind,start=r.start-pd.Timedelta(hours=3),end=r.end))
        times=b.index[b.index.year==year]
        n=0
        while n<2:
            t=times[rng.integers(40,len(times))]
            start=t-pd.Timedelta(hours=12)
            if overlaps(pd.Series(dict(start=start,end=t)),known):continue
            rows.append(dict(stratum='control',start=start,end=t));n+=1
    rows=pd.DataFrame(rows).sample(frac=1,random_state=39).reset_index(drop=True)
    rows.insert(0,'id',[f'B{i+1:02}' for i in range(len(rows))])
    rows.to_csv(out/'private_key.csv',index=False)
    for j in range(0,len(rows),6):
        fig,axs=plt.subplots(2,3,figsize=(15,8))
        for ax,(_,r) in zip(axs.flat,rows.iloc[j:j+6].iterrows()):
            f=b.loc[r.start:r.end]
            for i,bar in enumerate(f.itertuples()):
                color='#197a4b' if bar.close>=bar.open else '#c63736'
                ax.vlines(i,bar.low,bar.high,color=color,linewidth=.9)
                ax.vlines(i,bar.open,bar.close,color=color,linewidth=3)
            ax.set_title(r.id+' | '+str(len(f))+' closed candles')
            ax.grid(alpha=.15);ax.set_xlabel('Candle number')
        fig.tight_layout();fig.savefig(out/f'charts_{j//6+1}.png',dpi=125);plt.close(fig)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('report',type=Path);p.add_argument('baseline',type=Path);p.add_argument('challenger',type=Path);p.add_argument('output',type=Path);a=p.parse_args();prepare(a.report,a.baseline,a.challenger,a.output)
