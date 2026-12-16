"""Score reviewed UTC closes without rerunning the market engine."""
import sys,zipfile
import pandas as pd
from validation139 import metrics,SWINGS,CATEGORIES
import numpy as np
def score(report,labels):
    lab=pd.read_csv(labels,keep_default_na=False,dtype=str)
    lab.timestamp=pd.to_datetime(lab.timestamp,utc=True,errors='raise')
    lab.tf=lab.tf.astype(int)
    if lab.timestamp.isna().any() or lab.duplicated(['tf','timestamp']).any():raise ValueError('Missing or duplicate timestamp')
    rows=[]
    with zipfile.ZipFile(report) as z:
        for tf,g in lab.groupby('tf'):
            name=next(n for n in z.namelist() if n.replace('/','__').endswith(f'bars__{tf}_Q143_quality.csv'))
            fields=list(dict.fromkeys(CATEGORIES+['local174','range174','authoritative_choch','mss168','state172','direction172','behavior172']))
            fields=[f for f in fields if f in g and g[f].str.strip().ne('').any()]
            if not fields:continue
            cols=['timestamp']+[f for f in fields if f not in SWINGS]
            for f in set(fields)&set(SWINGS):cols.extend(f.split('_')[0]+'_'+side+'_price' for side in ['high','low'])
            q=pd.read_csv(z.open(name),usecols=cols,keep_default_na=False,low_memory=False)
            for f in set(fields)&set(SWINGS):
                scale=f.split('_')[0]
                hi,lo=[pd.to_numeric(q[scale+'_'+side+'_price'],errors='coerce').notna() for side in ['high','low']]
                q[f]=np.select([hi,lo],['high','low'],default='none')
            q.timestamp=pd.to_datetime(q.timestamp,utc=True)
            q=q.set_index('timestamp',verify_integrity=True)
            for f in fields:
                for t,v in zip(g.timestamp,g[f].str.strip()):
                    if v:rows.append(dict(tf=tf,method='Q143_quality',field=f,expected=v,observed=q.at[t,f],period=str(t.year),fold='all',regime='unknown'))
    if not rows:raise ValueError('No supported labels reviewed')
    result=pd.DataFrame(metrics(pd.DataFrame(rows)))
    return result[result.split=='overall']
if __name__=='__main__':
    score(*sys.argv[1:3]).to_csv(sys.argv[3],index=False)
