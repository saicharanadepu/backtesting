import pandas as pd, zipfile,json,sys,time
from phase1_hierarchy import build,compute
from phase1_ui import structure

def test_report(path):
    with zipfile.ZipFile(path) as z:
        r=json.loads(z.read('report.json')); s={k:pd.read_csv(z.open(k+'.csv'),index_col=0,parse_dates=True) for k in ('entry','setup','direction','context')}
    for f in s.values():
        f['event']=f.event.fillna(''); f['pivot_close']=pd.to_datetime(f.pivot_close,utc=True)
    t=time.monotonic(); out=build(s,r); print('seconds',round(time.monotonic()-t,2)); print(out['hierarchy_tests.json']); assert all(x['repeat_identical'] for x in json.loads(out['hierarchy_tests.json'])['tests']); return out
if __name__=='__main__': test_report(sys.argv[1])
