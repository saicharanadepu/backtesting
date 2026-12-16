"""Automated evidence, not independent accuracy labels."""
import pandas as pd
import hashlib, json
from swing_review import evidence

def build(s,a,r,structure):
    files={}; piv=[]; transitions=[]; states=[]; repeats=[]; comparisons=[]
    start=pd.Timestamp(r['start'],unit='s',tz='UTC'); end=pd.Timestamp(r['end_exclusive'],unit='s',tz='UTC')
    for role,f in s.items():
        q=f.loc[(f.index>start)&(f.index<=end)]
        ev=evidence(f); ev=ev[(ev.confirmed_at>start)&(ev.confirmed_at<=end)].copy(); ev['role']=role; piv.append(ev)
        prev=f.trend.shift(); t=f.loc[(f.trend!=prev)&(f.index>start)&(f.index<=end),['trend','pivot_close','event']].copy(); t['previous']=prev; t['role']=role; t['confirmation_minutes']=(t.index.to_series()-t.pivot_close).dt.total_seconds()/60; transitions.append(t.reset_index(names='confirmed_at'))
        for state,count in q.trend.value_counts().items(): states.append(dict(role=role,state=state,bars=int(count),interpretation='mixed structure; range not established' if state=='UNCERTAIN' else state))
        bars=f[['open','high','low','close']]; again=structure(bars,r['pivot']); x=f.to_csv(); y=again.to_csv(); repeats.append(dict(role=role,original_sha256=hashlib.sha256(x.encode()).hexdigest(),repeat_sha256=hashlib.sha256(y.encode()).hexdigest(),identical=x==y))
        for n in range(1,6):
            v=structure(bars,n); w=v.reindex(q.index); known=w.trend.isin(['UP','DOWN']); comparisons.append(dict(role=role,pivot=n,bars=len(w),up=int(w.trend.eq('UP').sum()),down=int(w.trend.eq('DOWN').sum()),uncertain=int(w.trend.eq('UNCERTAIN').sum()),unknown=int(w.trend.eq('UNKNOWN').sum()),changes=int(w.trend.ne(v.trend.shift().reindex(w.index)).sum()),baseline_agreement=float(w.trend.eq(q.trend).mean()),confirmation_minutes=n*r['roles_minutes'][role],status='EXPLORATORY_NOT_ACCURACY'))
    for name,frame in [('swing_evidence',pd.concat(piv)),('trend_transitions',pd.concat(transitions)),('market_structure_states',pd.DataFrame(states)),('pivot_comparison',pd.DataFrame(comparisons)),('reproducibility',pd.DataFrame(repeats))]: files[name+'.csv']=frame.to_csv(index=False)
    files['validation_gates.json']=json.dumps({'1.1':'Independent labels pending; swing evidence included','1.2':'Transition evidence included; independent reversal accuracy pending','1.3':'Mixed structure counts included; genuine consolidation classifier pending','1.4':'Widths 1–5 exploratory comparison; independent accuracy pending','1.5':'Same-input structure recomputation '+('passed' if all(x['identical'] for x in repeats) else 'failed')+'; separate full run pending','phase2_allowed':False},indent=2)
    return files
