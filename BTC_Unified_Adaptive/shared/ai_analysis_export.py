"""Compact, selected-run evidence export. No candle data or credentials."""
import csv, io, json, zipfile, hashlib
from collections import Counter
from pathlib import Path
from datetime import datetime, timezone

REPORTS = ("htf_comparison.csv","htf_trade_evidence.csv",'focused_experiments.csv','focused_best_exploratory.csv','joint_comparison.csv','joint_selected.csv','joint_trade_evidence.csv','joint_missed_opportunities.csv','progressive_comparison.csv','entry_exit_experiments.csv','entry_exit_selected.csv','entry_exit_portfolio.csv','overlap_audit.csv','sample_adequacy.csv','baseline_summary.csv','baseline_trades.csv','deep_trade_evidence.csv','deep_loss_evidence.csv','deep_regime_summary.csv','discovery_comparison.csv','candidate_decisions.csv','selected.csv','execution_audit.csv','failed_trades.csv','confirmation_effectiveness.csv','signal_coverage.csv','probability_calibration.csv','rolling_holdout.csv','bootstrap.csv','portfolio_summary.csv','portfolio_trades.csv','portfolio_failed_trades.csv','regime_summary.csv','volatility_summary.csv')

def build(run):
    run=Path(run)
    out=io.BytesIO()
    manifest={'schema':1,'run_id':run.name,'exported_utc':datetime.now(timezone.utc).isoformat(),'timeframes':{},'issues':[], 'notes':['Configuration rows are not independent trades.','All available allowlisted CSV rows are preserved; ZIP compression is lossless.','Missing and empty reports are not evidence of zero trading returns.','No causal failure or profitability claim is inferred.']}
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        def add(p):
            if p.is_symlink() or not p.is_file(): return
            z.write(p,p.relative_to(run).as_posix())
        for name in ('research_scope.json','Final_AI_Research_Analysis.json'):
            add(run/name)
        for folder in sorted(run.glob('*/unified')):
            if not folder.is_dir() or folder.is_symlink() or folder.parent.is_symlink(): continue
            tf=folder.parent.name; info={'reports':{},'stages':[]}; manifest['timeframes'][tf]=info
            for name in REPORTS:
                p=folder/name
                if not p.is_file() or p.is_symlink():
                    info['reports'][name]={'status':'missing'}; continue
                add(p); counts=Counter(); signs=Counter(); rows=0
                try:
                    with p.open(encoding='utf-8-sig',newline='') as f:
                        reader=csv.DictReader(f)
                        for r in reader:
                            rows+=1
                            if name=='candidate_decisions.csv': counts[r.get('reason') or 'not recorded']+=1
                            try:
                                v=float(r.get('net_r','')); signs['positive' if v>0 else 'negative' if v<0 else 'zero' if v==0 else 'unknown']+=1
                            except (ValueError,TypeError): signs['unknown']+=1
                    info['reports'][name]={'status':'available' if rows else 'empty','rows':rows,'net_r_row_signs':dict(signs)}
                    if counts: info['candidate_rejection_counts']=dict(counts)
                except (OSError,UnicodeError,csv.Error) as e:
                    info['reports'][name]={'status':'parse_error','error':str(e)}
            for p in sorted((folder/'stage_status').glob('*.json')):
                add(p)
                try:
                    m=json.loads(p.read_text(encoding='utf-8')); info['stages'].append({k:m.get(k) for k in ('stage','label','status')})
                except (OSError,ValueError): manifest['issues'].append(f'{tf}: unreadable stage {p.name}')
            for p in sorted(folder.glob('AI_stage_*.json')): add(p)
            add(folder/'AI_Evaluation.json')
            add(folder/'execution_status.json')
            for p in sorted(folder.glob('candidate_*_trades.csv')): add(p)
            add(folder/'progressive_cycle.json')
            add(folder/'research_blockers.json')
            add(folder/'historical_v8'/'orderflow_coverage.json')
            for p in sorted((folder/'historical_v8').glob('*.csv')): add(p)
            for p in sorted((folder/'historical_v8'/'stage_status').glob('*.json')): add(p)
            add(folder/'historical_v8'/'v8_data_audit.json')
            for name in (('focused_experiments.csv','focused_best_exploratory.csv') if (folder/'focused_experiments.csv').exists() else ('baseline_summary.csv','deep_trade_evidence.csv','candidate_decisions.csv','selected.csv','rolling_holdout.csv')):
                status=info['reports'][name]['status']
                if status!='available': manifest['issues'].append(f'{tf}: {name}: {status}')
        if not manifest['timeframes']: manifest['issues'].append('No unified timeframe reports found.')
        z.writestr('START_HERE.json',json.dumps(manifest,indent=2))
    return out.getvalue()

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(); parser.add_argument('run',type=Path); parser.add_argument('--output',type=Path,default=Path('AI_Research_Analysis_Package.zip')); args=parser.parse_args()
    if not (args.run/'research_scope.json').is_file(): parser.error('Select a research run folder containing research_scope.json')
    args.output.write_bytes(build(args.run)); print(args.output.resolve())
