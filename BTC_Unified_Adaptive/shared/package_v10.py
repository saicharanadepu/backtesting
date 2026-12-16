"""Build a source-only ZIP from tracked files without modifying local data."""
import subprocess
import zipfile
from pathlib import Path, PurePosixPath

def excluded(name):
    p=PurePosixPath(name.lower())
    return "strategy2" in p.parts or any(x in p.parts for x in (".git","__pycache__",".venv","venv",".btc_intelligence_v1")) or p.name.startswith(".env") or p.name.endswith((".db",".db-wal",".db-shm",".db-journal",".sqlite",".sqlite3",".sqlite-wal",".sqlite-shm",".sqlite-journal",".sqlite3-wal",".sqlite3-shm",".sqlite3-journal",".pyc"))

def main():
    root=Path(subprocess.check_output(["git","rev-parse","--show-toplevel"],text=True).strip())
    ref="4567316d8c90d192c5e984286a8a2c635ac536cd"
    names=subprocess.check_output(["git","ls-tree","-r","--name-only","-z",ref],cwd=root).decode().split("\0")
    output=root.parent/"Adaptive_V10_clean.zip"
    with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED) as z:
        for name in names:
            if not name or excluded(name): continue
            data=subprocess.check_output(["git","show",ref+":"+name],cwd=root)
            z.writestr(name,data)
    with zipfile.ZipFile(output) as z:
        assert not any(excluded(n) for n in z.namelist())
        assert z.testzip() is None
    print(output)
if __name__=="__main__": main()
