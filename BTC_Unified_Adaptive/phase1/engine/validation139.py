"""Independent, post-decision scoring for frozen M138."""
import numpy as np
import pandas as pd
from phase138 import FIELDS
from timeframe135 import parse

SWINGS=['major_swing','minor_swing','micro_swing']
EVENTS=SWINGS+['major_smc','minor_smc','major_mss','minor_mss','lifecycle_event','range_event']
CATEGORIES=FIELDS+SWINGS+['range_event']
NUMERIC=['upper','lower','retracement_pct','recovery_pct']
COLUMNS=CATEGORIES+NUMERIC
GUIDE="""Label closed UTC timestamps. tf uses whole minutes or 1mo. Leave unreviewed cells blank. Write none for an explicitly reviewed absence. Use high or low for swing confirmations at the confirmation close. Mark consecutive reviewed closes for timing. Use upper and lower for range prices, retracement_pct and recovery_pct for percentages. The optional reviewer_regime column is independent market context. Exact scores use reviewed cells only. Timing checks consecutive reviewed closes until the next labeled event within the same fold, stopping at any gap. This is an audit horizon only. Do not derive reference labels from replay."""
def read_labels(file):
    x=pd.read_csv(file,keep_default_na=False,dtype=str)
    if not {'timestamp','tf'}<=set(x):raise ValueError('Labels require timestamp and tf')
    unknown=set(x)-set(COLUMNS+['timestamp','tf','open','high','low','close','volume','reviewer_regime'])
    if unknown:raise ValueError('Unknown label columns '+str(sorted(unknown)))
    for k in x:x[k]=x[k].str.strip().mask(lambda v:v.eq(''))
    x['tf']=x.tf.map(parse)
    x['timestamp']=pd.to_datetime(x.timestamp,utc=True,errors='raise')
    if x.timestamp.isna().any() or x.duplicated(['tf','timestamp']).any():raise ValueError('Missing or duplicate close in labels')
    for k in NUMERIC:
        if k in x:
            x[k]=pd.to_numeric(x[k],errors='raise')
            if not np.isfinite(x[k].dropna()).all():raise ValueError('Invalid '+k)
    for k in SWINGS:
        if k in x and not x[k].dropna().isin(['none','high','low']).all():raise ValueError('Use high, low or none for '+k)
    return x

def period(t):
    year=(t-pd.Timedelta(1,'ns')).year
    return 'development' if 2020<=year<=2023 else 'validation' if 2024<=year<=2025 else 'inspected 2026' if year==2026 else 'other history'

def evaluate(q,labels,tf,method,folds,grace=None):
    rows=[];times=[];errors=[];notes={}
    x=labels.loc[labels.tf.eq(tf)].set_index('timestamp').sort_index()
    if not x.index.isin(q.index).all():raise ValueError('Reference times must match closed candles')
    def note(t,msg):notes.setdefault(t,[]).append(msg)
    for field in COLUMNS:
        if field not in x:continue
        truth=x[field].dropna()
        if truth.empty:continue
        if field in SWINGS:
            scale=field.split('_')[0]
            got=pd.Series(np.select([q[scale+'_high_price'].notna(),q[scale+'_low_price'].notna()],['high','low'],default='none'),index=q.index)
        else:got=q[field]
        seen=set()
        for t,v in truth.items():
            i=q.index.get_loc(t)
            pred=got.iat[i]
            base=dict(timestamp=t,tf=tf,method=method,fold=int(folds[i]),period=period(t),field=field,
                      regime=x.at[t,'reviewer_regime'] if 'reviewer_regime' in x else None,expected=v)
            if field in NUMERIC:
                errors.append(dict(**base,observed=pred,absolute_error=abs(v-pred),missing=pd.isna(pred)))
                if pd.isna(pred):note(t,field+' missing')
                continue
            pred='none' if pd.isna(pred) else str(pred)
            rows.append(dict(**base,observed=pred,reason=q.lifecycle_reason.iat[i]))
            if pred!=v:note(t,f'{field} expected {v}, observed {pred}')
            if field not in EVENTS or v=='none':continue
            result='missed';delay=None
            for j in range(i,len(q)+1):
                if j>=len(q) or folds[j]!=folds[i] or q.index[j] not in truth.index:
                    result='incomplete';break
                if j>i and truth.at[q.index[j]]!="none":break
                if j not in seen and got.iat[j]==v:
                    seen.add(j);delay=j-i;result='delayed' if delay else 'on time';break
            times.append(dict(**base,result=result,delay_bars=delay,observed_at=q.index[i+delay] if delay is not None else None))
    return rows,times,errors,{t:' | '.join(n) for t,n in notes.items()}

def metrics(data):
    out=[]
    for split in [None,'period','fold','regime']:
        keys=['tf','method','field']+([split] if split else [])
        for key,g in data.groupby(keys,sort=False):
            n=len(g);accuracy=(g.expected==g.observed).mean()
            for label in sorted(set(g.expected)|set(g.observed)):
                a=g.expected.eq(label);b=g.observed.eq(label)
                tp=int((a&b).sum());fp=int((~a&b).sum());fn=int((a&~b).sum())
                out.append(dict(tf=key[0],method=key[1],field=key[2],split=split or 'overall',group=key[3] if split else 'all',
                    label=label,reviewed=n,correct=tp,false_positives=fp,missed=fn,
                    precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None,
                    false_discovery_pct=100*fp/(tp+fp) if tp+fp else None,missed_pct=100*fn/(tp+fn) if tp+fn else None,field_accuracy=accuracy))
    return pd.DataFrame(out)

def write_validation(z,rows,times,errors,coverage):
    z.writestr('LABELS.txt',GUIDE)
    data=pd.DataFrame(rows)
    if rows:
        z.writestr('label_scores.csv',metrics(data).to_csv(index=False))
        z.writestr('label_discrepancies.csv',data[data.expected.ne(data.observed)].to_csv(index=False))
        z.writestr('confusion.csv',data.groupby(['tf','method','field','expected','observed']).size().reset_index(name='count').to_csv(index=False))
    for k,v in [('event_timing',times),('numeric_errors',errors),('coverage',coverage)]:
        if v:z.writestr(k+'.csv',pd.DataFrame(v).to_csv(index=False))
