import pandas as pd; pd.set_option("display.max_columns",20);pd.set_option("display.width",180)
import pandas as pd,glob,numpy as np
x=pd.read_csv(glob.glob('../evidence/bars__15*')[0])
p=pd.read_csv('../evidence/price15.csv')
c=x.conflict172
x['episode']=c.ne(c.shift()).cumsum().where(c)
a=x.iloc[pd.read_csv('keys.csv').iloc[:,0]].reset_index()
a['blind']=open('labels.txt').read().split()
a[['timestamp','episode','blind','assessment175','trend','minor_trend','context_direction175']].to_csv('review.csv')
print(a[['episode','blind','assessment175','trend']].to_string())
print(x[c].groupby(['episode','assessment175']).size())
for h in (4,16,96):
 x[f'aligned_return_pct_{h}bars']=100*(p.close.shift(-h)/p.close-1)*x.trend.map({'bullish':1,'bearish':-1})
d=x[c].copy()
d['first_in_episode_class']=~d.duplicated(['episode','assessment175'])
d.to_csv('conflicts.csv',index=False)
for g in [d,d[d.first_in_episode_class]]:
 print((g.filter(like='aligned_return')>0).groupby(g.assessment175).sum())
print(a.loc[12,'timestamp'])
