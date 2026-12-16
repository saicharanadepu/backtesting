import hashlib,json
from pathlib import Path
base=Path(__file__).resolve().parent/'phase1'
def snapshot():
    return {p.relative_to(base).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(base.rglob('*.py'))}
if __name__=='__main__':
    expected=json.loads((base/'FREEZE.json').read_text())['sha256']
    actual=snapshot()
    changed=sorted(k for k in expected.keys()|actual.keys() if expected.get(k)!=actual.get(k))
    if changed:raise SystemExit('Changed Phase 1 files: '+', '.join(changed))
    print('V1.76 engineering baseline matches',len(actual),'Python files.')
