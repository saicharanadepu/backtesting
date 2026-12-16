"""Research-only frozen pattern dispatch. Never used by live execution."""
import json
from pathlib import Path

def configurations():
    return [json.loads(Path(__file__).with_name('double_top_frozen.json').read_text())]

def run_frozen(pattern, data, start, end, folder='', progress=lambda n,t,label:None):
    if pattern.strip().lower().replace('_',' ') != 'double top':
        raise ValueError('No frozen configuration for this pattern')
    from phase30815 import run
    rec=run(data,start,end,folder,progress)
    t=rec['profit_exit_trades']
    return t[(t.cohort=='A_original') & (t['mode']=='retest') & (t.rule=='momentum') & (t.min_net_r==0)].copy()
