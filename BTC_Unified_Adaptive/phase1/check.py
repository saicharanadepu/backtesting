import pandas as pd,sys,glob,zipfile
sys.path.insert(0,'engine')
from consensus176 import annotate,metrics
def check(x):
 assert x.loc[x.comparison176!='agree','consensus176'].eq('undetermined').all()
 assert x.loc[x.review176.isin(['guard_unknown','guard_breached']),'consensus176'].eq('undetermined').all()
if __name__=='__main__':
 for f in glob.glob('evidence/bars*'):
  x=pd.read_csv(f);check(x)
  for col in ['micro_threshold','minor_threshold','major_threshold','momentum_gate']:
   assert x[col].nunique()>1
  print(f,len(x),x.major_threshold.nunique())
 assert pd.read_csv('evidence/issues.csv').empty
 assert pd.read_csv('evidence/prefix.csv').changed.sum()==0
 assert pd.read_csv('evidence/summary.csv').future_HTF.sum()==0
 if len(sys.argv)>1:
  rows=[]
  with zipfile.ZipFile(sys.argv[1]) as z:
   for f in z.namelist():
    if f.startswith('bars__'):
     x=annotate(pd.read_csv(z.open(f),low_memory=False)); check(x)
     rows.append(metrics(x,int(f.split('__')[1].split('_')[0])))
  pd.DataFrame(rows).to_csv('evidence/historical_reclassification.csv',index=False)
