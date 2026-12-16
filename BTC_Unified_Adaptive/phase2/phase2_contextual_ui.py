import hashlib,json,time,zipfile,re,threading,queue
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
from phase1_ui import audit,MAP
from phase2_contextual import run

def render(st,load,start_date,end_date):
    st.subheader('Phase 1 + Phase 2.04 · Contextual price action research')
    st.warning('Exploratory only: V1.13 direction and heuristic regime; independent validation pending. Existing geometry detectors, not certified pattern recognition.')
    st.caption('4H context (reported), 1H routing, 15M pattern, 5M execution. Early / Breakout / Retest. 1:2 RR, 0.25 ATR buffer, maximum 4 ATR stop, 6h timeout.')
    fee=st.number_input('Fee per side (%)',0.,1.,.04,key='ctxfee'); slip=st.number_input('Slippage per side (%)',0.,1.,.02,key='ctxslip'); minimum=st.number_input('Minimum completed trades',1,100000,500,key='ctxmin')
    root=Path.home()/'.btc_backtesting'/'contextual_reports'; root.mkdir(parents=True,exist_ok=True)
    if st.button('Run Phase 1 + Phase 2',type='primary'):
        st.session_state.pop('ctx_report',None); log=st.empty(); bar=st.progress(0,text='Stage progress'); started=time.monotonic(); messages=queue.Queue()
        def progress(msg): messages.put(msg)
        def wait(fn):
            with ThreadPoolExecutor(max_workers=1) as pool:
                future=pool.submit(fn); msg='Starting'; last=0.
                while True:
                    try:
                        while True: msg=messages.get_nowait()
                    except queue.Empty: pass
                    match=re.search(r'(\d+)/(\d+)',msg)
                    if match and int(match[2]): last=min(1.,int(match[1])/int(match[2])); bar.progress(last,text='Current substage progress (not overall)')
                    else: bar.progress(0,text='Current substage: total unavailable')
                    log.info(f'{msg} · {time.monotonic()-started:.0f}s elapsed · worker {"finished" if future.done() else "active"}')
                    if future.done(): return future.result()
                    time.sleep(.5)
        try:
            start=pd.Timestamp(start_date,tz='UTC'); end=pd.Timestamp(end_date,tz='UTC')+pd.Timedelta(days=1)
            log.info('Loading historical candles'); data=load()
            frames,aligned,meta=wait(lambda:audit(data,int(start.timestamp()),int(end.timestamp()),MAP['15M'],2,progress)); del aligned,data
            digest=hashlib.sha256((json.dumps(meta,sort_keys=True)+''.join(hashlib.sha256(Path(__file__).with_name(n).read_bytes()).hexdigest() for n in ['phase2_contextual.py','local_pattern_geometry.py','phase1_v113.py','phase1_hierarchy.py','phase1_market.py'])).encode()).hexdigest()
            result=wait(lambda:run(frames,start,end,fee/100,slip/100,int(minimum),progress,root/(digest+'.pkl')))
            log.info('Writing combined archive'); path=root/(f'Phase1_Phase2_04_{time.time_ns()}.zip'); tmp=path.with_suffix('.tmp')
            with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
                for i,(k,v) in enumerate(result.items(),1):
                    log.info(f'Writing {k} · {i}/{len(result)}'); bar.progress(i/len(result),text='Report files')
                    with z.open(k+'.csv','w') as out: v.to_csv(out,index=False,chunksize=10000)
                z.writestr('metadata.json',json.dumps(dict(meta,phase='2.04',fee=fee/100,slippage=slip/100,minimum=minimum,independent_accuracy=None,phase2_allowed=False,limitations='Exploratory override; 4H context recorded not hard filter; fixed routing; geometry heuristic; no 5M trigger beyond next open; liquidity sweep deferred; missing entry models may have zero signals; stop-first; chronological holdout; scanner checkpoint only'),indent=2))
            tmp.replace(path); st.session_state['ctx_report']=str(path); bar.progress(1.,text='Completed'); log.success('Combined execution completed')
        except Exception as exc: st.exception(exc)
    saved=sorted(root.glob('*.zip'),reverse=True)
    if saved:
        selected=st.selectbox('Saved combined report',saved,format_func=lambda p:p.name)
        with zipfile.ZipFile(selected) as z:
            for name in ['catalog','pattern_summary','group_summary','portfolio_summary','failure_comparison']:
                st.write(name.replace('_',' ').title()); st.dataframe(pd.read_csv(z.open(name+'.csv')) if z.getinfo(name+'.csv').file_size>1 else pd.DataFrame(),use_container_width=True)
        with selected.open('rb') as f: st.download_button('Download combined report',f,selected.name,'application/zip')
