"""Single-process local backend. Run from a separate terminal with a prepared run folder."""
import sys, json, sqlite3, hashlib, os
from pathlib import Path

def main(folder):
    p=Path(folder).resolve()
    cfg=json.loads((p/"run.json").read_text(encoding="utf-8"))
    sys.path.insert(0,cfg["root"])
    import pandas as pd
    from backtesting_lab.context import build_context
    from local_direction_runner import run_batch
    from local_price_action import MODELS as PA_MODELS
    from smc_strategy_registry import STRATEGIES
    from results_dashboard import save_report
    with sqlite3.connect(p/"lock.sqlite3",timeout=0) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        data=pd.read_pickle(p/"candles.pkl")
        context=build_context(data)
        meta=cfg["meta"]
        report=Path.home()/".btc_backtesting"/"reports"/(p.name+".json")
        old=json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
        results={x["Strategy"]:x for x in old.get("results",[])}
        trades={}
        for row in old.get("trades",[]): trades.setdefault(row["Configuration"],[]).append(row)
        def publish():
            save_report(p.name,meta,list(results.values()),[row for group in trades.values() for row in group])
        meta["Status"]="Running"
        publish()
        try:
            for task in cfg["ids"]:
                if results.get(task,{}).get("State") in ("Completed","Ended below target"): continue
                sid,side=task.split("|")
                parts=sid.split(":")
                try:
                    model=parts[0] if parts[0] in PA_MODELS else STRATEGIES[parts[0]][0]
                    db=p/(hashlib.sha256(task.encode()).hexdigest()+".sqlite3")
                    while True:
                        out=run_batch(data,model,start=cfg["start"],end=cfg["end"],limit=1,variant=parts[1] if len(parts)>1 else None,liquidity=len(parts)>2 and parts[2]=="LIQ",db=db,prepared_context=context,timeframe=meta["Entry"],confirmation_frames=tuple(cfg["htf"]),direction=side)
                        rows=out["cumulative"]
                        w=sum(x["status"]=="TP2" for x in rows)
                        l=sum(x["status"]=="SL" for x in rows)
                        state="Completed" if out["target_reached"] else "Ended below target" if out["exhausted"] else "Running"
                        if state=="Running" and not out["resolved"]: raise RuntimeError("No checkpoint progress")
                        results[task]={"Strategy":task,"Direction mode":side,"Resolved":w+l,"Wins":w,"Losses":l,"Win rate %":100*w/(w+l) if w+l else None,"Net R":sum(float(x.get("net_r") or 0) for x in rows),"State":state}
                        trades[task]=[dict(x,Configuration=task) for x in rows]
                        publish()
                        print(task,w+l,state,flush=True)
                        if state!="Running": break
                except Exception as exc:
                    results[task]=dict(results.get(task,{}),Strategy=task,State="Failed",Error=str(exc))
                    publish()
            meta["Status"]="Finished with errors" if any(x["State"]=="Failed" for x in results.values()) else "Finished"
        except KeyboardInterrupt:
            meta["Status"]="Stopped"
        finally:
            publish()

if __name__=="__main__":
    main(sys.argv[1])
