"""Independent textbook hypotheses, evaluated only using closed candles."""
import pandas as pd
import numpy as np

RULES = ("trend", "regime", "pole", "retracement", "geometry",
         "volume_contraction", "breakout_volume", "body", "close_strength", "combined")

def make_rule(b, name):
    def check(r, k):
        c=b.iloc[k]; side=int(r.side)
        signal_close=b.index[k]+pd.Timedelta(minutes=15)
        def window(a,z):
            return b.loc[(b.index+pd.Timedelta(minutes=15)>pd.Timestamp(a)) &
                         (b.index+pd.Timedelta(minutes=15)<=min(pd.Timestamp(z),signal_close))]
        pole=window(r.pole_start,r.pole_end)
        flag=window(r.pole_end,r.end)
        span=c.high-c.low
        prior=b.volume.iloc[max(0,k-20):k]
        tests={
            "trend": r.context_direction==("UP" if side==1 else "DOWN"),
            "regime": str(r.context_regime).upper() in ("TREND","PULLBACK"),
            "pole": r.pole_atr>=3,
            "retracement": .15<=r.retracement<=.60,
            "geometry": side*r.upper_slope<=0 and side*r.lower_slope<=0,
            "volume_contraction": len(pole)>0 and len(flag)>0 and flag.volume.mean()<pole.volume.mean(),
            "breakout_volume": len(prior)==20 and prior.mean()>0 and c.volume>=1.5*prior.mean(),
            "body": span>0 and side*(c.close-c.open)>=.6*span,
            "close_strength": span>0 and (c.close-c.low if side==1 else c.high-c.close)>=.75*span,
        }
        # Context and geometry are frozen at recognition, not future lifecycle.
        failed=[key for key in tests if (name=="combined" or key==name) and not tests[key]]
        return not failed, "textbook_reject:"+",".join(failed)
    return check
