"""Independent background job coordinator, launched as a separate process."""
import concurrent.futures as cf
import multiprocessing as mp
import json, os, sys, time, queue
from pathlib import Path
from parallel_backtest_worker import init_worker, execute_strategy
from results_dashboard import save_report

def write(path,obj):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,default=str),encoding="utf-8")
    os.replace(tmp,path)

def main(folder):
    p=Path(folder)
    cfg=json.loads((p/"job.json").read_text())
    meta=cfg["meta"]
    ids=cfg["ids"]
    states={sid:{"Strategy":sid,"State":"Queued"} for sid in ids}
    results=[]; trades=[]
    def publish():
        write(p/"status.json",dict(meta=meta,states=list(states.values()),finished=len(results),heartbeat=time.time()))
    try:
        meta["Status"]="Running"; publish()
        ctx=mp.get_context("spawn")
        with ctx.Manager() as manager:
            events=manager.Queue()
            with cf.ProcessPoolExecutor(max_workers=min(cfg["workers"],len(ids)),mp_context=ctx,initializer=init_worker,initargs=(cfg["root"],str(p/"candles.pkl"),events)) as pool:
                pending={pool.submit(execute_strategy,sid,cfg["start"],cfg["end"],meta["Entry"],tuple(cfg["htf"]),cfg["batch"],str(p),(sid.rsplit("|",1)[1] if "|" in sid else cfg.get("direction","Both"))):sid for sid in ids}
                while pending:
                    stopping=(p/"stop").exists()
                    if stopping:
                        meta["Status"]="Stopping"
                        for f in pending: f.cancel()
                    try:
                        for _ in range(1000):
                            sid,update=events.get_nowait()
                            if states[sid]["State"] not in ("Completed","Failed","Cancelled","Ended below target","Stopped below target"): states[sid].update(update)
                    except queue.Empty: pass
                    done,_=cf.wait(pending,timeout=1,return_when=cf.FIRST_COMPLETED)
                    for f in done:
                        sid=pending.pop(f)
                        try:
                            summary,rows=f.result()
                            trades.extend(dict(row,Configuration=sid) for row in rows)
                        except cf.CancelledError: summary={"Strategy":sid,"State":"Cancelled"}
                        except Exception as exc: summary={"Strategy":sid,"State":"Failed","Error":str(exc)}
                        states[sid].update(summary); results.append(summary)
                    if done: save_report(p.name,meta,results,trades)
                    publish()
        meta["Status"]="Stopped" if (p/"stop").exists() else ("Finished with errors" if any(x["State"]=="Failed" for x in results) else "Finished")
    except Exception as exc:
        meta["Status"]="Failed"; meta["Error"]=str(exc)
    finally:
        save_report(p.name,meta,results,trades); publish()

if __name__=="__main__": main(sys.argv[1])
