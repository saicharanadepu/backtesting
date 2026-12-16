"""Causal experimental market conditions; no change to baseline permissions."""
import pandas as pd
import numpy as np
import json
from phase1_hierarchy import ROLES

def classify(f,q,width_limit=4,eff_limit=.25):
    q=q.copy(); f=f.reindex(q.index)
    tr=pd.concat([f.high-f.low,(f.high-f.close.shift()).abs(),(f.low-f.close.shift()).abs()],axis=1).max(axis=1)
    atr=tr.rolling(14).mean().shift().replace(0,np.nan)
    width=(f.high.rolling(20).max()-f.low.rolling(20).min())/atr
    travel=f.close.diff().abs().rolling(19).sum(); eff=(f.close-f.close.shift(19)).abs()/travel.replace(0,np.nan); eff=eff.mask(travel.eq(0),0)
    d=q.external_direction; i=q.internal_direction; prior=d.shift(); changed=d.isin(['UP','DOWN']) & prior.isin(['UP','DOWN']) & d.ne(prior)
    broken=(prior.eq('UP') & f.close.lt(q.external_low.shift())) | (prior.eq('DOWN') & f.close.gt(q.external_high.shift()))
    body=(f.close-f.open).abs()/atr
    confirmed=changed & broken & body.ge(1)
    ready=width.notna() & eff.notna(); aligned=d.eq(i)&d.isin(['UP','DOWN']); conflict=d.isin(['UP','DOWN'])&i.isin(['UP','DOWN'])&d.ne(i)
    span=(q.external_high-q.external_low).where(lambda x:x>0)
    depth=pd.Series(np.where(d.eq('UP'),(q.external_high-f.close)/span,np.where(d.eq('DOWN'),(f.close-q.external_low)/span,np.nan)),index=q.index)
    state=np.select([~ready,confirmed,changed|broken,(width<=width_limit)&(eff<=eff_limit),conflict&depth.between(0,1),conflict,aligned&d.eq('UP'),aligned&d.eq('DOWN')],['INSUFFICIENT','REVERSAL_RULE_CONFIRMED','TRANSITION','CONSOLIDATION_CANDIDATE','PULLBACK_CANDIDATE','TRANSITION','UPTREND','DOWNTREND'],default='UNCERTAIN')
    out=pd.DataFrame({'condition':state,'external_direction':d,'internal_direction':i,'width_atr':width,'efficiency':eff,'body_atr':body,'pullback_depth_proxy':depth,'prior_level_broken':broken,'direction_changed':changed},index=q.index)
    out['duration_bars']=out.groupby(out.condition.ne(out.condition.shift()).cumsum()).cumcount()+1
    return out

def build(frames,report):
    from phase1_hierarchy import compute
    start=pd.Timestamp(report['start'],unit='s',tz='UTC'); end=pd.Timestamp(report['end_exclusive'],unit='s',tz='UTC'); rows=[]; summaries=[]; tests=[]
    for role in ROLES:
        f=frames[role]; q=compute(f)[2]; base=classify(f,q); cut=len(f)//2
        pd.testing.assert_frame_equal(base.iloc[:cut],classify(f.iloc[:cut],q.iloc[:cut])); pd.testing.assert_frame_equal(base,classify(f,q)); tests.append({'role':role,'classifier_prefix':'PASS','repeat':'PASS'})
        for w,e in [(3,.2),(4,.25),(5,.3)]:
            x=classify(f,q,w,e); x=x.loc[(x.index>start)&(x.index<=end)].copy(); x['role']=role
            for state,count in x.condition.value_counts().items(): summaries.append({'role':role,'width_limit':w,'efficiency_limit':e,'condition':state,'count':int(count)})
            if (w,e)==(4,.25): rows.append(x.reset_index())
    return {'market_conditions_v110.csv':pd.concat(rows,ignore_index=True).to_csv(index=False),'market_condition_comparison.csv':pd.DataFrame(summaries).to_csv(index=False),'market_condition_status.json':json.dumps({'version':'Phase1.10','tests':tests,'status':'EXPLORATORY','phase2_allowed':False,'limitations':'Rule-confirmed reversal is not independently verified. Pullback depth is a level-span proxy, not leg retracement. Thresholds exploratory; containment misses and strong/weak swing validation pending. Prefix check isolates classifier on causal hierarchy inputs.'},indent=2)}
