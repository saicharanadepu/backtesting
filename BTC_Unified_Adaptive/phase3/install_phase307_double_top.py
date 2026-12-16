from pathlib import Path
import shutil
root=Path(__file__).resolve().parent
for p in (root/'phase307_update').glob('*.py'):
    dest=root/p.name
    if dest.exists():
        backup=dest.with_suffix('.py.pre_double_top')
        if not backup.exists(): shutil.copy2(dest,backup)
    shutil.copy2(p,dest)
shutil.copy2(root/'phase307_update'/'double_top_frozen.json',root/'double_top_frozen.json')
print('Phase 3.07 Double Top integration installed; backups preserved.')
