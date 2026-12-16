"""Causal experimental structure state; no trading permissions."""
import io,json
import numpy as np
import pandas as pd
from phase1_hierarchy import compute

def states(f):
    swings,_,_=compute(f)
    events={t:list(g.itertuples()) for t,g in swings.groupby('confirmed_at')}
    levels={'external':{},'internal':{}}; used=set(); trend='UNKNOWN'; protected=None; pending=None; rows=[]
    width=f.high.rolling(20).max()-f.low.rolling(20).min()
    tr=pd.concat([f.high-f.low,(f.high-f.close.shift()).abs(),(f.low-f.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    eff=(f.close-f.close.shift(19)).abs()/f.close.diff().abs().rolling(19).sum().replace(0,np.nan)
    ranges=(width<=4*tr)&(eff<=.25)
    for t,b in f.iterrows():
        ev=[]; internal=[]
        if protected is not None and ((trend=='UP' and b.close<protected.price) or (trend=='DOWN' and b.close>protected.price)):
            pending=('DOWN' if trend=='UP' else 'UP',t); trend='UNCERTAIN'; protected=None; ev.append('PROTECTED_BREAK')
        for scale,lv in levels.items():
            for side,e in list(lv.items()):
                key=(scale,side,e.pivot_close); new='UP' if side=='high' else 'DOWN'
                if key in used or not (b.close>e.price if side=='high' else b.close<e.price): continue
                if scale=='internal': internal.append(new); used.add(key); continue
                opp=lv.get('low' if new=='UP' else 'high')
                if opp is None or not (opp.price<b.close if new=='UP' else opp.price>b.close): continue
                if pending and (t<=pending[1] or opp.confirmed_at<pending[1]): continue
                if trend in ('UP','DOWN') and trend!=new: continue
                ev.append('BOS' if trend==new else 'REVERSAL_CONFIRMED' if pending and new==pending[0] else 'TREND_ESTABLISHED')
                trend=new; pending=None; used.add(key)
                if protected is None or (opp.price>protected.price if new=='UP' else opp.price<protected.price): protected=opp
        for e in events.get(t,[]):
            levels['internal'][e.side]=e
            if e.scale=='external': levels['external'][e.side]=e
        condition='RANGE_CANDIDATE' if ranges.loc[t] else 'TRANSITION' if pending else 'TREND' if trend in ('UP','DOWN') else 'INSUFFICIENT_STRUCTURE'
        rows.append(dict(market_direction=trend,condition=condition,protected_price=protected.price if protected else np.nan,protected_available=protected.confirmed_at if protected else pd.NaT,external_event=';'.join(ev),internal_break=';'.join(internal),range_candidate=bool(ranges.loc[t]),pending_direction=pending[0] if pending else '',external_high=levels['external']['high'].price if 'high' in levels['external'] else np.nan,external_low=levels['external']['low'].price if 'low' in levels['external'] else np.nan))
    result = pd.DataFrame(rows,index=f.index)
    result['protected_available'] = pd.to_datetime(result['protected_available'], utc=True)
    return result

def build(frames,report,extra,progress):
    start=pd.Timestamp(report['start'],unit='s',tz='UTC'); end=pd.Timestamp(report['end_exclusive'],unit='s',tz='UTC'); out=[]; warm=[]; computed={}
    for role,f in frames.items():
        progress('Phase 1.16 '+role+' reversal validation'); q=states(f); computed[role]=q; cut=len(f)//2
        if cut: pd.testing.assert_frame_equal(q.iloc[:cut],states(f.iloc[:cut]),check_dtype=False)
        mask=(q.index>start)&(q.index<=end); out.append(q.loc[mask].join(f[['open','high','low','close']]).assign(role=role).reset_index(names='confirmed_at'))
        prior=f.loc[f.index<=start]
        short_bars=pd.concat([prior.tail(max(40,len(prior)//2)),f.loc[f.index>start]])[['open','high','low','close']]
        # Recompute all pivot metadata from the shortened OHLC history.
        from phase1_ui import structure
        short=structure(short_bars,int(report['pivot']))
        alt=states(short).reindex(q.index)
        warm.append(dict(role=role,full_warmup=len(prior),short_warmup=min(len(prior),max(40,len(prior)//2)),agreement=q.loc[mask,'market_direction'].eq(alt.loc[mask,'market_direction']).mean()))
    progress('Phase 1.16 comparison and review'); d=pd.concat(out,ignore_index=True)
    for version,file,col in [('v113','v113_active_states.csv','external_direction'),('v114','v114_states.csv','market_direction'),('v115','v115_states.csv','market_direction')]:
        old=pd.read_csv(io.StringIO(extra[file])); old.confirmed_at=pd.to_datetime(old.confirmed_at,utc=True); d=d.merge(old[['role','confirmed_at',col]].rename(columns={col:version}),on=['role','confirmed_at'],how='left',validate='one_to_one')
    ref=d[['role','confirmed_at']].copy(); ref['expected_direction']=''; ref['notes']=''
    maps=[]
    for child,parent in zip(frames,list(frames)[1:]):
        x=d[d.role.eq(child)][['confirmed_at','close']]; p=computed[parent][['external_high','external_low']].reset_index(names='parent_close'); x=pd.merge_asof(x.sort_values('confirmed_at'),p,left_on='confirmed_at',right_on='parent_close'); x['inside_parent_levels']=np.where(x.external_high.notna()&x.external_low.notna(),x.close.between(x.external_low,x.external_high).astype(str),'UNKNOWN'); maps.append(x.assign(role=child,parent_role=parent))
    return {'v116_states.csv':d.to_csv(index=False),'v116_comparison.csv':d.groupby(['role','market_direction']).size().rename('bars').reset_index().to_csv(index=False),'v116_warmup.csv':pd.DataFrame(warm).to_csv(index=False),'v116_parent_levels.csv':pd.concat(maps).to_csv(index=False),'v116_blind_reference.csv':ref.to_csv(index=False),'v116_status.json':json.dumps({'phase2_allowed':False,'prefix_checks':'PASS','independent_accuracy':None,'range':'heuristic','containment':'price envelope diagnostic only'})}

def review(st,blob):
    import zipfile
    import plotly.graph_objects as go
    with zipfile.ZipFile(io.BytesIO(blob)) as z: d=pd.read_csv(z.open('v116_states.csv'))
    role=st.selectbox('Phase 1.16 review role',d.role.unique(),key='v116_role'); q=d[d.role.eq(role)].reset_index(drop=True); i=st.number_input('Review candle index',0,len(q)-1,0,key='v116_index'); w=q.iloc[max(0,i-99):i+1]; fig=go.Figure(go.Candlestick(x=w.confirmed_at,open=w.open,high=w.high,low=w.low,close=w.close)); st.plotly_chart(fig,use_container_width=True)
    key='v116_labels'; labels=st.session_state.setdefault(key,{})
    identity=(role,q.iloc[i].confirmed_at); label=st.selectbox('Independent direction',['UNREVIEWED','UP','DOWN','UNCERTAIN'],key='v116_label_'+str(identity));
    if st.button('Save independent label',key='v116_save'): labels[identity]=label
    scored=d.copy(); scored['expected_direction']=[labels.get((r,t),'UNREVIEWED') for r,t in zip(d.role,d.confirmed_at)]; valid=scored.expected_direction.ne('UNREVIEWED'); st.write({'reviewed':int(valid.sum()),'agreement':float(scored.loc[valid,'market_direction'].eq(scored.loc[valid,'expected_direction']).mean()) if valid.any() else None}); st.dataframe(q.iloc[[i]]); st.download_button('Download independent direction scores',scored.to_csv(index=False),'v116_reviewed.csv')
