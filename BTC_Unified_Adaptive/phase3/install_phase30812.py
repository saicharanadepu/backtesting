from pathlib import Path
import shutil
p=Path(__file__).resolve().parent/'crypto_strategy_backtesting_parallel.py'
s=p.read_text(encoding='utf-8'); label='Phase 3.08.12 · Double Top pattern and opportunity recovery'
if label not in s:
    anchor='    if mode_phase.startswith("Phase 3.08.2"):'
    radio='st.radio("Research mode", ['
    if anchor not in s or radio not in s: raise SystemExit('Unsupported application layout; no changes made.')
    branch='    if mode_phase.startswith("Phase 3.08.12"):\n        from phase30812_ui import render\n        render(st, lambda: load_cached(selected_files, normalize_candles, Path.home()/".btc_backtesting"/"candles", rebuild=rebuild_cache), start_date, end_date)\n        return\n'
    new=s.replace(radio,radio+repr(label)+', ',1).replace(anchor,branch+anchor,1); compile(new,str(p),'exec'); shutil.copy2(p,p.with_suffix('.pre30812.bak')); p.write_text(new,encoding='utf-8')
print('Phase 3.08.12 menu installed')
