"""Bounded real-market pilot; no production writes."""
import tempfile
import csv
import os
import time
from pathlib import Path
from backtesting_lab.historical_data import download,load
from backtesting_lab.context import build_context
from backtesting_lab.runner import run_batch
from smc_strategy_registry import STRATEGIES

def main():
    start=1735689600
    end=start+3*86400
    warm=start-499*60
    summaries=[]
    with tempfile.TemporaryDirectory() as folder:
        cache=Path(folder)/"history.sqlite3"
        db=Path(folder)/"results.sqlite3"
        report=download("BTC",warm,end,db=cache)
        print("Pilot coverage:",report,flush=True)
        assert report["complete"]
        data=load("BTC",warm,end,db=cache)
        context=build_context(data)
        ids=os.environ.get("PILOT_STRATEGIES","SMC01,SMC02,SMC03").split(",")
        peer=None
        if "DOW09" in ids:
            eth_report=download("ETH",warm,end,db=cache)
            assert eth_report["complete"],eth_report
            peer=load("ETH",warm,end,db=cache)
        for sid in ids:
            clock=time.monotonic()
            print(f"Starting {sid}",flush=True)
            def progress(resolved,target):
                print(f"{sid}: {resolved}/{target} resolved; elapsed {time.monotonic()-clock:.1f}s",flush=True)
            result=run_batch(data,STRATEGIES[sid][0],start=start,end=end,limit=50,db=db,prepared_context=context,progress=progress,peer=peer if sid=="DOW09" else None)
            rows=result["cumulative"]
            wins=sum(r["status"]=="TP2" for r in rows)
            losses=sum(r["status"]=="SL" for r in rows)
            assert wins+losses==result["resolved"]
            assert result["exhausted"] or result["resolved"]==50
            summary=dict(strategy=sid,resolved=wins+losses,wins=wins,losses=losses,win_rate=100*wins/(wins+losses) if wins+losses else None,expired=sum(r["status"]=="EXPIRED" for r in rows),net_r=sum(float(r.get("net_r") or 0) for r in rows),seconds=round(time.monotonic()-clock,2))
            summaries.append(summary)
            print(summary,flush=True)
            with open(os.environ.get("PILOT_REPORT","market_pilot_report.csv"),"w",newline="") as output:
                writer=csv.DictWriter(output,fieldnames=list(summary))
                writer.writeheader()
                writer.writerows(summaries)

if __name__=="__main__":
    main()
