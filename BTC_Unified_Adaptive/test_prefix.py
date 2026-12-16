import tempfile,sys
from pathlib import Path
import pandas as pd
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'phase2'))
from stage import run
base=root/'results'
src=base/(base/'latest1.txt').read_text()
dst=base/(base/'latest2.txt').read_text()
for fraction in [.25,.5,.75]:
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        b=pd.read_csv(src/'price15.csv')
        cutoff=b.utc_close.iloc[int(len(b)*fraction)-1]
        for p in [src/'price15.csv',*src.glob('bars__*.csv')]:
            x=pd.read_csv(p)
            x.loc[x.iloc[:,0]<=cutoff].to_csv(folder/p.name,index=False)
        run(folder,folder)
        for name,col in [('patterns','detected_at'),('setups','setup_at')]:
            x=pd.read_csv(dst/(name+'.csv'))
            y=pd.read_csv(folder/(name+'.csv'))
            pd.testing.assert_frame_equal(x[x[col]<=cutoff].reset_index(drop=True),y,check_dtype=False)
            print(fraction,name,len(y),'match')
