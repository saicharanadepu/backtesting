"""Causal OHLC challenger, not independent ground truth."""
import pandas as pd
import numpy as np
import json
from phase1_v117 import read, VERSIONS, KEY
STAGES=['Phase 1.18 OHLC challenger','Phase 1.18 disagreement and event diagnostics','Phase 1.18 review prioritization']
def challenger(f):
    f=f.sort_index(); h,l,c=f.high,f.low,f.close
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    atr=tr.rolling(14,min_periods=14).mean(); hi=h.shift().rolling(20).max(); lo=l.shift().rolling(20).min()
    move=c-c.shift(20); efficiency=move.abs()/c.diff().abs().rolling(20).sum().replace(0,np.nan)
    direction=np.select([(move>2*atr)&(efficiency>=.3),(move< -2*atr)&(efficiency>=.3),(efficiency<=.2)&((hi-lo)<=6*atr)],['UP','DOWN','SIDEWAYS'],default='UNCERTAIN')
    direction=pd.Series(direction,index=f.index).where(atr.notna()&hi.notna(),'UNCERTAIN')
    out=pd.DataFrame({'candidate_direction':direction,'atr':atr,'prior_high':hi,'prior_low':lo,'efficiency':efficiency,'break_up':c>hi,'break_down':c<lo,'rejected_up':(h>hi)&(c<=hi),'rejected_down':(l<lo)&(c>=lo)},index=f.index)
    for n in (2,5):
        # Pivot is reported at confirmation close, never at pivot time.
        for name,s,fn in [('high',h,'max'),('low',l,'min')]:
            w=s.rolling(2*n+1); extreme=getattr(w,fn)(); unique=w.apply(lambda a: (a==a[n]).sum()==1,raw=True).eq(1)
            out[f'pivot_{name}_{n}']=s.shift(n).where(s.shift(n).eq(extreme)&unique)
    return out

def build(frames,report,extra,progress=lambda _:None):
    progress(STAGES[0]); d=read(extra['v117_predictions.csv']); d.confirmed_at=pd.to_datetime(d.confirmed_at,utc=True)
    q=pd.concat([challenger(f).assign(role=k).reset_index(names='confirmed_at') for k,f in frames.items()]); q.confirmed_at=pd.to_datetime(q.confirmed_at,utc=True)
    d=d.merge(q,on=KEY,how='left',validate='one_to_one'); assert d.candidate_direction.notna().all()
    progress(STAGES[1]); d['version_disagreement']=d[VERSIONS].nunique(axis=1)>1; d['changed_115_116']=d.v115.ne(d.v116)
    d['challenger_disagreement']=d.v116.ne(d.candidate_direction); d['event_present']=d.external_event.fillna('').ne('')
    d['potential_unreported_break']=(d.break_up|d.break_down)&~d.event_present
    d['potential_rejection']=d.rejected_up|d.rejected_down
    d['candidate_swing']=d.filter(regex='^pivot_').notna().any(axis=1)
    rows=[]
    for role,g in d.groupby('role'):
        for v in VERSIONS:
            rows.append(dict(role=role,version=v,candles=len(g),challenger_agreement=g[v].eq(g.candidate_direction).mean(),changed_115_116=int(g.changed_115_116.sum()),independent_accuracy=None))
    progress(STAGES[2]); d['priority']=3*d.event_present.astype(int)+2*d.changed_115_116.astype(int)+d.challenger_disagreement.astype(int)+d.potential_unreported_break.astype(int)+d.potential_rejection.astype(int)+d.candidate_swing.astype(int)
    queue=d.sort_values(['priority','role','confirmed_at'],ascending=[False,True,True]).copy(); queue['reviewed_direction']=''; queue['review_notes']=''
    return {'v118_diagnostics.csv':d.to_csv(index=False),'v118_review_queue.csv':queue.to_csv(index=False),'v118_comparison.csv':pd.DataFrame(rows).to_csv(index=False),'v118_status.json':json.dumps({'phase2_allowed':False,'independent_accuracy':None,'candidate_only':True,'rows':len(d),'disagreements':int(d.changed_115_116.sum()),'parameters':{'lookback':20,'atr':14,'pivot_confirmation':[2,5]}})}

def render(st,blob):
    import zipfile,io
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        q=read(z.read('v118_review_queue.csv')); m=read(z.read('v118_comparison.csv'))
    st.subheader('Phase 1.18 · Failure investigation'); st.warning('OHLC challenger is a heuristic, not verified truth. Agreement is not accuracy. Review candidates using the independent review panel below.')
    st.dataframe(m); role=st.selectbox('Failure investigation role',q.role.unique(),key='v118_role'); st.dataframe(q[q.role.eq(role)].head(100)); st.download_button('Download prioritized review queue',q.to_csv(index=False),'v118_review_queue.csv')
