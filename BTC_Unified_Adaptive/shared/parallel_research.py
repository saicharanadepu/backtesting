import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED

def _init(frame,found):
    global _frame,_found,_cache
    _frame,_found,_cache=frame,found,{}

def _run(kwargs):
    from adaptive_entry_v11 import adaptive_entries
    return adaptive_entries(_frame,_found,simulation_cache=_cache,**kwargs)

def execute(frame,found,jobs,workers,check_cancel):
    if workers<=1:
        from adaptive_entry_v11 import adaptive_entries
        cache={}
        for job in jobs:
            check_cancel()
            yield job,adaptive_entries(frame,found,simulation_cache=cache,**job)
        return
    pool=ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context("spawn"),initializer=_init,initargs=(frame,found))
    pending={}
    iterator=iter(jobs)
    def submit():
        job=next(iterator,None)
        if job is not None: pending[pool.submit(_run,job)]=job
    try:
        for _ in range(workers): submit()
        while pending:
            check_cancel()
            done,_=wait(pending,timeout=.5,return_when=FIRST_COMPLETED)
            for future in done:
                job=pending.pop(future)
                yield job,future.result()
                submit()
    finally:
        for future in pending: future.cancel()
        pool.shutdown(wait=True,cancel_futures=True)
