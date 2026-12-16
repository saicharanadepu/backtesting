from pathlib import Path
import sys,datetime,json,hashlib,importlib
root=Path(__file__).resolve().parent
cache=root/'results'
cache.mkdir(exist_ok=True)
task=sys.argv[1]
files=[Path(i).resolve() for i in sys.argv[2:]]
if task in ('1','12','all') and not files:
    import tkinter as tk
    from tkinter.filedialog import askopenfilenames
    w=tk.Tk();w.withdraw()
    files=list(map(Path,askopenfilenames(title='Select consecutive BTC 1m monthly files',filetypes=[('BTC candles','*.csv *.zip')])))
    w.destroy()
    if not files:sys.exit('Cancelled')
if task not in ('1','2','3','all','demo','12','sample12'):sys.exit('Use 1, 2, 3, 12, sample12, all or demo')
if files and task not in ('1','12','all'):sys.exit('Only Phase 1 or all accepts candles')
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def last(i):
    pointer=cache/f'latest{i}.txt'
    if not pointer.exists():sys.exit(f'Run phase {i} first')
    p=cache/pointer.read_text()
    meta=json.loads((p/'manifest.json').read_text())
    if i==2 and meta['parent']!=last(1).name:sys.exit('Phase 1 changed. Run phase 2 first.')
    for n,h in meta['files'].items():
        if digest(p/n)!=h:sys.exit(f'Changed upstream result {n}. Rerun phase {i}.')
    return p
for i in ([1,2,3] if task in ('all','demo') else [1,2] if task in ("12","sample12") else [int(task)]):
    if i in (1,2):
        import subprocess
        subprocess.run([sys.executable,str(root/'check_freeze.py')],check=True)
    args=[files] if i==1 else [last(j) for j in range(1,i)]
    p=cache/(f'phase{i}_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    p.mkdir()
    sys.path.insert(0,str(root/f'phase{i}'))
    importlib.import_module(f'phase{i}.stage').run(p,*args)
    meta=dict(upstream=args[-1].name if i>1 else None,parent=args[0].name if i>1 else None,inputs=[x.name for x in files] if i==1 else [],files={x.name:digest(x) for x in p.glob('*.csv')})
    (p/'manifest.json').write_text(json.dumps(meta,indent=2))
    temp=p/'latest.tmp';temp.write_text(p.name);temp.replace(cache/f'latest{i}.txt')
    print('Saved',p)
