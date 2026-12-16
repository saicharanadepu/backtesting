import sample,pandas as pd
from pathlib import Path
p=Path('evidence');p.mkdir(exist_ok=True)
x=pd.read_csv(p/'price15.csv',index_col=0)
x.index=pd.to_datetime(x.index,utc=True)
def agg(n):
 return x.resample(str(n)+'min',closed='right',label='right').agg(dict(open='first',high='max',low='min',close='last',volume='sum'))
sample.engine.run({240:agg(240),60:agg(60),15:x},p)
assert pd.read_csv(p/'issues.csv').empty
