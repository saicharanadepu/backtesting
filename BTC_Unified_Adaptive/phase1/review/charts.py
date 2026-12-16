import pandas as pd,glob,matplotlib.pyplot as plt,numpy as np
x=pd.read_csv(glob.glob('../evidence/bars__15*')[0])
p=pd.read_csv('../evidence/price15.csv')
c=x.conflict172
r=[i for _,g in x[c].groupby((~c).cumsum()[c]) for i in (g.index[0],g.index[len(g)//2],g.index[-1])]
r=list(dict.fromkeys(r))+list(range(800,8500,1100))
np.random.default_rng(175).shuffle(r)
pd.Series(r).to_csv('keys.csv',index=False)
fig,axs=plt.subplots((len(r)+3)//4,4,figsize=(14,1.55*((len(r)+3)//4)))
for j,(a,i) in enumerate(zip(axs.flat,r)):
 v=p.iloc[i-191:i+1].reset_index()
 a.vlines(v.index,v.low,v.high,color='lightgrey');a.plot(v.close,lw=1,color='black');a.scatter(191,v.close.iloc[-1],s=14,color='red');a.set_xticks([]);a.set_yticks([]);a.set_ylabel(str(j))
plt.tight_layout();plt.savefig('blind.png',dpi=90)
print(len(r))
