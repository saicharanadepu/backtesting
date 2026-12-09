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
    root=Path(root or Path.home()/".btc_backtesting")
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
