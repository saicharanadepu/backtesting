"""Export local research evidence without credentials or unrelated files."""
import io
import json
import hashlib
import zipfile
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
import streamlit as st

def build_package(registry, root=None):
    root=Path(root or Path.home()/".btc_intelligence_v1")
    buffer=io.BytesIO()
    manifest={"created_utc":datetime.now(timezone.utc).isoformat(),"files":[],"warnings":[]}
    with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        def add(name,data):
            z.writestr(name,data)
            manifest["files"].append(dict(path=name,bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
        for name,rows in (("execution_history",registry.results()),("configuration_history",registry.configurations())):
            add(name+".csv",pd.DataFrame(rows).to_csv(index=False).encode("utf-8"))
            add(name+".json",json.dumps(rows,default=str,allow_nan=False).encode("utf-8"))
        for folder in ("geometry_reports","backend_runs"):
            base=root/folder
            if not base.exists(): continue
            for p in sorted(base.rglob("*")):
                if not p.is_file() or p.is_symlink() or p.suffix.lower() not in (".csv",".json"): continue
                if not p.resolve().is_relative_to(root.resolve()): continue
                if any(part.startswith(".") for part in p.relative_to(root).parts): continue
                if any(word in p.name.lower() for word in ("secret","credential","token","password","api_key")): continue
                try:
                    add(p.relative_to(root).as_posix(),p.read_bytes())
                except OSError as e:
                    manifest["warnings"].append(f"{p.name}: {type(e).__name__}")
        manifest["limitations"]=["Includes saved evidence only; missing trade diagnostics cannot be reconstructed from aggregate metrics.","Export during execution may contain partial or inconsistent reports.","Raw market candle source and application secrets are not intentionally included."]
        z.writestr("manifest.json",json.dumps(manifest,indent=2))
    return buffer.getvalue()

def render_package(registry):
    st.subheader("Share research for deep analysis")
    render_light_packages()
    st.caption("All saved strategies, timeframes, trade reports, diagnostics and configuration history. Stop execution before exporting. Large archives may use substantial memory.")
    # Lazy generation on click is supported by newer Streamlit versions.
    import inspect
    version=tuple(int(x) for x in st.__version__.split(".")[:2])
    if version >= (1,52):
        st.download_button("Download Complete Research Package",data=lambda:build_package(registry),file_name="complete_research_package.zip",mime="application/zip",key="complete_research_zip")
    else:
        if st.button("Prepare complete research package",key="prepare_research_zip"):
            st.session_state["complete_research_zip_data"]=build_package(registry)
        if "complete_research_zip_data" in st.session_state:
            st.download_button("Download Complete Research Package",st.session_state["complete_research_zip_data"],"complete_research_package.zip","application/zip",key="complete_research_zip")


def build_light_package(root=None, summary_only=False):
    root=Path(root or Path.home()/".btc_intelligence_v1")/"geometry_reports"
    scopes=sorted(root.rglob("research_scope.json"),key=lambda p:p.stat().st_mtime,reverse=True)
    if not scopes:
        raise ValueError("No saved research run found.")
    scope=scopes[0]
    base=scope.parent
    buffer=io.BytesIO()
    manifest={"scope":str(base.name),"summary_only":summary_only,"omitted":[],"files":[]}
    budget=4_000_000 if not summary_only else 350_000
    with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        z.write(scope,"research_scope.json")
        files=[]
        for p in base.rglob("*.csv"):
            if p.is_symlink() or not p.resolve().is_relative_to(base.resolve()): continue
            n=p.name.lower()
            summary=any(k in n for k in ("comparison","summary","learning_results","regime_year","outcome_features","learning_proposals"))
            detail=any(k in n for k in ("failure_evidence","learning_evidence","adaptive_missed_","combined_")) and "decisions" not in n and "overlap" not in n
            if summary or (detail and not summary_only):
                files.append((0 if summary else 1,p))
        for priority,p in sorted(files,key=lambda x:(x[0],-x[1].stat().st_mtime)):
            name=p.relative_to(base).as_posix()
            if p.stat().st_size>20_000_000:
                manifest["omitted"].append({"file":name,"reason":"oversize; available locally"})
                continue
            data=p.read_bytes()
            import zlib
            if buffer.tell()+len(zlib.compress(data,9))+len(name)+200>budget:
                manifest["omitted"].append({"file":name,"reason":"size budget"})
                continue
            z.writestr(name,data)
            manifest["files"].append({"file":name,"bytes":len(data)})
        z.writestr("manifest.json",json.dumps(manifest,indent=2))
    return buffer.getvalue()

def render_light_packages():
    st.caption("Share only the latest saved research run. Full backup remains available below.")
    for label,summary,name in (("AI Optimization Report",False,"ai_optimization_report.zip"),("Performance Summary",True,"performance_summary.zip")):
        key="light_"+str(summary)
        if st.button("Prepare "+label,key=key):
            try:
                st.session_state[key+"_data"]=build_light_package(summary_only=summary)
            except (OSError,ValueError) as exc:
                st.error(str(exc))
        if key+"_data" in st.session_state:
            data=st.session_state[key+"_data"]
            st.download_button("Download "+label,data,name,"application/zip",key=key+"_download")
            st.caption(f"{len(data)/1024:.0f} KB · manifest lists omitted files")
