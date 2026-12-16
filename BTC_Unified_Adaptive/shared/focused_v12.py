"""Frozen candidate event-study optimization; all results exploratory."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries
from local_geometry_validation import metrics
from local_geometry_optimization import confirmation_features, filter_confirmations

def run(frame,found,start,end,dest,progress=lambda *a:None):
    dest=Path(dest)/"unified"; dest.mkdir(parents=True,exist_ok=True)
    configs=pd.read_csv(Path(__file__).with_name('V12_Frozen_Candidates.csv'))
    frame=frame[frame.timestamp<end].reset_index(drop=True)
    found=found[(found.detected_at>=start)&(found.detected_at<end)&(found.pattern=='Liquidity Sweep Reversal')]
    c=frame.close.astype(float); eff=(c-c.shift(20))/c.diff().abs().rolling(20).sum().replace(0,np.nan)
    regime=pd.Series(np.select([eff>=.25,eff<=-.25],['UP','DOWN'],default='SIDEWAYS'),index=frame.timestamp.to_numpy()).where(eff.notna().to_numpy(),'UNKNOWN')
    features=confirmation_features(frame); rows=[]; comparisons=[]
    for i,cfg in enumerate(configs.to_dict('records')):
        base=dict(buffer=float(cfg['buffer_atr']),nearest=bool(cfg['nearest']),rr=float(cfg['rr']),max_risk=float(cfg['max_risk_atr']),horizon=80)
        variants=[('baseline',{},(0,'OFF',0))]+[(f'buffer_{v}',{'buffer':v},(0,'OFF',0)) for v in (.1,.25,.5,.75,1.) if v!=base['buffer']]+[(f'rr_{v}',{'rr':v},(0,'OFF',0)) for v in (1.5,2.,3.,4.) if v!=base['rr']]+[(f'horizon_{v}',{'horizon':v},(0,'OFF',0)) for v in (40,120)]+[('nearest_toggle',{'nearest':not base['nearest']},(0,'OFF',0)),('volume_1',{},(1,'OFF',0)),('volume_1.5',{},(1.5,'OFF',0)),('rsi',{},(0,'RSI',0)),('body',{},(0,'OFF',.5))]
        baseline=None; cache={}
        for j,(name,changes,filters) in enumerate(variants):
            progress(i,j,len(variants),name)
            settings={**base,**changes}; key=tuple(sorted(settings.items()))
            if key not in cache:
                t=simulate_entries(frame,found,**settings)
                t=t[(t.signal_at>=start)&(t.exit_at<end)&(t.method==cfg['method'])&(t.side==cfg['side'])&(t.signal_at.map(regime)==cfg['market'])]
                cache[key]=t
            t=filter_confirmations(cache[key],features,*filters); m=metrics(t)
            if name=='baseline':
                baseline=m; matched=m['closed']==cfg['closed'] and abs(m['net_r']-cfg['net_r'])<1e-6
            row=dict(pattern=cfg["pattern"],version="V1.2.2",candidate=i+1,market=cfg['market'],side=cfg['side'],method=cfg['method'],experiment=name,**settings,volume=filters[0],momentum=filters[1],body=filters[2],**m,baseline_reproduced=matched,delta_r=m['net_r']-baseline['net_r'],qualification='INSUFFICIENT_TRADES' if m['closed']<100 else 'EXPLORATORY_ONLY')
            rows.append(row)
            t.assign(candidate=i+1,experiment=name).to_csv(dest/f'candidate_{i+1}_{name}_trades.csv',index=False)
            pd.DataFrame(rows).to_csv(dest/'focused_experiments.csv',index=False)
        group=pd.DataFrame([r for r in rows if r['candidate']==i+1]); best=group.sort_values('net_r',ascending=False).iloc[0].to_dict(); best['decision']='EXPLORATORY_ONLY' if matched else 'BASELINE_MISMATCH' ; comparisons.append(best)
        pd.DataFrame(comparisons).to_csv(dest/'focused_best_exploratory.csv',index=False)
    result=pd.DataFrame(rows)
    if result.empty: raise RuntimeError("No focused experiments evaluated")
    summary={"engine":"V1.2.2","pattern":"Liquidity Sweep Reversal","status":"COMPLETED" if result.closed.sum()>0 else "NO_CLOSED_TRADES","experiment_count":len(result),"baseline_reproduced":int(result.loc[result.experiment=="baseline","baseline_reproduced"].sum()),"candidates":json.loads(pd.DataFrame(comparisons).to_json(orient="records")),"decision":"Exploratory only; no independent validation"}
    (dest/"AI_Evaluation.json").write_text(json.dumps(summary,indent=2))
    return result
