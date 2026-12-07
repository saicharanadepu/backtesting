import tempfile
import time
import tracemalloc
from pathlib import Path
from backtesting_lab.historical_data import download,load
from backtesting_lab.context import build_context
from backtesting_lab.runner import run_batch
from smc_strategy_registry import STRATEGIES

def main():
    start=1735689600
    end=start+86400
    warm=start-499*60
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        coverage=download("BTC",warm,end,db=root/"history.sqlite")
        assert coverage["complete"],coverage
        data=load("BTC",warm,end,db=root/"history.sqlite")
        context=build_context(data)
        cache={}
        results=[]
        times=[]
        for name,signals in (("baseline",None),("seed",cache),("reuse",cache)):
            clock=time.perf_counter()
            result=run_batch(data,STRATEGIES["SMC02"][0],start=start,end=end,limit=50,db=root/(name+".sqlite"),prepared_context=context,signal_cache=signals)
            times.append(time.perf_counter()-clock)
            results.append(result)
            print(name,round(times[-1],3),"seconds",result["resolved"],"resolved",flush=True)
        assert results[0]==results[1]==results[2]
        print("Exact result equivalence; speedup:",round(times[0]/times[2],2),"cache entries:",len(cache),flush=True)
        tracemalloc.start()
        import copy
        snapshot=copy.deepcopy(cache)
        print("Copied cache allocation bytes:",tracemalloc.get_traced_memory()[0],flush=True)
        tracemalloc.stop()

if __name__=="__main__":
    main()
