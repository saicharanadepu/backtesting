"""Persistent research metadata. No strategy execution or trading side effects."""
import hashlib
import json
import sqlite3
import uuid
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def now():
    return datetime.now(timezone.utc).isoformat()

class ResearchRegistry:
    def __init__(self, path=None):
        self.path = Path(path or Path.home()/".btc_intelligence_v1"/"research_registry.sqlite3")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS configurations (
                id TEXT PRIMARY KEY, parent_id TEXT REFERENCES configurations(id),
                strategy TEXT NOT NULL, version TEXT NOT NULL, timeframe TEXT NOT NULL,
                side TEXT NOT NULL, snapshot TEXT NOT NULL, reason TEXT NOT NULL,
                created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS executions (
                id TEXT PRIMARY KEY, config_id TEXT NOT NULL REFERENCES configurations(id),
                fingerprint TEXT NOT NULL, scope TEXT NOT NULL, status TEXT NOT NULL,
                metrics TEXT, created_at TEXT NOT NULL, finished_at TEXT);
            CREATE UNIQUE INDEX IF NOT EXISTS one_completed
                ON executions(fingerprint) WHERE status='completed';
            CREATE UNIQUE INDEX IF NOT EXISTS one_running
                ON executions(fingerprint) WHERE status='running';
            """)
    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def register(self, strategy, version, timeframe, side, parameters, parent_id=None, reason=""):
        if not all(isinstance(x,str) and x.strip() for x in (strategy,version,timeframe,side)):
            raise ValueError("Missing configuration identity")
        if side not in ("BUY","SELL","Both"):
            raise ValueError("Invalid direction")
        snapshot = dict(strategy=strategy,version=version,timeframe=timeframe,side=side,
                        parameters=parameters,parent_id=parent_id,reason=reason)
        key = digest(snapshot)
        with self.connect() as db:
            db.execute("INSERT OR IGNORE INTO configurations VALUES (?,?,?,?,?,?,?,?,?)",
                       (key,parent_id,strategy,version,timeframe,side,canonical(snapshot),reason,now()))
        return key

    def start(self, config_id, scope):
        required = ("dataset_hash","start","end","engine_version","stage")
        if any(not scope.get(k) for k in required):
            raise ValueError("Incomplete execution scope")
        fingerprint = digest(dict(config_id=config_id,scope=scope))
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT id,status FROM executions WHERE fingerprint=? AND status IN ('completed','running')",(fingerprint,)).fetchone()
            if old:
                return dict(old), False
            key = uuid.uuid4().hex
            db.execute("INSERT INTO executions VALUES (?,?,?,?,?,?,?,?)",
                       (key,config_id,fingerprint,canonical(scope),"running",None,now(),None))
            return dict(id=key,status="running"), True

    def finish(self, execution_id, status, metrics=None):
        if status not in ("completed","failed","stopped"):
            raise ValueError("Invalid terminal status")
        metrics = dict(metrics or {})
        if status == "completed":
            for key in ("wins","losses"):
                if type(metrics.get(key)) is not int or metrics[key]<0:
                    raise ValueError("Missing or invalid outcome count")
            closed = metrics["wins"]+metrics["losses"]
            metrics["win_rate"] = 100*metrics["wins"]/closed if closed else None
            metrics["loss_rate"] = 100*metrics["losses"]/closed if closed else None
        with self.connect() as db:
            cur=db.execute("UPDATE executions SET status=?,metrics=?,finished_at=? WHERE id=? AND status='running'",
                           (status,canonical(metrics),now(),execution_id))
            if cur.rowcount != 1:
                raise ValueError("Execution not running")

    def configurations(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM configurations ORDER BY created_at DESC")]

    def results(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute("""SELECT e.*,c.strategy,c.version,c.timeframe,c.side,c.parent_id,c.snapshot
                FROM executions e JOIN configurations c ON e.config_id=c.id ORDER BY e.created_at DESC""")]
