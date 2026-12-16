"""Experimental causal hierarchy; no promotion of baseline permissions."""
import pandas as pd
import numpy as np
import json, hashlib
from swing_review import evidence
ROLES=('entry','setup','direction','context')
def compute(f,lookback=10):
    f=f.copy(); f['event']=f.event.fillna(''); ev=evidence(f); empty=ev.iloc[:0]; by={t:list(g.itertuples(index=False)) for t,g in ev.groupby('confirmed_at')}; pos={t:i for i,t in enumerate(f.index)}
    levels={s:{} for s in ('internal','external')}; swings=[]; breaks=[]; states=[]; used=set()
    for row in f.itertuples():
        t=row.Index
        for scale,lv in levels.items():
            for side,(price,pivot) in list(lv.items()):
                key=(scale,side,pivot); crossed=row.close>price if side=='high' else row.close<price
                wick=row.high>price if side=='high' else row.low<price
                if crossed and key not in used:
                    breaks.append(dict(confirmed_at=t,scale=scale,side=side,level=price,pivot_close=pivot,event='CLOSE_BREAK')); used.add(key)
                elif wick and not crossed and key not in used: breaks.append(dict(confirmed_at=t,scale=scale,side=side,level=price,pivot_close=pivot,event='WICK_ONLY'))
        for e in by.get(t,()):
            i=pos[e.pivot_close]; past=f.iloc[max(0,i-lookback):i]; external=len(past)==lookback and (e.price>=past.high.max() if e.side=='high' else e.price<=past.low.min())
            for scale in ('internal','external') if external else ('internal',):
                levels[scale][e.side]=(e.price,e.pivot_close)
            swings.append(dict(confirmed_at=t,pivot_close=e.pivot_close,side=e.side,price=e.price,scale='external' if external else 'internal',reason='trailing_extreme' if external else 'local_pivot'))
        states.append(dict(confirmed_at=t,**{s+'_'+k:levels[s].get(k,(np.nan,None))[0] for s in levels for k in ('high','low')}))
    last={}
    for item in breaks:
        if item['event']=='CLOSE_BREAK':
            scale=item['scale']; side=item['side']; d=last.get(scale)
            item['event']='INITIAL_BREAK' if d is None else 'BOS' if d==side else 'CHOCH'; last[scale]=side
    b=pd.DataFrame(breaks,columns=['confirmed_at','scale','side','level','pivot_close','event'])
    s=pd.DataFrame(states).set_index('confirmed_at'); x=pd.DataFrame(swings,columns=['confirmed_at','pivot_close','side','price','scale','reason'])
    for scale in levels:
        d=b[(b.scale==scale)&b.event.isin(['BOS','CHOCH','INITIAL_BREAK'])].drop_duplicates('confirmed_at',keep='last').set_index('confirmed_at').side.map({'high':'UP','low':'DOWN'}); s[scale+'_direction']=d.reindex(s.index,method='ffill').fillna('UNKNOWN')
    width=(f.high.rolling(20).max()-f.low.rolling(20).min()); tr=pd.concat([f.high-f.low,(f.high-f.close.shift()).abs(),(f.low-f.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean(); efficiency=(f.close-f.close.shift(19)).abs()/f.close.diff().abs().rolling(19).sum().replace(0,np.nan)
    s['state']=np.select([width.isna()|tr.isna(),(width<=4*tr)&(efficiency<=.25),s.external_direction.eq('UNKNOWN'),s.internal_direction.ne(s.external_direction)],['INSUFFICIENT','RANGE_CANDIDATE','UNCERTAIN','PULLBACK_OR_TRANSITION'],default=s.external_direction)
    return x,b,s

def build(s,r):
    outputs={}; allx=[]; allb=[]; alls=[]; tests=[]; computed={k:compute(v) for k,v in s.items()}; start=pd.Timestamp(r['start'],unit='s',tz='UTC'); end=pd.Timestamp(r['end_exclusive'],unit='s',tz='UTC')
    for i,k in enumerate(ROLES):
        x,b,q=computed[k]; cut=len(s[k])//2; px,pb,pq=compute(s[k].iloc[:cut]); pd.testing.assert_frame_equal(q.iloc[:cut],pq); tests.append({'role':k,'prefix_state':'PASS','repeat_identical':all(a.to_csv()==c.to_csv() for a,c in zip((x,b,q),compute(s[k])))})
        x=x.copy(); x['role']=k
        if i<3:
            parent=computed[ROLES[i+1]][0]; parent=parent[parent.scale=='external'].sort_values('confirmed_at').drop_duplicates('confirmed_at',keep='last'); x=pd.merge_asof(x.sort_values('confirmed_at'),parent[['confirmed_at','pivot_close','side']].rename(columns={'confirmed_at':'parent_available','pivot_close':'parent_pivot','side':'parent_side'}),left_on='confirmed_at',right_on='parent_available',direction='backward') if len(parent) and len(x) else x
            x['parent_role']=ROLES[i+1]
        allx.append(x[(x.confirmed_at>start)&(x.confirmed_at<=end)]); allb.append(b.assign(role=k).loc[(b.confirmed_at>start)&(b.confirmed_at<=end)]); alls.append(q.loc[(q.index>start)&(q.index<=end)].assign(role=k).reset_index())
    for name,frames in [('hierarchy_swings',allx),('structural_breaks',allb),('hierarchy_states',alls)]: outputs[name+'.csv']=pd.concat(frames,ignore_index=True).to_csv(index=False)
    outputs['hierarchy_tests.json']=json.dumps({'tests':tests,'status':'EXPLORATORY','independent_accuracy':'PENDING','phase2_allowed':False,'limitations':'Parent is latest available external pivot, not finalized leg. Range heuristic and break labels require independent validation.'},indent=2)
    return outputs
