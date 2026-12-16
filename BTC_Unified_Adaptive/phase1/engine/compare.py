import pandas as pd,sys,zipfile
def compare(source,dest):
 rows=[]
 with zipfile.ZipFile(source) as z:
  for tf in [5,15,60,240]:
   name=f'bars__{tf}_Q143_quality.csv'
   n=next(n for n in z.namelist() if n.endswith(name))
   x=pd.read_csv(dest/name,index_col='timestamp',keep_default_na=False)
   y=pd.read_csv(z.open(n),index_col='timestamp',usecols=['timestamp']+list(x.columns[:18]),keep_default_na=False,low_memory=False)
   for f in [x,y]:f.index=pd.to_datetime(f.index,utc=True)
   if not x.index.equals(y.index) or not x.close.equals(y.close):raise ValueError('Different inputs')
   for k in y.columns:
    if k=='close':continue
    diff=x[k].astype(str)!=y[k].astype(str)
    rows.append([tf,k,len(x),diff.sum(),str(x.index[diff][-1]) if diff.any() else '',x.conflict172.sum(),y.conflict172.sum()])
 pd.DataFrame(rows,columns='minutes field bars differences last_difference replay_conflicts original_conflicts'.split()).to_csv(dest/'comparison.csv',index=False)
