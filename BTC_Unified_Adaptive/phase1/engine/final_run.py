import gc
import warnings,pandas as pd
warnings.simplefilter("ignore",pd.errors.PerformanceWarning)
import pandas as pd,numpy as np,zipfile,sys,time,hashlib
from pathlib import Path
from phase143 import recognize,aggregate
from phase1_mtf149 import annotate,EVIDENCE
from quality143 import context
from challenger140 import higher
from structure146 import inspect
import phase1_authoritative164 as a,phase1_unified165 as b,phase1_unified167 as c,phase1_unified168 as d,market172
method='Q143_quality'
cols='trend dow high_label low_label major_smc minor_smc authoritative_choch mss168 movement lifecycle_event reversal pullback_phase range_state range_event local174 range174 conflict172 htf149_close'.split()+[s+'_'+k+'_price' for s in ('micro','minor','major') for k in ('high','low')]
cols.extend(["minor_trend","protected_level","context","reason"])
cols.extend("momentum momentum_gate micro_threshold minor_threshold major_threshold".split())
def run(data,out):
 import consensus176
 reports=[]
 prefix=[];counts=[];prev={};issues=[];summary=[]
 for fold in range(1,5):
  trends={};structures={}
  for tf,frame in data.items():
   x=frame.iloc[:len(frame)*fold//4]
   print('Window',fold,'minutes',tf,'bars',len(x),flush=True)
   q=recognize(x.copy(),method)
   q=context(higher(annotate(q,tf,method,structures),tf,method,trends))
   q=inspect(q,tf,method)[0]
   keep=set(cols).union(EVIDENCE,'close trend major_smc major_level momentum major_high_price major_high_origin major_low_price major_low_origin'.split())
   q=q[[k for k in q if k in keep]]
   gc.collect()
   for mod in (a,b,c,d,market172):q=mod.annotate(q)
   trends[method,tf]=q.trend.copy();structures[method,tf]=q.loc[:,EVIDENCE].copy()
   if tf==240 and "htf149_close" not in q:q["htf149_close"]=pd.NaT
   import decision175
   q=consensus176.annotate(decision175.annotate(q))
   y=q[cols+["assessment175","context_direction175","comparison176","review176","consensus176"]].copy()
   if tf in prev:
    old=prev[tf];new=y.loc[old.index]
    diff=~(old.eq(new)|(old.isna()&new.isna())).fillna(False)
    for k,n in diff.sum().items():
     prefix.append([tf,fold,k,len(old),n])
     if n:issues.append([tf,fold,k,str(diff.index[diff[k]][0]),int(n)])
    del old,new,diff
   if fold<4:prev[tf]=y
   else:prev.pop(tf,None)
   if fold==4:
    reports.append(consensus176.metrics(y,tf))
    ht=pd.to_datetime(y.htf149_close,utc=True)
    future=int((ht>y.index).sum())
    if future:issues.append([tf,fold,'future HTF','',future])
    summary.append([tf,len(y),y.index[0],y.index[-1],ht.notna().sum(),future,y.conflict172.sum(),y.trend.iloc[-1],y.movement.iloc[-1],y.range174.iloc[-1]])
    for value,n in y.assessment175.value_counts().items():counts.append([tf,"assessment175",value,n])
    for k in cols[:17]:
     for value,n in y[k].value_counts(dropna=False).items():counts.append([tf,k,value,n])
    directed=q.trend.isin(["bullish","bearish"]) & q.minor_trend.isin(["bullish","bearish"])
    opposite=directed & q.trend.ne(q.minor_trend)
    intact=((q.trend=="bullish") & (q.close>=q.protected_level)) | ((q.trend=="bearish") & (q.close<=q.protected_level))
    y["scale_relation"]=np.select([opposite & intact,opposite,directed],["opposed_guard_intact","opposed_guard_unverified_or_broken","aligned"],default="undetermined")
    y["major_direction_disagreement"]=y.conflict172
    y.insert(0,'close',x.close)
    y.to_csv(out/f'bars__{tf}_Q143_quality.csv',index_label='timestamp',chunksize=4096)
    del directed,opposite,intact,ht
   del q,y
   gc.collect()
 pd.DataFrame(reports).to_csv(out/"agreement.csv",index=False)
 for name,values,fields in [('prefix',prefix,'minutes fold field checked changed'),('issues',issues,'minutes fold field first count'),('counts',counts,'minutes field label bars'),('summary',summary,'minutes bars first last HTF_available future_HTF trend_Dow_conflicts trend movement range')]:
  pd.DataFrame(values,columns=fields.split()).to_csv(out/(name+'.csv'),index=False)
 print('Audit issues:',len(issues),'| Engineering baseline V1.76. Independent accuracy unverified.')
def digest(p):
 with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def main():
 p=Path(sys.argv[1]); data={}
 if p.suffix.lower()=='.zip':
  with zipfile.ZipFile(p) as z:
   for tf in [240,60,15,5]:
    name=next(n for n in z.namelist() if n.endswith(f'blind_review__{tf}.csv'))
    f=pd.read_csv(z.open(name),usecols='timestamp open high low close volume'.split()).set_index('timestamp')
    f.index=pd.to_datetime(f.index,utc=True);data[tf]=f
 else:
  f=pd.read_csv(p,usecols='timestamp open high low close volume'.split()).set_index('timestamp')
  f.index=pd.to_datetime(f.index,utc=True,unit=('ms' if f.index[0]>1e11 else 's') if f.index.dtype.kind in 'if' else None)
  data[1]=f
 for tf,x in data.items():
  if len(x)<400 or x.index.hasnans or not (x.index.to_series().diff().iloc[1:]==pd.Timedelta(minutes=tf)).all() or not np.isfinite(x.values).all():raise ValueError('Need continuous sorted finite candles with at least 400 rows per timeframe')
 if 1 in data:
  data={tf:aggregate(f,tf) for tf in (240,60,15,5)}
  if len(data[240])<400:raise ValueError('Provide more 1m history')
 del f,x
 gc.collect()
 out=Path('Audit_'+time.strftime('%Y%m%d_%H%M%S'));out.mkdir()
 (out/'input.txt').write_text(p.name+' '+digest(p)+'\nCold start. Historical replay only. No holdout certification.')
 with pd.option_context("mode.copy_on_write", True):run(data,out)
 if p.suffix.lower()==".zip":
  from compare import compare
  compare(p,out)
 with zipfile.ZipFile(str(out)+'.zip','w',8) as z:
  for file in out.iterdir():z.write(file,file.name)
 print(str(out)+'.zip')
if __name__=='__main__':main()
