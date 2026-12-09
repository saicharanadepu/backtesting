import json
import numpy as np
import os
import tempfile
import uuid
from pathlib import Path
from datetime import date
import pandas as pd
import streamlit as st

def research_page():
    st.header("Step 2 · Strategy research")
    if "geometry_review" not in st.session_state:
        st.info("Complete Step 1 first.")
        return
    found,frame=st.session_state["geometry_review"]
    st.caption(st.session_state.get("geometry_run_label","Current scan"))
    if found.empty:
        st.warning("No formations detected.")
        return
    output=Path.home()/".btc_backtesting"/"geometry_reports"
    output.mkdir(parents=True,exist_ok=True)
    if st.button("Run V8 entries and V9 risk analysis",key="run_entry_risk"):
        try:
            from local_geometry_entries import simulate_entries,summarize_entries,compare_risk
            with st.spinner("Testing entry and stop-loss settings"):
                trades=simulate_entries(frame,found)
                summary=summarize_entries(trades)
                risk=compare_risk(frame,found)
            st.session_state["geometry_trade_review"]=(trades,summary)
            st.session_state["geometry_risk_report"]=risk
            for name,df in [("geometry_entry_trades",trades),("geometry_entry_summary",summary),("geometry_risk_comparison",risk)]:
                df.to_csv(output/(name+".csv"),index=False)
        except Exception as exc: st.exception(exc)
    if "geometry_trade_review" in st.session_state:
        trades,summary=st.session_state["geometry_trade_review"]
        with st.expander("V8 · Entry performance"):
            st.dataframe(summary,hide_index=True)
            st.download_button("Export entry summary",summary.to_csv(index=False),"geometry_entry_summary.csv")
            st.download_button("Export entry trades",trades.to_csv(index=False),"geometry_entry_trades.csv")
    if "geometry_risk_report" in st.session_state:
        with st.expander("V9 · Risk comparison"):
            risk=st.session_state["geometry_risk_report"]
            st.dataframe(risk,hide_index=True)
            st.download_button("Export risk comparison",risk.to_csv(index=False),"geometry_risk_comparison.csv")
    if True:
        st.subheader("V10 Volume Intelligence")
        if "geometry_review" in st.session_state:
            if st.button("Run V10 volume analysis",key="run_volume_separate"):
                try:
                    from local_geometry_entries import compare_volume
                    found,frame=st.session_state["geometry_review"]
                    with st.spinner("V10: comparing relative volume thresholds"):
                        volume_report,volume_trades=compare_volume(frame,found)
                    st.session_state["geometry_volume_review"]=(volume_report,volume_trades)
                    output=Path.home()/".btc_backtesting"/"geometry_reports"
                    output.mkdir(parents=True,exist_ok=True)
                    volume_report.to_csv(output/"geometry_volume_comparison.csv",index=False)
                    volume_trades.to_csv(output/"geometry_volume_trades.csv",index=False)
                    st.success(f"V10 reports saved to {output}")
                except Exception as exc:
                    st.error("V10 execution failed. See the error below.")
                    st.exception(exc)
        else:
            st.info("Run pattern testing first to prepare candles and formations.")
        if "geometry_volume_review" in st.session_state:
            volume_report,volume_trades=st.session_state["geometry_volume_review"]
            st.caption("Last completed V10 run; threshold 0 is volume OFF on eligible signals.")
            st.dataframe(volume_report,hide_index=True)
            st.download_button("Export V10 volume comparison",volume_report.to_csv(index=False),"geometry_volume_comparison.csv","text/csv",key="volume_persistent")
            st.download_button("Export V10 individual trades",volume_trades.to_csv(index=False),"geometry_volume_trades.csv","text/csv",key="volume_trades_persistent")
            if st.button("Run V11 market structure analysis",key="run_structure"):
                try:
                    from local_geometry_entries import compare_structure
                    found,frame=st.session_state["geometry_review"]
                    with st.spinner("V11: evaluating market regimes"):
                        structure_report,structure_trades=compare_structure(frame,volume_trades)
                    output=Path.home()/".btc_backtesting"/"geometry_reports"
                    output.mkdir(parents=True,exist_ok=True)
                    structure_report.to_csv(output/"geometry_structure_comparison.csv",index=False)
                    structure_trades.to_csv(output/"geometry_structure_trades.csv",index=False)
                    st.session_state["geometry_structure_review"]=(structure_report,structure_trades)
                except Exception as exc:
                    st.exception(exc)
            if "geometry_structure_review" in st.session_state:
                structure_report,structure_trades=st.session_state["geometry_structure_review"]
                st.subheader("V11 market structure results — last completed run")
                st.dataframe(structure_report,hide_index=True)
                st.download_button("Export structure comparison",structure_report.to_csv(index=False),"geometry_structure_comparison.csv","text/csv",key="structure_summary")
                st.download_button("Export structure trades",structure_trades.to_csv(index=False),"geometry_structure_trades.csv","text/csv",key="structure_trades")
                if st.button("Run V12 advanced structure analysis",key="run_advanced_structure"):
                    try:
                        from local_geometry_entries import advanced_structure
                        found,frame=st.session_state["geometry_review"]
                        with st.spinner("V12: confirmed swing analysis"):
                            report,details=advanced_structure(frame,structure_trades)
                        output=Path.home()/".btc_backtesting"/"geometry_reports"
                        output.mkdir(parents=True,exist_ok=True)
                        report.to_csv(output/"geometry_advanced_structure_comparison.csv",index=False)
                        details.to_csv(output/"geometry_advanced_structure_trades.csv",index=False)
                        st.session_state["geometry_advanced_review"]=(report,details)
                    except Exception as exc:
                        st.exception(exc)
                if "geometry_advanced_review" in st.session_state:
                    report,details=st.session_state["geometry_advanced_review"]
                    st.subheader("V12 advanced structure results")
                    st.dataframe(report,hide_index=True)
                    st.download_button("Export V12 comparison",report.to_csv(index=False),"geometry_advanced_structure_comparison.csv","text/csv",key="advanced_summary")
                    st.download_button("Export V12 trades",details.to_csv(index=False),"geometry_advanced_structure_trades.csv","text/csv",key="advanced_trades")
    st.caption("Continue to Step 3 after V12 completes.")

