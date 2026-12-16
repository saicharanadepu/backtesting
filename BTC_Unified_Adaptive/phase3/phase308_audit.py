import argparse, zipfile, hashlib, json
from pathlib import Path
import pandas as pd

def run(source, output, evidence=None):
    out=Path(output); out.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(source) as z:
        t=pd.read_csv(z.open('trades.csv')); s=pd.read_csv(z.open('summary.csv')); k=pd.read_csv(z.open('signal_skips.csv'))
    print('25%: baseline loaded',flush=True)
    t=t[(t.scope=='Double Top') & (t.portfolio=='balanced')].copy()
    b=s[(s.scope=='Double Top') & (s.portfolio=='balanced')].copy()
    assert len(b)==1 and len(t)==int(b.iloc[0].trades)
    assert abs(t.fixed_100_pnl.sum()-b.iloc[0].fixed_100_net_pnl)<.01
    t['outcome']=t.pnl.map(lambda x:'WIN' if x>0 else 'LOSS' if x<0 else 'FLAT')
    t['recognition_status']='UNVERIFIED'
    # Optional manually reviewed, timestamped geometry evidence, not inferred from trade outcome.
    if evidence:
        e=pd.read_csv(evidence); fields=['prior_uptrend','two_distinct_peaks','similar_peak_heights','intervening_trough','neckline_close_before_entry']
        assert e.review_id.is_unique
        for f in fields:
            e[f]=e[f].astype(str).str.lower().map({'true':True,'false':False,'1':True,'0':False})
        e['recognition_status']=e[fields].apply(lambda r:'FAIL' if any(v is False or v==False for v in r if pd.notna(v)) else 'PASS' if r.notna().all() else 'UNVERIFIED',axis=1)
        t=t.drop(columns='recognition_status').merge(e,on='review_id',how='left',validate='many_to_one');t.recognition_status=t.recognition_status.fillna('UNVERIFIED')
    t['favorable_1r_then_loss']=(t.mfe_confirmed_r>=1)&(t.pnl<0)
    print('50%: trade diagnostics complete',flush=True)
    t.to_csv(out/'trade_audit.csv',index=False); b.to_csv(out/'frozen_baseline.csv',index=False)
    t.groupby(['reason','outcome']).agg(trades=('pnl','size'),benchmark_pnl=('pnl','sum'),fixed_margin_pnl=('fixed_100_pnl','sum')).to_csv(out/'exit_breakdown.csv')
    k[k.pattern=='Double Top'].to_csv(out/'signal_skips.csv',index=False)
    t.groupby(['recognition_status','outcome']).size().rename('trades').to_csv(out/'recognition_breakdown.csv')
    pd.DataFrame({'review_id':t.review_id.unique()}).assign(prior_uptrend='',two_distinct_peaks='',similar_peak_heights='',intervening_trough='',neckline_close_before_entry='',notes='').to_csv(out/'geometry_review_template.csv',index=False)
    (out/'version.json').write_text(json.dumps({'version':'3.08.0','baseline':'3.07','source_sha256':hashlib.sha256(Path(source).read_bytes()).hexdigest(),'decision':'AUDIT ONLY; no tuning or promotion','recognition_verified':int((t.recognition_status!='UNVERIFIED').sum())},indent=2))
    print('100%: reports saved; unverified geometry requires review',flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('--output',default='Phase3_08_audit');p.add_argument('--evidence');a=p.parse_args();run(a.source,a.output,a.evidence)
