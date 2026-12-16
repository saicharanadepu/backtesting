"""Experimental geometry-only detector. All indices refer to closed candles."""
import numpy as np
import pandas as pd

def scan(data,scale):
    d=data.reset_index(drop=True)
    h,l,c=(d[k].to_numpy(dtype=float) for k in ("high","low","close"))
    o=d["open"].to_numpy(dtype=float) if "open" in d else np.r_[c[:1],c[:-1]]
    t=d.timestamp.tolist()

    if not np.isfinite(np.column_stack((h,l,c))).all() or np.any(h<l): raise ValueError("Invalid OHLC")
    prev=np.r_[c[0],c[:-1]] if len(c) else c
    atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14).mean().to_numpy()
    neg_l=-l; neg_h=-h; neg_c=-c
    highs=[]; lows=[]; seen=set(); results=[]
    highmap={};lowmap={}; anchors=[];seen=set();results=[]
    for i in range(len(c)):
        highmap[h[i]]=i;lowmap[l[i]]=i
        ph=highmap.get(d.micro_high_price.iat[i]);pl=lowmap.get(d.micro_low_price.iat[i])
        if not np.isfinite(atr[i]) or atr[i]<=0:continue
        a=atr[i]
        def emit(name,side,points,window=None):
            key=(name,tuple(points))
            if key in seen:return
            seen.add(key)
            upper=max(h[min(points):max(points)+1]);lower=min(l[min(points):max(points)+1])
            if name in ('Double Top','Triple Top','Head and Shoulders'):lower=min(l[points[1::2]])
            if name in ('Double Bottom','Triple Bottom','Inverse Head and Shoulders'):upper=max(h[points[1::2]])
            results.append(dict(pattern=name,side=side,detected_at=t[i],start=t[min(points)],end=t[max(points)],upper=upper,lower=lower,span_bars=max(points)-min(points)+1,confirmation_bars=i-max(points),scale=scale,atr=a))
        if len(anchors)>=3:
            base=anchors[-3];split=anchors[-2];tip=anchors[-1]
            if base<split<tip<i:
                for side,H,L,C in [(1,h,l,c),(-1,neg_l,neg_h,neg_c)]:
                    floor=min(L[base:i]);ceiling=max(H[base:i]);bottom=base+int(np.argmin(L[base:i]))
                    narrow=ceiling-floor<5*a
                    if L[i]<floor<C[i]:
                        emit('Liquidity Sweep Reversal',side,[bottom,i])
                        if narrow:emit('Consolidation Fakeout',side,[base,i])
                    if floor<=L[i]<=floor+.3*a and C[i]>L[i]+.7*a:emit('Rejection Without Sweep',side,[bottom,i])
                    old=min(L[base:i-1])
                    if C[i-1]<old<C[i]:emit('Bear Trap' if side==1 else 'Bull Trap',side,[base,i-1,i])
                    level=max(H[base:split])
                    crossed=np.flatnonzero(C[split:i]>level)
                    if len(crossed) and level-.5*a<=L[i]<=level+.3*a and C[i]>level+.2*a:
                        emit('Resistance to Support Flip' if side==1 else 'Support to Resistance Flip',side,[base+int(np.argmax(H[base:split])),split+int(crossed[0]),i])
                    if C[i]>ceiling:
                        if narrow:emit('Accumulation Breakout' if side==1 else 'Distribution Breakdown',side,[base,i])
                        if atr[i-1]<.75*np.nanmedian(atr[base:tip]):emit('Volatility Compression and Expansion',side,[base,i])
                    pole=H[split]-L[base]
                    if pole>2*a and H[split]==max(H[base:tip+1]) and 0<(H[split]-min(L[split+1:i]))/pole<.65 and C[i]>max(H[split:i]):
                        emit('Bull Flag Continuation' if side==1 else 'Bear Flag Continuation',side,[base,split,tip,i])
        for j,is_high in sorted([(x,s) for x,s in [(ph,True),(pl,False)] if x is not None]):
            if anchors and j<=anchors[-1]:continue
            anchors.append(j)
            (highs if is_high else lows).append(j)
            windows=sorted({i-anchors[-n] for n in (3,5,6,9,13) if len(anchors)>=n and i-anchors[-n]>=5})
            for w in windows:
                # Sample confirmed pivots across the window, not just the latest three.
                hp=[x for x in highs[-13:] if x>=i-w]
                lp=[x for x in lows[-13:] if x>=i-w]
                if len(hp)>=3 and len(lp)>=3:
                    u=[hp[0],hp[len(hp)//2],hp[-1]]
                    v=[lp[0],lp[len(lp)//2],lp[-1]]
                    if max(u[-1],v[-1])==j:
                        U=h[u]; V=l[v]; pts=sorted(set(u+v))
                        dh=U[-1]-U[0]; dl=V[-1]-V[0]
                        flatH=np.ptp(U)<=.8*a; flatL=np.ptp(V)<=.8*a
                        riseH=np.all(np.diff(U)>.15*a); fallH=np.all(np.diff(U)<-.15*a)
                        riseL=np.all(np.diff(V)>.15*a); fallL=np.all(np.diff(V)<-.15*a)
                        widths=U-V
                        if min(widths)>0:
                            shrink=widths[-1]<.8*widths[0]
                            expand=widths[-1]>1.2*widths[0]
                            def both(name):
                                emit(name,0,pts,w)
                            if flatH and riseL: emit("Ascending Triangle",1,pts,w)
                            if flatL and fallH: emit("Descending Triangle",-1,pts,w)
                            if fallH and riseL and shrink:
                                both("Symmetrical Triangle")
                                origin=min(pts); earlier=max(0,origin-w//2)
                                if c[origin]-c[earlier]>2*a: emit("Bullish Pennant",1,pts,w)
                                if c[origin]-c[earlier]<-2*a: emit("Bearish Pennant",-1,pts,w)
                            if flatH and flatL:
                                emit("Bullish Rectangle",1,pts,w); emit("Bearish Rectangle",-1,pts,w); both("Horizontal Channel")
                            if riseH and riseL:
                                if shrink: emit("Rising Wedge",-1,pts,w)
                                if abs(dh-dl)<a: both("Ascending Channel")
                            if fallH and fallL:
                                if shrink: emit("Falling Wedge",1,pts,w)
                                if abs(dh-dl)<a: both("Descending Channel")
                            if riseH and fallL and expand: both("Broadening Formation")
                            if widths[1]>1.3*max(widths[0],widths[2]) and U[1]>max(U[0],U[2])+.3*a and V[1]<min(V[0],V[2])-.3*a:
                                origin=min(pts); earlier=max(0,origin-w//2)
                                prior=c[origin]-c[earlier]
                                if prior>2*a: emit("Diamond Top",-1,pts,w)
                                elif prior< -2*a: emit("Diamond Bottom",1,pts,w)
                        if flatH: emit("Equal Highs",-1,u,w)
                        if flatL: emit("Equal Lows",1,v,w)
                if i>=w+max(3,w//8):
                    handle=max(3,w//8); rim=i-handle
                    for direction in (1,-1):
                        cup=direction*c[rim-w+1:rim+1]; tail=direction*c[rim:i+1]
                        m=np.array([z.mean() for z in np.array_split(cup,5)])
                        depth=min(m[0],m[4])-m[2]; pull=tail[0]-min(tail)
                        if m[0]>m[1]>m[2]<m[3]<m[4] and depth>2*a and abs(m[0]-m[4])<a and .15*depth<=pull<=.5*depth and tail[-1]>min(tail)+.2*a:
                            emit("Cup and Handle" if direction==1 else "Inverse Cup and Handle",direction,[rim-w+1,rim-w+1+int(np.argmin(cup)),rim,rim+int(np.argmin(tail)),i],w)
                if i>=w:
                    segments=np.array_split(c[i-w+1:i+1],5)
                    means=np.array([x.mean() for x in segments])
                    for side in (1,-1):
                        m=side*means
                        if m[0]>m[1]>m[2]<m[3]<m[4] and min(m[0],m[4])-m[2]>2*a and abs(m[0]-m[4])<a:
                            pts=[i-w+1+int(k*(w-1)/4) for k in range(5)]
                            emit("Rounded Bottom" if side==1 else "Rounded Top",side,pts,w)
                            # Handle must follow the right rim, not be part of the cup itself.
                            pass
                for side,peaks,troughs,price,opposite in ((1,lows,highs,neg_l,h),(-1,highs,lows,h,neg_l)):
                    p=[x for x in peaks[-13:] if x>=i-w]
                    q=[x for x in troughs[-13:] if x>=i-w]
                    if len(p)>=2 and p[-1]==j:
                        x,y=p[-2:]
                        middle=[z for z in q if x<z<y]
                        if middle and abs(price[x]-price[y])<=.6*a:
                            z=max(middle,key=lambda z:opposite[z])
                            if opposite[z]+min(price[x],price[y])>=a:
                                emit("Double Bottom" if side==1 else "Double Top",side,[x,z,y],w)
                    if len(p)>=3 and p[-1]==j:
                        x,y,z=p[-3:]
                        left=[k for k in q if x<k<y]; right=[k for k in q if y<k<z]
                        if left and right:
                            u=max(left,key=lambda k:opposite[k]); v=max(right,key=lambda k:opposite[k])
                            if min(opposite[u],opposite[v])+min(price[x],price[y],price[z])>=a:
                                if max(price[x],price[y],price[z])-min(price[x],price[y],price[z])<=.6*a:
                                    emit("Triple Bottom" if side==1 else "Triple Top",side,[x,u,y,v,z],w)
                                if abs(price[x]-price[z])<=.6*a and price[y]>max(price[x],price[z])+.7*a:
                                    emit("Inverse Head and Shoulders" if side==1 else "Head and Shoulders",side,[x,u,y,v,z],w)
    return pd.DataFrame(results,columns="pattern side detected_at start end upper lower span_bars confirmation_bars scale atr".split())
