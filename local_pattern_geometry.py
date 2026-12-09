"""Experimental geometry-only detector. All indices refer to closed candles."""
import numpy as np
import pandas as pd

def scan_geometry(data, windows=(24,50,100,200,500), pivot=3, progress=None):
    d=data.reset_index(drop=True)
    h,l,c=(d[k].to_numpy(dtype=float) for k in ("high","low","close"))
    o=d["open"].to_numpy(dtype=float) if "open" in d else np.r_[c[:1],c[:-1]]
    t=d.timestamp.to_numpy()
    if len(t)>1 and np.any(np.diff(t)<=0): raise ValueError("Candles must be chronological and unique")
    if not np.isfinite(np.column_stack((h,l,c))).all() or np.any(h<l): raise ValueError("Invalid OHLC")
    prev=np.r_[c[0],c[:-1]] if len(c) else c
    atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14).mean().to_numpy()
    neg_l=-l; neg_h=-h; neg_c=-c
    highs=[]; lows=[]; seen=set(); results=[]
    for i in range(2*pivot,len(d)):
        j=i-pivot
        new_h=h[j]==max(h[j-pivot:i+1]) and np.sum(h[j-pivot:i+1]==h[j])==1
        new_l=l[j]==min(l[j-pivot:i+1]) and np.sum(l[j-pivot:i+1]==l[j])==1
        if new_h: highs.append(j)
        if new_l: lows.append(j)
        if progress and (i%1000==0 or i==len(d)-1): progress(i+1,len(d))
        if not np.isfinite(atr[i]) or atr[i]<=0: continue
        a=atr[i]
        def emit(name,side,points,window):
            key=(name,side,tuple(points))
            if key in seen: return
            seen.add(key)
            results.append(dict(pattern=name,side=side,detected_at=int(t[i]),window=window,
                start=int(t[min(points)]),end=int(t[max(points)]),duration_bars=max(points)-min(points)+1,
                swing_indices=list(points),swing_timestamps=[int(t[x]) for x in points]))
        # Candle-event scenarios use only prior completed boundaries.
        if i>=30:
            for side in (1,-1):
                H,L,C=(h,l,c) if side==1 else (neg_l,neg_h,neg_c)
                floor=min(L[i-20:i]); ceiling=max(H[i-20:i])
                sweep=L[i]<floor<C[i]
                narrow=ceiling-floor<5*a
                br=C[i]>ceiling
                rejection=floor<=L[i]<=floor+.3*a and C[i]>L[i]+.7*a
                if sweep: emit("Liquidity Sweep Reversal",side,[i-20+int(np.argmin(L[i-20:i])),i],24)
                if rejection: emit("Rejection Without Sweep",side,[i-20+int(np.argmin(L[i-20:i])),i],24)
                if narrow and sweep: emit("Consolidation Fakeout",side,[i-20,i],24)
                if sweep and C[i-1]<min(L[i-21:i-1]): emit("Bear Trap" if side==1 else "Bull Trap",side,[i-20,i-1,i],24)
                level=max(H[i-30:i-10])
                crossed=[k for k in range(i-10,i) if C[k-1]<=level<C[k]]
                if crossed and L[i]>=level-.5*a and L[i]<=level+.3*a and C[i]>level+.2*a:
                    emit("Resistance to Support Flip" if side==1 else "Support to Resistance Flip",side,[i-30+int(np.argmax(H[i-30:i-10])),crossed[0],i],50)
                if C[i-6]-C[i-25]>2*a and max(H[i-5:i])-min(L[i-5:i])<3*a and C[i]>max(H[i-5:i]): emit("Bull Flag Continuation" if side==1 else "Bear Flag Continuation",side,[i-25,i-6,i],50)
                if narrow and br: emit("Accumulation Breakout" if side==1 else "Distribution Breakdown",side,[i-20,i],24)
                if br and atr[i-1]<.75*np.nanmedian(atr[i-25:i-1]): emit("Volatility Compression and Expansion",side,[i-25,i],50)
        if not (new_h or new_l): continue
        for w in windows:
            # Sample confirmed pivots across the window, not just the latest three.
            hp=[x for x in highs[-500:] if x>=i-w]
            lp=[x for x in lows[-500:] if x>=i-w]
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
                            for side in (1,-1): emit(name,side,pts,w)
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
                            origin=min(pts); earlier=max(0,origin-max(10,w//2))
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
                p=[x for x in peaks[-100:] if x>=i-w]
                q=[x for x in troughs[-100:] if x>=i-w]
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
    # One formation per exact set of anchors; preserve possible directions.
    unique={}
    for row in results:
        key=(row["pattern"],tuple(row["swing_indices"]))
        if key in unique:
            old=unique[key]
            if old["side"]!=row["side"]: old["side"]=0
        else:
            unique[key]=row
    # Diagnostic overlap clusters; retain all distinct anchors for review.
    groups={}
    high_set=set(highs); low_set=set(lows)
    # Pivot membership is usable only after its right-side confirmation.
    for row in sorted(unique.values(),key=lambda x:(x["detected_at"],x["start"])):
        p=row["swing_indices"]; first=min(p); last=max(p)
        key=(row["pattern"],row["side"])
        active=groups.setdefault(key,[])
        active[:]=[q for q in active if q[1]>=first]
        matches=[q for q in active if (min(last,q[1])-max(first,q[0])+1)/max(1,max(last,q[1])-min(first,q[0])+1)>=.8]
        cluster=matches[0][2] if matches else f'{row["pattern"]}:{row["side"]}:{row["start"]}:{row["detected_at"]}'
        row["overlap_group"]=cluster
        row["overlap_candidate"]=bool(matches)
        active.append((first,last,cluster))
        # Descriptive evidence, not calibrated probability or trade confidence.
        scale=atr[np.searchsorted(t,row["detected_at"])]
        row["formation_range_atr"]=float((max(h[first:last+1])-min(l[first:last+1]))/scale)
        row["anchor_count"]=len(set(p))
        row["anchor_spacing_min"]=min(np.diff(sorted(set(p)))) if len(set(p))>1 else 0
        name=row["pattern"]
        score=None
        if name in ("Double Top","Double Bottom","Triple Top","Triple Bottom"):
            peaks=(h if "Top" in name else l)[p[::2]]
            score=100*max(0,1-np.ptp(peaks)/max(scale,1e-12))
        elif name in ("Equal Highs","Equal Lows"):
            peaks=(h if name=="Equal Highs" else l)[p]
            score=100*max(0,1-np.ptp(peaks)/max(scale,1e-12))
        elif name in ("Head and Shoulders","Inverse Head and Shoulders"):
            peaks=(h if name=="Head and Shoulders" else -l)[p[::2]]
            symmetry=max(0,1-abs(peaks[0]-peaks[-1])/scale)
            prominence=min(1,max(0,(peaks[1]-max(peaks[0],peaks[-1]))/(2*scale)))
            score=100*(.6*symmetry+.4*prominence)
        if score is None:
            clip=lambda x: float(np.clip(x,0,1))
            span=max(1,last-first)
            size=row["formation_range_atr"]
            H=h[first:last+1]; L=l[first:last+1]; C=c[first:last+1]
            if name in ("Ascending Triangle","Descending Triangle","Symmetrical Triangle","Bullish Pennant","Bearish Pennant","Rising Wedge","Falling Wedge","Ascending Channel","Descending Channel","Horizontal Channel","Bullish Rectangle","Bearish Rectangle","Broadening Formation","Diamond Top","Diamond Bottom"):
                # Fit boundaries using actual confirmed pivot membership.
                known=int(np.searchsorted(t,row["detected_at"]))-pivot
                up=[k for k in p if k<=known and k in high_set]; dn=[k for k in p if k<=known and k in low_set]
                if len(up)>=2 and len(dn)>=2:
                    u=np.polyfit(np.array(up)-first,h[up],1); v=np.polyfit(np.array(dn)-first,l[dn],1)
                    err=(np.mean(abs(np.polyval(u,np.array(up)-first)-h[up]))+np.mean(abs(np.polyval(v,np.array(dn)-first)-l[dn])))/scale
                    w0=u[1]-v[1]; w1=np.polyval(u,span)-np.polyval(v,span)
                    parallel=clip(1-abs(u[0]-v[0])*span/max(scale,abs(w0)))
                    contraction=clip((w0-w1)/max(scale,abs(w0)))
                    expansion=clip((w1-w0)/max(scale,abs(w0)))
                    if "Diamond" in name:
                        # Diamonds require middle expansion and subsequent contraction.
                        mid=len(H)//2; q=max(1,len(H)//3)
                        widths=[np.ptp(C[:q]),np.ptp(C[mid-q//2:mid+q//2+1]),np.ptp(C[-q:])]
                        shape=clip((widths[1]-max(widths[0],widths[2]))/scale)
                    elif name=="Broadening Formation": shape=expansion
                    elif any(x in name for x in ("Triangle","Pennant","Wedge")): shape=contraction
                    else: shape=parallel
                    score=100*(.55*clip(1-err/2)+.45*shape) if min(w0,w1)>0 or "Diamond" in name else 0
            elif name in ("Rounded Bottom","Rounded Top","Cup and Handle","Inverse Cup and Handle"):
                sign=1 if name in ("Rounded Bottom","Cup and Handle") else -1
                curve=sign*C
                if "Handle" in name and len(p)>=5: curve=sign*c[first:p[2]+1]
                m=np.array([z.mean() for z in np.array_split(curve,5)])
                depth=min(m[0],m[-1])-m[2]
                score=100*(.5*clip(depth/(4*scale))+.5*clip(1-abs(m[0]-m[-1])/(2*scale)))
            else:
                sign=row["side"] or 1
                move=sign*(C[-1]-C[-2]) if len(C)>1 else 0
                if name in ("Liquidity Sweep Reversal","Rejection Without Sweep","Consolidation Fakeout","Bull Trap","Bear Trap"):
                    wick=(c[last]-l[last]) if sign==1 else (h[last]-c[last])
                    score=100*(.65*clip(wick/(1.5*scale))+.35*clip(move/scale))
                elif "Flip" in name:
                    level=h[first] if sign==1 else l[first]
                    touch=l[last] if sign==1 else h[last]
                    score=100*(.6*clip(1-abs(touch-level)/scale)+.4*clip(sign*(c[last]-level)/scale))
                elif "Flag" in name:
                    pole=sign*(c[p[1]]-c[first])
                    score=100*(.6*clip(pole/(4*scale))+.4*clip(move/scale))
                else:
                    # Breakout/compression: distance beyond prior boundary and range compression.
                    level=max(H[:-1]) if sign==1 else min(L[:-1])
                    score=100*(.7*clip(sign*(C[-1]-level)/scale)+.3*clip(1-(max(H[:-1])-min(L[:-1]))/(8*scale)))
        row["geometry_score"]=None if score is None else round(float(score),2)
    # Forward observation only; never feed these labels into detection or entry.
    for row in unique.values():
        p=row["swing_indices"]; i=int(np.searchsorted(t,row["detected_at"]))
        first=min(p); last=max(p); scale=atr[i]
        name=row["pattern"]
        upper=float(max(h[first:last+1])); lower=float(min(l[first:last+1]))
        method="formation range"
        if name in ("Double Top","Triple Top","Head and Shoulders"):
            lower=float(min(l[p[1::2]])); method="horizontal neckline"
        elif name in ("Double Bottom","Triple Bottom","Inverse Head and Shoulders"):
            upper=float(max(h[p[1::2]])); method="horizontal neckline"
        row.update(boundary_upper=upper,boundary_lower=lower,boundary_method=method,
                   breakout_at=None,breakout_side=None,retest_at=None,failure_at=None,
                   favorable_atr=None,adverse_atr=None,observation_bars=min(50,len(c)-1-i))
        direction=row["side"]
        upper_slope=lower_slope=0.0
        if name in ("Ascending Triangle","Descending Triangle","Symmetrical Triangle","Bullish Pennant","Bearish Pennant","Rising Wedge","Falling Wedge","Ascending Channel","Descending Channel","Horizontal Channel","Broadening Formation"):
            up=[x for x in p if x<=i-pivot and x in high_set]; dn=[x for x in p if x<=i-pivot and x in low_set]
            if len(up)>=2 and len(dn)>=2:
                u=np.polyfit(np.array(up)-i,h[up],1); v=np.polyfit(np.array(dn)-i,l[dn],1)
                if u[1]>v[1]:
                    upper,lower=float(u[1]),float(v[1])
                    upper_slope,lower_slope=float(u[0]),float(v[0])
                    row.update(boundary_upper=upper,boundary_lower=lower,boundary_method="fitted pivot trendlines")
        row.update(upper_slope=upper_slope,lower_slope=lower_slope,breakout_strength=None,
                   breakout_body_atr=None,breakout_close_location=None,strong_retest_at=None,
                   breakout_level=None,observation_status="complete" if row["observation_bars"]==50 else "partial")
        end=min(len(c),i+51)
        for k in range(i+1,end):
            U=upper+upper_slope*(k-i); L=lower+lower_slope*(k-i)
            if U<=L: break
            side=1 if c[k]>U+.1*scale and c[k-1]<=U-upper_slope+.1*scale else -1 if c[k]<L-.1*scale and c[k-1]>=L-lower_slope-.1*scale else 0
            if not side or (direction and side!=direction): continue
            level=U if side==1 else L
            slope=upper_slope if side==1 else lower_slope
            row["breakout_level"]=level
            body=side*(c[k]-o[k])/scale
            location=(c[k]-l[k] if side==1 else h[k]-c[k])/max(h[k]-l[k],1e-12)
            row.update(breakout_body_atr=float(body),breakout_close_location=float(location),breakout_strength="strong" if body>=.5 and location>=.7 and side*(c[k]-level)>=.2*scale else "weak")
            row["breakout_at"]=int(t[k]); row["breakout_side"]=side
            finish=min(len(c),k+21)
            for j in range(k+1,finish):
                boundary=level+slope*(j-k)
                if side*(c[j]-boundary)<-.25*scale:
                    row["failure_at"]=int(t[j]); break
                touch=l[j] if side==1 else h[j]
                if row["retest_at"] is None and abs(touch-boundary)<=.3*scale and side*(c[j]-boundary)>=0:
                    row["retest_at"]=int(t[j])
                if row["strong_retest_at"] is None and abs(touch-boundary)<=.3*scale and side*(c[j]-boundary)>=.2*scale and side*(c[j]-o[j])>=.2*scale and (c[j]-l[j] if side==1 else h[j]-c[j])>=.5*(h[j]-l[j]):
                    row["strong_retest_at"]=int(t[j])
            if finish>k+1:
                row["favorable_atr"]=float(max(0,max(h[k+1:finish])-c[k] if side==1 else c[k]-min(l[k+1:finish]))/scale)
                row["adverse_atr"]=float(max(0,c[k]-min(l[k+1:finish]) if side==1 else max(h[k+1:finish])-c[k])/scale)
            row["followup_bars"]=finish-k-1
            break
        row.setdefault("followup_bars",0)
    # Rank only after the full scan: retrospective review, never a live signal.
    best={}
    for row in unique.values():
        key=row["overlap_group"]
        rank=(row["geometry_score"] if row["geometry_score"] is not None else -1,-row["detected_at"])
        if key not in best or rank>best[key][0]: best[key]=(rank,row)
    for row in unique.values():
        row["representative"]=best[row["overlap_group"]][1] is row
    return pd.DataFrame(unique.values(),columns=["pattern","side","detected_at","window","start","end","duration_bars","swing_indices","swing_timestamps","overlap_group","overlap_candidate","formation_range_atr","anchor_count","anchor_spacing_min","geometry_score","representative","boundary_upper","boundary_lower","boundary_method","breakout_at","breakout_side","retest_at","failure_at","favorable_atr","adverse_atr","observation_bars","followup_bars","upper_slope","lower_slope","breakout_strength","breakout_body_atr","breakout_close_location","strong_retest_at","breakout_level","observation_status"])

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("csv",help="Chronological closed candles: timestamp (Unix seconds), high, low, close")
    p.add_argument("--output",default="pattern_geometry_results.csv")
    args=p.parse_args()
    result=scan_geometry(pd.read_csv(args.csv),progress=lambda n,total: print(f"{n}/{total}",flush=True))
    result.to_csv(args.output,index=False)
    print(result.groupby("pattern").size().to_string())
