from pathlib import Path
import ast, re, shutil

def clean(source):
    tree=ast.parse(source)
    lines=source.splitlines(keepends=True)
    radios=[n.args[1] for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='radio' and len(n.args)>=2 and isinstance(n.args[0],ast.Constant) and n.args[0].value=='Research mode' and isinstance(n.args[1],(ast.List,ast.Tuple))]
    if len(radios)!=1: raise ValueError('Expected exactly one literal Research mode selector; upload your current app file')
    r=radios[0]; values=ast.literal_eval(r)
    keep=['Phase 3.08 · Double Bottom research']+[v for v in values if not v.startswith('Phase 3.08')]
    if not any(v.startswith('Phase 3.07') for v in keep): raise ValueError('Phase 3.07 missing')
    if keep==values: return source
    raw=[x.encode('utf-8') for x in lines]
    raw[r.lineno-1:r.end_lineno]=[raw[r.lineno-1][:r.col_offset]+repr(keep).encode()+raw[r.end_lineno-1][r.end_col_offset:]]
    result=b''.join(raw).decode('utf-8')
    marker='    if mode_phase == "Phase 3.08 · Double Bottom research":'
    if marker not in result:
        anchor='    if mode_phase.startswith("Phase 3.08'
        pos=result.find(anchor)
        if pos<0: pos=result.find('    if mode_phase.startswith("Phase 3")')
        if pos<0: raise ValueError('Unsupported dispatch layout')
        branch=marker+'\n        from phase308_bottom_ui import render\n        render(st, lambda: load_cached(selected_files, normalize_candles, Path.home()/".btc_backtesting"/"candles", rebuild=rebuild_cache), start_date, end_date)\n        return\n'
        result=result[:pos]+branch+result[pos:]
    compile(result,'app','exec'); return result

def main():
    p=Path(__file__).resolve().parent/'crypto_strategy_backtesting_parallel.py'
    old=p.read_text(encoding='utf-8'); new=clean(old)
    if new==old: print('Already cleaned:',p); return
    backup=p.with_name(p.name+'.pre_remove308.bak')
    if not backup.exists(): shutil.copy2(p,backup)
    tmp=p.with_suffix('.cleanup.tmp'); tmp.write_text(new,encoding='utf-8'); tmp.replace(p)
    print('Updated:',p)
    print('Double Bottom added; old Double Top modules retained.')
if __name__=='__main__': main()
