from pathlib import Path
import json
import pandas as pd

def record(folder,status,**details):
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=True)
    p=folder/'execution_status.json'; tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(status=status,**details),indent=2)); tmp.replace(p)

def verify(folder):
    folder=Path(folder)
    d=pd.read_csv(folder/'focused_experiments.csv'); b=pd.read_csv(folder/'focused_best_exploratory.csv')
    s=json.loads((folder/'AI_Evaluation.json').read_text())
    if len(d)!=90 or set(d.candidate)!=set(range(1,7)) or len(b)!=6 or d.duplicated(['candidate','experiment']).any() or len(d[d.experiment=='baseline'])!=6 or s['experiment_count']!=len(d): raise ValueError('Incomplete focused report')
    for r in d.itertuples():
        if not (folder/f'candidate_{r.candidate}_{r.experiment}_trades.csv').is_file(): raise ValueError('Missing trade evidence')
    if d.closed.sum()==0: raise ValueError('No closed trades; not a successful optimization')
    return dict(experiments=len(d),candidates=6,baseline_matches=int(d.loc[d.experiment=='baseline','baseline_reproduced'].sum()))
