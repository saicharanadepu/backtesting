"""Import legacy training reports without asserting original dataset identity."""
import hashlib
import io
from pathlib import Path
import pandas as pd
from research_capture import capture_training
from research_registry import ResearchRegistry

def import_report(data, filename, timeframe, registry=None):
    name=Path(filename).name
    if name==f"geometry_training_optimization_{timeframe}.csv":
        version="LEGACY-V16-V19"
    elif name==f"geometry_adaptive_{timeframe}.csv":
        version="LEGACY-V20-V22"
    else:
        raise ValueError("Unsupported legacy report type")
    report=pd.read_csv(io.BytesIO(data),keep_default_na=False)
    required={"pattern","method","side","buffer_atr","nearest","rr","max_risk_atr","closed","wins","losses","net_r","profit_factor","drawdown_r","qualification"}
    if not required.issubset(report.columns):
        raise ValueError("Missing required report fields")
    for col in ("closed","wins","losses"):
        x=pd.to_numeric(report[col],errors="raise")
        if not ((x>=0)&(x%1==0)).all(): raise ValueError("Invalid outcome counts")
        report[col]=x.astype(int)
    if (report.wins+report.losses>report.closed).any(): raise ValueError("Inconsistent outcome counts")
    report["side"]=report.side.astype(str).map({"1":1,"-1":-1,"BUY":1,"SELL":-1})
    if report.side.isna().any(): raise ValueError("Invalid direction")
    report["side"]=report.side.astype(int)
    if "timeframe" in report and not report.timeframe.astype(str).eq(timeframe).all():
        raise ValueError("Timeframe mismatch")
    for col in ("buffer_atr","rr","max_risk_atr","net_r","profit_factor","drawdown_r","win_pct","loss_pct","volume_threshold","body_atr"):
        if col in report: report[col]=pd.to_numeric(report[col].replace("",float("nan")),errors="raise")
    # Report hash is provenance, not an OHLCV fingerprint. Never match live runs.
    fingerprint=hashlib.sha256(data).hexdigest()
    scope=dict(dataset_hash="legacy-report:"+fingerprint,start="UNKNOWN",end="UNKNOWN",
        engine_version="UNKNOWN_LEGACY",stage="legacy_training",asset="BTC",provenance="CSV report only")
    return capture_training(report,timeframe,scope,version,registry or ResearchRegistry())

def render_migration():
    import streamlit as st
    st.header("Historical report migration")
    st.caption("Imports training and adaptive CSVs only. Baseline trade ledgers and validation reports remain in the original report library. Original files are never modified.")
    root=Path.home()/".btc_intelligence_v1"/"geometry_reports"
    files=sorted(set(root.rglob("geometry_training_optimization_*.csv"))|set(root.rglob("geometry_adaptive_*.csv")))
    selected=st.multiselect("Saved reports",files,format_func=lambda p:str(p.relative_to(root)),key="rm_files")
    uploads=st.file_uploader("Upload historical training CSVs",type=["csv"],accept_multiple_files=True,key="rm_upload")
    if st.button("Import selected reports",key="rm_import"):
        registry=ResearchRegistry()
        sources=[(p.name,p.read_bytes) for p in selected]+[(u.name,u.getvalue) for u in uploads]
        results=[]
        for name,read in sources:
            try:
                tf=Path(name).stem.rsplit("_",1)[-1]
                if tf not in ("1M","5M","15M","30M","1H","4H","6H","12H","1D","1W"): raise ValueError("Unknown timeframe")
                count=import_report(read(),name,tf,registry)
                results.append(dict(report=name,imported=count,status="Imported or already present"))
            except Exception as exc:
                results.append(dict(report=name,imported=None,status=str(exc)))
        st.dataframe(pd.DataFrame(results),hide_index=True)
    st.caption("Identical report bytes are deduplicated. Different report files may contain overlapping experiments; unknown provenance prevents safe cross-report deduplication.")

def recover_saved_reports(registry=None):
    """Incremental local recovery. Mark a file only after successful capture."""
    registry=registry or ResearchRegistry()
    root=Path.home()/".btc_intelligence_v1"/"geometry_reports"
    with registry.connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS recovered_reports (fingerprint TEXT PRIMARY KEY, filename TEXT NOT NULL)")
    results=[]
    paths=sorted(set(root.rglob("geometry_training_optimization_*.csv"))|set(root.rglob("geometry_adaptive_*.csv")))
    for path in paths:
        try:
            data=path.read_bytes()
            tf=path.stem.rsplit("_",1)[-1]
            if tf not in ("1M","5M","15M","30M","1H","4H","6H","12H","1D","1W"): raise ValueError("Unknown timeframe")
            key=hashlib.sha256(path.name.encode()+b"\\0"+data).hexdigest()
            with registry.connect() as db:
                if db.execute("SELECT 1 FROM recovered_reports WHERE fingerprint=?",(key,)).fetchone(): continue
            count=import_report(data,path.name,tf,registry)
            with registry.connect() as db:
                db.execute("INSERT OR IGNORE INTO recovered_reports VALUES (?,?)",(key,path.name))
            results.append(dict(report=str(path.relative_to(root)),imported=count,status="Recovered"))
        except Exception as exc:
            results.append(dict(report=str(path),imported=0,status=str(exc)))
    return results
