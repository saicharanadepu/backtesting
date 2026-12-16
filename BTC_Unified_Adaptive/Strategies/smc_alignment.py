import math
FRAMES={"4H":14400,"1H":3600,"30M":1800,"15M":900,"5M":300,"1M":60}
def structure_bias(d):
    if len(d)<20: return "Unavailable"
    h=list(d.high); l=list(d.low)
    highs=[h[i] for i in range(2,len(h)-2) if h[i]>max(h[i-2:i]+h[i+1:i+3])]
    lows=[l[i] for i in range(2,len(l)-2) if l[i]<min(l[i-2:i]+l[i+1:i+3])]
    if min(len(highs),len(lows))<2:return "Unavailable"
    if highs[-1]>highs[-2] and lows[-1]>lows[-2]:return "Bullish"
    if highs[-1]<highs[-2] and lows[-1]<lows[-2]:return "Bearish"
    return "Mixed"
def alignment(tf,direction,biases):
    higher=[biases.get(k,"Unavailable") for k,v in FRAMES.items() if v>FRAMES[tf]]
    if not higher:return "Top timeframe"
    if "Unavailable" in higher:return "Incomplete HTF evidence"
    desired="Bullish" if direction=="Long" else "Bearish"
    opposite="Bearish" if direction=="Long" else "Bullish"
    if all(x==desired for x in higher):return "HTF aligned"
    if all(x==opposite for x in higher):return "Countertrend candidate"
    return "Mixed / WAIT"
def cost_target(e,s,sign):
    if not all(math.isfinite(x) for x in (e,s)) or min(e,s)<=0 or sign*(e-s)<=0:return None
    stop_fill=s*(1-sign*.0005)
    loss=sign*(e-stop_fill)+.001*(e+stop_fill)
    required=(sign*e+.001*e+2*loss)/((sign-.001)*(1-sign*.0005))
    gross=e+sign*2.3*abs(e-s)
    target=max(gross,required) if sign==1 else min(gross,required)
    return target if target>0 and math.isfinite(target) else None
