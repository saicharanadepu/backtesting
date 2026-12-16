"""Local CPU pool; one coordinator, persistent per-trade checkpoints."""
import sys, json, sqlite3, hashlib, os
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
import multiprocessing as mp

def init(folder,cfg):
    global DATA, CONTEXT, RUN, MODELS, REGISTRY, P, CFG
    P=Path(folder); CFG=cfg
    sys.path.insert(0,cfg["root"])
    import pandas as pd
    from backtesting_lab.context import build_context
    from local_direction_runner import run_batch
    from local_price_action import MODELS as pa
    from smc_strategy_registry import STRATEGIES
    DATA=pd.read_pickle(P/"candles.pkl"); CONTEXT=build_context(DATA)
    RUN=run_batch; MODELS=pa; REGISTRY=STRATEGIES

def execute(task):
    sid,side=task.split("|"); parts=sid.split(":")
    model=parts[0] if parts[0] in MODELS else REGISTRY[parts[0]][0]
    db=P/(hashlib.sha256(task.encode()).hexdigest()+".sqlite3")
    out=RUN(DATA,model,start=CFG["start"],end=CFG["end"],limit=1,variant=parts[1] if len(parts)>1 else None,liquidity=len(parts)>2 and parts[2]=="LIQ",db=db,prepared_context=CONTEXT,timeframe=CFG["meta"]["Entry"],confirmation_frames=tuple(CFG["htf"]),direction=side)
    rows=out["cumulative"]
    w=sum(x["status"]=="TP2" for x in rows); l=sum(x["status"]=="SL" for x in rows)
    state="Completed" if out["target_reached"] else "Ended below target" if out["exhausted"] else "Running"
    if state=="Running" and not out["resolved"]: raise RuntimeError("No checkpoint progress")
    return {"Strategy":task,"Direction mode":side,"Resolved":w+l,"Wins":w,"Losses":l,"Win rate %":100*w/(w+l) if w+l else None,"Net R":sum(float(x.get("net_r") or 0) for x in rows),"State":state},[dict(x,Configuration=task) for x in rows]

def main(folder):
    p=Path(folder).resolve(); cfg=json.loads((p/"run.json").read_text(encoding="utf-8"))
    from results_dashboard import save_report
    with sqlite3.connect(p/"lock.sqlite3",timeout=0) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        meta=cfg["meta"]; report=Path.home()/".btc_intelligence_v1"/"reports"/(p.name+".json")
        old=json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
        results={x["Strategy"]:x for x in old.get("results",[])}; trades={}
        for row in old.get("trades",[]): trades.setdefault(row["Configuration"],[]).append(row)
        def publish():
            save_report(p.name,meta,list(results.values()),[row for group in trades.values() for row in group])
        workers=max(1,min(int(cfg.get("workers",2)),os.cpu_count() or 1,8))
        meta.update(Status="Running",Workers=workers); publish()
        todo=iter(task for task in cfg["ids"] if results.get(task,{}).get("State") not in ("Completed","Ended below target"))
        try:
            with ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context("spawn"),initializer=init,initargs=(str(p),cfg)) as pool:
                pending={}
                def submit(task):
                    if task is not None: pending[pool.submit(execute,task)]=task
                for _ in range(workers): submit(next(todo,None))
                while pending:
                    done,_=wait(pending,return_when=FIRST_COMPLETED)
                    for f in done:
                        task=pending.pop(f)
                        try:
                            summary,rows=f.result(); results[task]=summary; trades[task]=rows
                        except Exception as exc:
                            results[task]=dict(results.get(task,{}),Strategy=task,State="Failed",Error=str(exc))
                        publish()
                        print(task,results[task].get("Resolved",0),results[task]["State"],flush=True)
                        submit(task if results[task]["State"]=="Running" else next(todo,None))
            meta["Status"]="Finished with errors" if any(x["State"]=="Failed" for x in results.values()) else "Finished"
        except KeyboardInterrupt: meta["Status"]="Stopped"
        except Exception as exc: meta.update(Status="Failed",Error=str(exc))
        finally: publish()

if __name__=="__main__":
    mp.freeze_support()
    main(sys.argv[1])
