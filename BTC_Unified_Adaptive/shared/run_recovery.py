"""Safe run selection and compatibility checks."""
import json
from pathlib import Path

KEYS=('pattern','timeframes','start','end','data_identity','orderflow_identity','versions','legacy_pipeline','candidate_group','candidate_only','lab_stage')

def list_runs(root):
    runs={}
    for p in Path(root).glob('*/research_scope.json'):
        try:
            scope=json.loads(p.read_text(encoding='utf-8'))
            if isinstance(scope,dict): runs[p.parent.name]=scope
        except (OSError,ValueError): pass
    return dict(sorted(runs.items(),key=lambda x:(Path(root)/x[0]).stat().st_mtime,reverse=True))

def recovery_issues(previous, expected):
    try:
        old=json.loads((Path(previous)/'research_scope.json').read_text(encoding='utf-8'))
        if not isinstance(old,dict): return ['invalid saved metadata']
    except (OSError,ValueError): return ['missing or unreadable saved metadata']
    issues=[]
    for key in KEYS:
        if key not in old or key not in expected:
            issues.append(f'{key}: missing metadata'); continue
        a,b=old[key],expected[key]
        if key=='timeframes' and isinstance(a,list) and isinstance(b,list):
            a,b=sorted(map(str,a)),sorted(map(str,b))
        if a!=b: issues.append(f'{key}: saved={a!r}; selected={b!r}')
    return issues

def validate_recovery(previous,current,expected,confirmed):
    return bool(confirmed and Path(previous).resolve()==Path(current).resolve() and not recovery_issues(previous,expected))
