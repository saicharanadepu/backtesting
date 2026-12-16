import pandas as pd
from phase2_lifecycle import analyze

def test_profit_giveback():
    idx=pd.date_range('2020-01-01',periods=30,freq='5min',tz='UTC'); t=idx.asi8//10**9
    f=pd.DataFrame({'open':100.,'high':101.,'low':99.,'close':100.,'volume':10.},index=idx)
    f.iloc[25]=[100,116,99,112,20]; f.iloc[26]=[112,113,89,90,10]
    x=pd.DataFrame([dict(formation_id=1,pattern='Bull Flag',method='Early',side=1,regime='TREND',sample='development',entry_at=t[24],exit_at=t[26],entry=100,sl=90,tp=120,exit_price=90,status='SL',net_r=-1)])
    r=analyze(x,f,0,0); e=r['trade_lifecycle'].iloc[0]; assert e.profit_to_loss and e.mfe_r==1.6 and not e.delta_available
    assert r['exit_comparison'].set_index('exit_model').loc['breakeven_1R','alternative_net_r']==0
