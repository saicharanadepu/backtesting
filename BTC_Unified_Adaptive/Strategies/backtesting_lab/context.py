"""Aggregate only complete UTC candles; weekly boundary is Monday UTC."""
import pandas as pd
from smc_monitor import FRAMES

def build_context(data):
    result={}
    for name,step in FRAMES.items():
        if step==60: continue
        offset=345600 if name=="1W" else 0
        d=data.assign(bucket=((data.timestamp-offset)//step)*step+offset)
        grouped=d.groupby("bucket",sort=True)
        frame=grouped.agg(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last"),volume=("volume","sum"),count=("timestamp","size"))
        if "taker_buy_base_volume" in d:
            frame["taker_buy_base_volume"]=grouped.taker_buy_base_volume.sum(min_count=step//60)
        result[name]=frame[frame["count"]==step//60].drop(columns="count").reset_index().rename(columns={"bucket":"timestamp"})
    return result

def closed_context(context,stamp):
    return {name:frame.iloc[:frame.timestamp.searchsorted(stamp-FRAMES[name],side="right")].tail(500) for name,frame in context.items()}
