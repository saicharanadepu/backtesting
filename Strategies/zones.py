import pandas as pd
def zones(d,h):
    p=float(h.close.iloc[-1])
    tr=pd.concat([h.high-h.low,(h.high-h.close.shift()).abs(),(h.low-h.close.shift()).abs()],axis=1).max(axis=1)
    atr=float(tr.tail(14).mean())
    if not atr>0: return {'Zone status':'Insufficient volatility data'}
    lows=[]; highs=[]; origins={}; resistance_origins={}
    for tf,frame in [('1D',d),('4H',h)]:
        for i in range(2,len(frame)-2):
            w=frame.iloc[i-2:i+3]
            if frame.low.iloc[i]==w.low.min():
                v=float(frame.low.iloc[i]); lows.append(v); origins.setdefault(v,tf+' confirmed swing')
            if frame.high.iloc[i]==w.high.max():
                v=float(frame.high.iloc[i]); highs.append(v); resistance_origins.setdefault(v,tf+' confirmed swing')
    supports=[x for x in lows if x<=p]; resistances=[x for x in highs if x>p+atr*.25]
    def distinct(values, reverse=False):
        levels=[]
        for v in sorted(set(values),reverse=reverse):
            if all(abs(v-x)>=atr*.5 for x in levels): levels.append(v)
        return levels[:3]
    sl=distinct(supports,True); tl=distinct(resistances)
    ladder={}
    for tf,frame in [('1D',d),('4H',h)]:
        for n in (20,50,99):
            prior=frame.iloc[:-1].tail(n)
            if len(prior)<n: continue
            v=float(prior.low.min()); t=float(prior.high.max())
            if v<=p and all(abs(v-x)>=atr*.5 for x in sl) and len(sl)<3:
                sl.append(v); origins.setdefault(v,f'{tf} {n}-bar range low')
            if t>p and all(abs(t-x)>=atr*.5 for x in tl) and len(tl)<3:
                tl.append(t); resistance_origins.setdefault(t,f'{tf} {n}-bar range high')
    sl.sort(reverse=True); tl.sort()
    ladder['Support coverage']='Historical levels available' if sl else 'Below observed historical support'
    for i in range(1,4):
        ladder[f'Projected ATR support {i}']=p-i*atr if p>i*atr else None
    ladder['Observed daily low']=float(d.low.min())
    ladder['Observed 4H low']=float(h.low.min())
    for i in range(3):
        sv=sl[i] if i<len(sl) else None
        tv=tl[i] if i<len(tl) else None
        ladder[f'Support {i+1}']=sv
        ladder[f'Support {i+1} source']=origins.get(sv,'Not found')
        ladder[f'Support {i+1} downside %']=round(100*(1-sv/p),2) if sv is not None else None
        ladder[f'TP{i+1}']=tv
        ladder[f'TP{i+1} source']=resistance_origins.get(tv,'Not found')
        ladder[f'TP{i+1} upside %']=round(100*(tv/p-1),2) if tv is not None else None
    ladder['Next support downside %']=round(100*(1-sl[0]/p),2) if sl else None
    if not supports: return {'Zone status':'Range references only; no confirmed swing support' if sl else 'No historical support below price','4H close':p,**ladder}
    support=max(supports); lo=max(support-atr*.25,0); hi=support+atr*.25
    stop=lo-atr*.5; target=min(resistances) if resistances else None
    entry=(lo+hi)/2
    rr=(target-entry)/(entry-stop) if target is not None and stop>0 and target>entry else None
    last=h.iloc[-1]; prev=h.iloc[-2]
    touch=last.low<=hi and last.high>=lo
    reclaim=touch and last.close>hi and last.close>last.open and last.close>prev.close
    status='Support retest confirmed' if reclaim else 'Inside potential buy zone' if lo<=p<=hi else 'Wait for support retest' if p>hi else 'Support failed'
    if stop<=0: status='Invalid stop geometry'
    return {'Zone status':status,'4H close':p,'Buy zone low':lo,'Buy zone high':hi,'Invalidation':stop if stop>0 else None,'Sell zone low':max(target-atr*.25,0) if target else None,'Sell zone high':target+atr*.25 if target else None,'Reward / risk':round(rr,2) if rr is not None else None,'Distance to buy %':round(100*(p-hi)/p,2) if p>hi else 0,'4H ATR':atr,**ladder}
