"""Network smoke test, isolated temporary storage, no production writes."""
import tempfile
from pathlib import Path
from backtesting_lab.historical_data import download, load
from backtesting_lab.runner import run_batch, MODELS
from backtesting_lab.context import build_context

def main():
    start=1735689600
    end=start+120*60
    warm=start-499*60
    with tempfile.TemporaryDirectory() as folder:
        cache=Path(folder)/"history.sqlite3"
        results=Path(folder)/"results.sqlite3"
        report=download("BTC",warm,end,db=cache)
        print("Coverage:",report,flush=True)
        assert report["complete"],report
        data=load("BTC",warm,end,db=cache)
        context=build_context(data)
        result=run_batch(data,"Strict",start=start,end=end,limit=2,db=results,prepared_context=context)
        print("Real detector result:",result,flush=True)
        assert result["exhausted"] or result["resolved"]==2

if __name__=="__main__":
    main()
