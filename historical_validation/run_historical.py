"""Run frozen four-pattern shortlist or all 418 variants on local BTCUSDT candles."""
import argparse,hashlib,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parent
ENGINE=ROOT/'V001/engine.zip'
CFG=json.loads((ROOT/'candidates.json').read_text())
def call(*args):
    subprocess.run([sys.executable,'-u',*map(str,args)],check=True)
def pack(folder,dest):
    files=['price_5.csv','price15.csv','selected_patterns.csv','issues.csv','run_metadata.json']+[f'bars__{tf}_Q143_quality.csv' for tf in (15,60,240)]
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
        for f in files:
            if not (folder/f).is_file():raise ValueError('Missing replay input '+f)
            z.write(folder/f,f)
def test_replay(replay,start,end):
    with zipfile.ZipFile(replay) as z:
        with z.open('price_5.csv') as f:t=pd.to_datetime(pd.read_csv(f,usecols=['timestamp']).timestamp,utc=True)
        if t.empty or t.iloc[0]!=start or t.iloc[-1]+pd.Timedelta(minutes=5)!=end or not t.diff().dropna().eq(pd.Timedelta(minutes=5)).all():raise ValueError('Replay coverage does not match requested inclusive UTC dates.')
        if not pd.read_csv(z.open('issues.csv')).empty:raise ValueError('Phase 1 prefix audit failed')
def main():
    p=argparse.ArgumentParser(description=__doc__)
    src=p.add_mutually_exclusive_group(required=True);src.add_argument('--candles',type=Path);src.add_argument('--replay',type=Path)
    p.add_argument('--start',required=True);p.add_argument('--end',required=True);p.add_argument('--mode',choices=['shortlist','all'],default='shortlist');p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();start=pd.Timestamp(a.start,tz='UTC');end=pd.Timestamp(a.end,tz='UTC')+pd.Timedelta(days=1)
    if start>=end:p.error('Invalid dates')
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    (out/'run_config.json').write_text(json.dumps({'start_utc':str(start),'end_exclusive_utc':str(end),'mode':a.mode,'candidates':CFG,'engine_sha256':hashlib.sha256(ENGINE.read_bytes()).hexdigest(),'research_only':True},indent=2),encoding='utf-8')
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)
        if a.candles:
            # Frozen phase 1/2 implementation, stage 2 exports all four geometries with Phase 1 prefix checks.
            with zipfile.ZipFile(ENGINE) as z:z.extractall(tmp/'engine')
            builder=tmp/'engine/app/locked_engine/locked_retest.py'
            inputs=out/'phase12_private'
            call(builder,a.candles.resolve(),'--start',a.start,'--end',a.end,'--stage',2,'--out',inputs)
            replay=out/'replay_private.zip';pack(inputs,replay)
        else:replay=a.replay.resolve()
        test_replay(replay,start,end)
        flags=['--shortlist'] if a.mode=='shortlist' else []
        call(ROOT/'V010/replay_selected.py','--engine',ENGINE,'--replay',replay,'--out',out/'three_patterns',*flags)
        with zipfile.ZipFile(replay) as z:z.extractall(tmp/'replay')
        call(ROOT/'V012-DT/replay_selected.py','--replay',tmp/'replay','--out',out/'double_top',*(['--one'] if a.mode=='shortlist' else []))
        if a.mode=='all':
            call(ROOT/'V011-DT/replay_portable.py','--replay',tmp/'replay','--out',out/'double_top_v011')
            call(ROOT/'V012-DT/replay_selected.py','--replay',tmp/'replay','--out',out/'double_top_v013','--context-policy','1h_bearish_4h_nonopposed','--shortlist')
            call(ROOT/'V014-DT/replay_portable.py','--replay',tmp/'replay','--out',out/'double_top_v014')

    s=pd.read_csv(out/'three_patterns/summary.csv');d=pd.read_csv(out/'double_top/summary.csv')
    if len(s)!=(3 if a.mode=='shortlist' else 120) or len(d)!=(1 if a.mode=='shortlist' else 200):raise ValueError('Unexpected configuration count')
    sm=s.rename(columns={'profit':'net_usdt','drawdown_pct':'closed_drawdown_pct'});sm['pattern']=sm.candidate.map({'BF-L01':'Bull Flag','BEF-L01':'Bear Flag','DB-L01':'Double Bottom'});sm['entry']='locked';sm['source']='V010'
    d['candidate']='DT-L01';d['pattern']='Double Top';d['source']='V012-DT'
    cols=['pattern','candidate','source','entry','variant','trades','net_usdt','win_rate','profit_factor','closed_drawdown_pct']
    both=pd.concat([sm[cols],d[cols]],ignore_index=True)
    if a.mode=='all':
        extra=[]
        for source,folder,count in [('V011-DT','double_top_v011',90),('V013-DT','double_top_v013',4),('V014-DT','double_top_v014',4)]:
            x=pd.read_csv(out/folder/'summary.csv')
            if len(x)!=count:raise ValueError('Unexpected challenger count: '+source)
            if source=='V011-DT':x['variant']=x['gate']+'__'+x['exit']
            x['pattern']='Double Top';x['candidate']='DT-L01';x['source']=source
            extra.append(x[cols])
        both=pd.concat([both,*extra],ignore_index=True)
    both['shortlisted']=False
    for c in CFG['candidates']:
        m=both.candidate.eq(c['candidate'])&both.variant.eq(c['variant'])&both.source.eq(c['engine'])
        if 'entry' in c:m &= both.entry.eq(c['entry'])
        if m.sum()!=1:raise ValueError('Frozen candidate missing or duplicated '+str(c))
        both.loc[m,'shortlisted']=True
    both.sort_values(['pattern','net_usdt'],ascending=[True,False]).to_csv(out/'all_results.csv',index=False)
    both[both.shortlisted].to_csv(out/'four_candidates.csv',index=False)
    print('\nFrozen shortlist results\n'+both[both.shortlisted].to_string(index=False))
    print('All reports:',out,'\nResearch only. No automatic strategy freeze.')
if __name__=='__main__':main()
