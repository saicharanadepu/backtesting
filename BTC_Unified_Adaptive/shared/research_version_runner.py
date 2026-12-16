from pathlib import Path
VERSIONS={"V1.0":"unified"}
def supported(version,step): return version in VERSIONS and step>0
def run_selected(versions,frame,found,step,start,end,tf,report_dir,check_cancel,base_frame=None):
    from progressive_cycle import run
    from unified_reports import evaluate
    if versions != ["V1.0"]: raise ValueError("Only V1.0 is supported")
    dest=Path(report_dir)/"unified"
    if run(frame,found,step,start,end,tf,dest,check_cancel,base_frame=base_frame) is False: raise RuntimeError("Research failed")
