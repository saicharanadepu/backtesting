"""Spawn-safe worker module; no Streamlit calls in child processes."""
import sys
import inspect
import hashlib
from pathlib import Path


def init_worker(root, data_path, events):
    global DATA, CONTEXT, EVENTS, RUN, STRATEGIES
    sys.path.insert(0, root)
    import pandas as pd
    from backtesting_lab.context import build_context
    from local_direction_runner import run_batch
    from smc_strategy_registry import STRATEGIES
    DATA = pd.read_pickle(data_path)
    CONTEXT = build_context(DATA)
    EVENTS = events
    RUN = run_batch


def execute_strategy(sid, start, end, timeframe, htf, batch_size, checkpoint_root, direction="Both"):
    if '|' in sid:
        direction = sid.split('|',1)[1]
    parts = sid.split('|',1)[0].split(':')
    from local_price_action import MODELS as PA_MODELS
    model = parts[0] if parts[0] in PA_MODELS else STRATEGIES[parts[0]][0]
    db = Path(checkpoint_root) / (hashlib.sha256(sid.encode()).hexdigest() + '.sqlite3')
    EVENTS.put((sid, {'State': 'Running'}))
    callbacks = 0
    previous = None
    def progress(resolved, limit):
        nonlocal callbacks
        callbacks += 1
        if callbacks == 1 or callbacks % 10 == 0:
            EVENTS.put((sid, {'Progress callbacks': callbacks, 'Current batch resolved': resolved}))
    kwargs = dict(start=start, end=end, limit=batch_size, variant=parts[1] if len(parts)>1 else None,
                  liquidity=len(parts)>2 and parts[2]=='LIQ', db=db, prepared_context=CONTEXT,
                  timeframe=timeframe, confirmation_frames=htf, progress=progress, direction=direction)
    inspect.signature(RUN).bind(DATA, model, **kwargs)
    while True:
        if (Path(checkpoint_root)/"stop").exists():
            return (dict(summary,State="Stopped") if previous is not None else {"Strategy":sid,"State":"Cancelled"}), (rows if previous is not None else [])
        result = RUN(DATA, model, **kwargs)
        rows = result['cumulative']
        wins = sum(x.get('status')=='TP2' for x in rows)
        losses = sum(x.get('status')=='SL' for x in rows)
        n = wins+losses
        summary = {'Strategy':sid, 'Resolved':n, 'Wins':wins, 'Losses':losses,
                   'Win rate %':round(100*wins/n,2) if n else None,
                   'Net R':round(sum(float(x.get('net_r') or 0) for x in rows),3),
                   'Active':bool(result.get('active')), 'History exhausted':bool(result.get('exhausted')),
                   '500 target reached':n>=500, 'State':'Running'}
        summary["Direction mode"]=direction
        for label,side in (("BUY","Long"),("SELL","Short")):
            subset=[x for x in rows if x.get("side")==side]
            w=sum(x.get("status")=="TP2" for x in subset)
            l=sum(x.get("status")=="SL" for x in subset)
            summary.update({label+" Resolved":w+l,label+" Wins":w,label+" Losses":l,
                            label+" Win rate %":round(100*w/(w+l),2) if w+l else None,
                            label+" Net R":round(sum(float(x.get("net_r") or 0) for x in subset),3)})
        EVENTS.put((sid, summary.copy()))
        if n>=500 or result.get('target_reached') or result.get('exhausted'):
            summary['State']='Completed' if n>=500 else 'Ended below target'
            return summary, rows
        if result.get('resolved',0)==0 and not result.get('active'):
            summary['State']='Stopped below target'
            return summary, rows
        # Guard against repeated identical checkpoint results.
        fingerprint = repr((rows, result.get('active'), result.get('cursor')))
        if fingerprint == previous:
            raise RuntimeError('Runner returned identical checkpoint twice; stopped to prevent infinite loop.')
        previous = fingerprint
