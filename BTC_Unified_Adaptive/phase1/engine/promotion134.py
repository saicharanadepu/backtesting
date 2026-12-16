"""Frozen Q133 reference state drives the experimental promotion rules."""
import pandas as pd
import numpy as np
PROMOTE='P134_promotion'

def promote(b,base,swings,audit):
    a=audit.copy()
    added=[]
    a['promotion']=''
    a['promotion_delay']=np.nan
    a['promotion_price']=np.nan
    for key in ('promotion_origin','promotion_candidate','promotion_choch'):
        a[key]=pd.Series(pd.NaT,index=b.index,dtype='datetime64[ns, UTC]')
    # Use only the current and preceding closed bars. Ignore matching candidates
    # from earlier structural episodes. Never backdate the emitted confirmation.
    for side,sign,direction,opp,tag in [('high',1,'up','low','HL'),('low',-1,'down','high','LH')]:
        trigger=base.major_smc.eq('CHoCH_candidate_'+direction)
        active=base.major_track20_origin
        for k in np.flatnonzero(a[side+'_test'].eq('internal only')):
            t=b.index[k]; origin=a[side+'_origin'].iat[k]
            anchor=active.iat[k]
            if pd.isna(anchor) or origin<anchor or not trigger.at[anchor]: continue
            level=base.at[anchor,'major_level']
            price=a[side+'_tested_price'].iat[k]
            if not sign*(price-level)>0: continue
            if base.major_track20_reason.iat[k]!='waiting': continue
            a.at[t,'promotion']='watch '+side
            for j in range(k+1,min(k+21,len(b))):
                now=b.index[j]
                if active.iat[j]!=anchor or base.major_track20_reason.iat[j]!='waiting':
                    a.at[now,'promotion']='closed reference setup';break
                if a[side+'_test'].iat[j] in ('confirmed','internal only'):
                    break
                if sign*(b.close.iat[j]-price)>0:
                    a.at[now,'promotion']='crossed before promotion';break
                if sign*(b.close.iat[j]-b.close.iat[k])<=0: continue
                if base[opp+'_label'].iat[j]!=tag: continue
                if not a.loc[anchor:now,opp+'_test'].eq('confirmed').any():continue
                # Preserve an unrelated rejection on this bar in the raw audit.
                a.at[now,'promotion']='promoted '+side
                for col,val in [('origin',origin),('candidate',t),('choch',anchor),('delay',j-k),('price',price)]:
                    a.at[now,'promotion_'+col]=val
                added.append(dict(pivot_close=origin,confirmed_at=now,side=side,price=price,
                    scale='major',strength_atr=a[side+'_move'].iat[k],delay_bars=j-b.index.get_loc(origin),classification='PROMOTED'))
                break
    if added:
        swings=pd.concat([swings,pd.DataFrame(added)],ignore_index=True).sort_values(['confirmed_at','pivot_close','scale','side']).reset_index(drop=True)
    return swings,a