def validation_page():
    st.header("Step 3 · Strategy validation")
    if "geometry_advanced_review" not in st.session_state:
        st.info("Complete Step 2 through V12 first.")
        return
    report,details=st.session_state["geometry_advanced_review"]
    step=st.session_state["geometry_step"]
    st.caption(st.session_state.get("geometry_run_label","Current scan"))
    st.subheader("V13 frozen strategy validation")
    from local_geometry_validation import freeze,validate
    registry_path=Path.home()/".btc_backtesting"/"geometry_reports"/"v13_frozen_registry.json"
    if registry_path.exists():
        try:
            existing=json.loads(registry_path.read_text(encoding="utf-8"))
            if not isinstance(existing,dict) or existing.get("schema")!=13 or not isinstance(existing.get("configs"),list):
                st.error("Registry format is invalid. Preserve the file and inspect it before continuing.")
                return
        except (json.JSONDecodeError,UnicodeDecodeError):
            backup=registry_path.with_name(registry_path.name+".corrupt-"+uuid.uuid4().hex)
            if st.button("Recover incomplete registry",key="v13_recover"):
                registry_path.rename(backup)
                st.rerun()
            st.warning("Incomplete registry detected. Recover it before freezing again; the original will be preserved as a backup.")
            return
    train_start=st.date_input("Training start",date(2021,1,1),key="v13_train_start")
    train_end=st.date_input("Training end (exclusive)",date(2022,1,1),key="v13_train_end")
    def utc_seconds(day):
        return int(pd.Timestamp(day,tz="UTC").timestamp())
    if st.button("Freeze qualifying training configurations",key="v13_freeze",disabled=registry_path.exists()):
        try:
            if train_end<=train_start: raise ValueError("Invalid training period")
            _,frame=st.session_state["geometry_review"]
            if frame.timestamp.min()>utc_seconds(train_start) or frame.timestamp.max()+step<utc_seconds(train_end):
                raise ValueError("Scan must cover the entire training period")
            registry=freeze(details,utc_seconds(train_start),utc_seconds(train_end))
            registry_path.parent.mkdir(parents=True,exist_ok=True)
            def encode_scalar(value):
                if isinstance(value,np.generic): return value.item()
                raise TypeError(f"Unsupported registry value: {type(value).__name__}")
            payload=json.dumps(registry,indent=2,allow_nan=False,default=encode_scalar)
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=registry_path.parent,delete=False) as handle:
                temp_path=Path(handle.name)
                handle.write(payload)
            try:
                os.link(temp_path,registry_path)
            finally:
                temp_path.unlink(missing_ok=True)
            st.success(f"Frozen {len(registry['configs'])} configurations")
        except Exception as exc: st.exception(exc)
    if registry_path.exists():
        registry=json.loads(registry_path.read_text(encoding="utf-8"))
        st.write(f"Frozen configurations: {len(registry['configs'])}")
        st.download_button("Download frozen registry",registry_path.read_bytes(),registry_path.name,"application/json",key="v13_registry")
        val_start=st.date_input("Validation start",date(2022,1,1),key="v13_val_start")
        val_end=st.date_input("Validation end (exclusive)",date(2026,1,1),key="v13_val_end")
        if st.button("Validate frozen configurations",key="v13_validate"):
            try:
                _,frame=st.session_state["geometry_review"]
                if frame.timestamp.min()>utc_seconds(val_start) or frame.timestamp.max()+step<utc_seconds(val_end):
                    raise ValueError("Run V12 over the entire validation period first")
                result=validate(details,registry,utc_seconds(val_start),utc_seconds(val_end))
                result.to_csv(registry_path.parent/"geometry_validation.csv",index=False)
                st.session_state["v13_validation"]=result
            except Exception as exc: st.exception(exc)
        if "v13_validation" in st.session_state:
            result=st.session_state["v13_validation"]
            st.dataframe(result,hide_index=True)
            st.download_button("Export validation",result.to_csv(index=False),"geometry_validation.csv","text/csv",key="v13_export")
