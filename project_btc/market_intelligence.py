"""Project BTC research features. Input must contain closed OHLCV candles only."""
import numpy as np
import pandas as pd

TIMEFRAMES = ("15m", "30m", "1h", "4h", "1d", "1w")

def market_features(candles: pd.DataFrame, trend_window=50, atr_window=14, sweep_window=20):
    """Compute features as of each candle close; execute signals no earlier than next open."""
    if min(trend_window, atr_window, sweep_window) < 2:
        raise ValueError("Windows must be at least two")
    required = ["open", "high", "low", "close", "volume"]
    if not candles.index.is_monotonic_increasing or not candles.index.is_unique:
        raise ValueError("Candles must be chronological and unique")
    d = candles[required].astype(float)
    if not np.isfinite(d.to_numpy()).all() or (d.volume < 0).any():
        raise ValueError("Invalid OHLCV")
    if ((d.high < d[["open","close","low"]].max(axis=1)) | (d.low > d[["open","close"]].min(axis=1)) | (d.low <= 0)).any():
        raise ValueError("Invalid candle bounds")
    prev = d.close.shift()
    tr = pd.concat([d.high-d.low,(d.high-prev).abs(),(d.low-prev).abs()],axis=1).max(axis=1)
    atr = tr.rolling(atr_window).mean()
    ema = d.close.ewm(span=trend_window,adjust=False,min_periods=trend_window).mean()
    slope = (ema-ema.shift(5))/atr.replace(0,np.nan)
    prior_high = d.high.shift().rolling(sweep_window).max()
    prior_low = d.low.shift().rolling(sweep_window).min()
    baseline_volume = d.volume.shift().rolling(sweep_window).mean()
    out = pd.DataFrame(index=d.index)
    out["atr"] = atr
    out["trend_slope"] = slope
    out["regime"] = np.select([slope > .25,slope < -.25,slope.notna()],["bullish","bearish","sideways"],default="unknown")
    out["relative_volume"] = d.volume / baseline_volume.replace(0,np.nan)
    out["volatility_fraction"] = atr / d.close
    out["sell_side_sweep"] = (d.low < prior_low) & (d.close > prior_low)
    out["buy_side_sweep"] = (d.high > prior_high) & (d.close < prior_high)
    out["ready"] = slope.notna() & prior_high.notna() & out.relative_volume.notna()
    return out
