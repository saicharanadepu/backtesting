from pathlib import Path
import sys,tempfile,zipfile,hashlib,datetime
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base/'engine'))
import pandas as pd,numpy as np
from start import combine
import final_run as engine
def main(paths):
 if not paths:
  import tkinter as tk
  from tkinter.filedialog import askopenfilenames
  root=tk.Tk();root.withdraw()
  p=Path(r'E:\BTC_Research')
  paths=askopenfilenames(parent=root,initialdir=str(p if p.exists() else Path.home()),title='Select consecutive BTCUSDT 1m files (3 full months recommended)',filetypes=[('BTC 1m','*.csv *.zip')])
  root.destroy()
 if not paths:print('Cancelled. No report created.');return
 with tempfile.TemporaryDirectory() as tmp:
  folder=Path(tmp);src=folder/'source.csv'
  combine(list(map(Path,paths)),src)
  f=pd.read_csv(src,index_col=0);f.index=pd.to_datetime(f.index,utc=True)
  if not np.isfinite(f.values).all() or (f.low<=0).any() or (f.volume<0).any() or (f.high<f[['open','close','low']].max(axis=1)).any() or (f.low>f[['open','close']].min(axis=1)).any():raise ValueError('Invalid OHLCV')
  data={tf:engine.aggregate(f,tf) for tf in (240,60,15,5)}
  if len(data[240])<400:raise ValueError('Select at least 400 complete 4-hour bars. Try three consecutive full months.')
  out=folder/'report';out.mkdir()
  with pd.option_context('mode.copy_on_write',True):engine.run(data,out)
  data[15].to_csv(out/'price15.csv',index_label='utc_close')
  data[5].to_csv(out/'price5.csv',index_label='utc_close')
  (out/'info.txt').write_text(f'V1.76 sample, holdout status unknown. UTC minute opens {f.index[0]} through {f.index[-1]}. Rows {len(f)}. Normalized SHA256 {engine.digest(src)}. Cold start. Signal accuracy unverified.\n')
  names=['agreement.csv','bars__60_Q143_quality.csv','bars__240_Q143_quality.csv','price5.csv','bars__5_Q143_quality.csv','info.txt','price15.csv','summary.csv','issues.csv','prefix.csv','counts.csv','bars__15_Q143_quality.csv']
  dest=base/('SEND_ME_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.zip')
  with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:
   for n in names:z.write(out/n,n)
  with zipfile.ZipFile(dest) as z:
   if z.testzip():raise IOError('ZIP verification failed')
  print('Share only:',dest)
if __name__=='__main__':main(sys.argv[1:])
