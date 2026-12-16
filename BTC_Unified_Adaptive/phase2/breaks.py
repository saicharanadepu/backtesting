"""Sequential close confirmations. Keep discovery records immutable."""
import pandas as pd
def follow(candles,patterns):
    waiting={}
    events=[]
    grouped={k:list(g.itertuples()) for k,g in patterns.groupby('detected_at')}
    for bar in candles.itertuples():
        for r in grouped.get(bar.timestamp,[]):
            if r.reason=='watch for confirmed break':
                key=(r.pattern,r.scale,r.side)
                waiting[key]=r
            elif r.eligible:
                events.append([r.review_id,r.pattern,r.detected_at,bar.timestamp,r.side,'context eligible'])
        for key,r in list(waiting.items()):
            side=1 if bar.close>r.upper else -1 if bar.close<r.lower else 0
            if side:
                if side==r.side or r.side==0:
                    events.append([r.review_id,r.pattern,r.detected_at,bar.timestamp,side,'closed outside formation'])
                del waiting[key]
    return pd.DataFrame(events,columns=['review_id','pattern','detected_at','setup_at','side','reason'])
