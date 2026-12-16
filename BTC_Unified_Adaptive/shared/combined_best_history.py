"""Persistent, exact-scope combined training history; no live promotion."""
import json
import sqlite3
import hashlib
from pathlib import Path
import pandas as pd

def record(frame):
    path=Path.home()/".btc_intelligence_v1"/"combined_training_history.sqlite3"
    path.parent.mkdir(parents=True,exist_ok=True)
    rows=[]
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS history (id TEXT PRIMARY KEY, scope TEXT, pattern TEXT, net REAL, payload TEXT)")
        db.execute("BEGIN IMMEDIATE")
        for _,r in frame[frame.selection=="training_best"].iterrows():
            payload=r.to_json()
            ident=hashlib.sha256(payload.encode()).hexdigest()
            scope=str(r.scope_id); pattern=str(r.pattern)
            prior=db.execute("SELECT payload FROM history WHERE scope=? AND pattern=? AND id<>? ORDER BY net DESC,id LIMIT 1",(scope,pattern,ident)).fetchone()
            old=json.loads(prior[0]) if prior else None
            current=json.loads(payload)
            rows.append(dict(pattern=pattern,scope_id=scope,current_net_r=current["net_r"],previous_best_net_r=old["net_r"] if old else None,current_trades=current["total_trades"],current_wins=current["wins"],current_losses=current["losses"],previous_trades=old["total_trades"] if old else None,previous_wins=old["wins"] if old else None,previous_losses=old["losses"] if old else None,decision="FIRST_RESULT" if old is None else "IMPROVED" if current["net_r"]>old["net_r"] else "RETAIN_PRIOR",current_configuration=payload,previous_configuration=prior[0] if prior else None))
            db.execute("INSERT OR IGNORE INTO history VALUES (?,?,?,?,?)",(ident,scope,pattern,float(r.net_r),payload))
    return pd.DataFrame(rows)
