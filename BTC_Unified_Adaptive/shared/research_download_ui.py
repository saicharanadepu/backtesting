"""Explicit, read-only research exports."""
import io
import json
import zipfile
import hashlib
import csv
from pathlib import Path
import streamlit as st
from research_registry import ResearchRegistry, now

def csv_bytes(rows):
    if not rows: return b""
    out=io.StringIO()
    writer=csv.DictWriter(out,fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")

def build_bundle(registry, strategy=None, reports=None):
    # Read both tables from one consistent SQLite snapshot.
    with registry.connect() as db:
        db.execute("BEGIN")
        configs=[dict(r) for r in db.execute("SELECT * FROM configurations ORDER BY id")]
        runs=[dict(r) for r in db.execute("SELECT * FROM executions ORDER BY id")]
    if strategy:
        configs=[r for r in configs if r["strategy"]==strategy]
        ids={r["id"] for r in configs}
        runs=[r for r in runs if r["config_id"] in ids]
    payload={
        "configurations.json":json.dumps(configs,indent=2).encode(),
        "executions.json":json.dumps(runs,indent=2).encode(),
        "configurations.csv":csv_bytes(configs),
        "executions.csv":csv_bytes(runs)}
    for r in configs:
        payload["configurations/"+r["id"]+".json"]=r["snapshot"].encode()
    if reports is not None:
        root=Path(reports)
        for p in sorted(root.rglob("*.csv")):
            if p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root.resolve()):
                payload["reports/"+p.relative_to(root).as_posix()]=p.read_bytes()
        meta=root/"research_scope.json"
        if meta.is_file() and not meta.is_symlink():
            payload["reports/research_scope.json"]=meta.read_bytes()
    manifest=dict(schema=1,created_at=now(),strategy=strategy,configurations=len(configs),executions=len(runs),
        report_scope=str(reports.name) if reports else None,
        note="Registry snapshot and optional selected report run; report files may be partial and are not filtered by strategy. Not a restorable database backup.",
        sha256={k:hashlib.sha256(v).hexdigest() for k,v in payload.items()})
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for k,v in payload.items(): z.writestr(k,v)
        z.writestr("manifest.json",json.dumps(manifest,indent=2))
    return out.getvalue()

def render_download_center():
    st.header("Research download center")
    registry=ResearchRegistry()
    configs=registry.configurations()
    strategy=st.selectbox("Registry scope",["All"]+sorted({r["strategy"] for r in configs}),key="rdl_strategy")
    root=Path.home()/".btc_intelligence_v1"/"geometry_reports"/"runs"
    choices=sorted([p for p in root.iterdir() if p.is_dir() and not p.is_symlink()]) if root.is_dir() else []
    reports=st.selectbox("Optional original report run",[None]+choices,format_func=lambda p:p.name if p else "Registry only",key="rdl_reports")
    st.caption("Exports all configuration and execution statuses in the selected registry scope. Optional original reports may include other strategies or partial runs. No backtest is launched.")
    selection=(strategy,str(reports))
    if st.button("Prepare research ZIP",key="rdl_prepare"):
        try:
            st.session_state["rdl_bundle"]=(selection,build_bundle(registry,None if strategy=="All" else strategy,reports))
        except Exception as exc:
            st.session_state.pop("rdl_bundle",None)
            st.error(str(exc))
    bundle=st.session_state.get("rdl_bundle")
    if bundle and bundle[0]==selection:
        st.download_button("Download research ZIP",bundle[1],"research_export.zip",mime="application/zip",key="rdl_zip")
        st.caption("Prepared snapshot; prepare again to include newer executions.")
    if configs:
        lookup={r["id"]:r for r in configs if strategy=="All" or r["strategy"]==strategy}
        chosen=st.selectbox("Individual configuration",list(lookup),format_func=lambda k:f'{lookup[k]["version"]} | {lookup[k]["timeframe"]} | {lookup[k]["side"]} | {k[:12]}',key="rdl_config")
        st.download_button("Download exact configuration JSON",lookup[chosen]["snapshot"],f"configuration_{chosen}.json",mime="application/json",key="rdl_json")
    st.caption("Comparison audits remain downloadable in the improvement dashboard. ZIP restore and durable off-host backup are not implemented.")
