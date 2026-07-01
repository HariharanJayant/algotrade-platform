"""
Technical indicator library.

All functions take and return pandas Series/DataFrames so they compose
cleanly inside the strategy engine and backtester. Implementations follow
the standard, well-published formulas for each indicator (these are the
same formulas found in any technical-analysis textbook) -- nothing here is
proprietary or guarantees predictive power. Indicators describe what price
has done, not what it will do.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def sma(series: pd.Series, window: int) -> pd.Series:
    """Simple moving average."""
    return series.rolling(window=window, min_periods=window).mean()


def ema(series: pd.Series, window: int) -> pd.Series:
    """Exponential moving average."""
    return series.ewm(span=window, adjust=False, min_periods=window).mean()


def wma(series: pd.Series, window: int) -> pd.Series:
    """Linearly weighted moving average."""
    weights = np.arange(1, window + 1)

    def _wma(x):
        return np.dot(x, weights) / weights.sum()

    return series.rolling(window).apply(_wma, raw=True)


def rsi(series: pd.Series, window: int = 14) -> pd.Series:
    """Relative Strength Index (Wilder's smoothing)."""
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(alpha=1 / window, min_periods=window, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / window, min_periods=window, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    out = 100 - (100 / (1 + rs))
    return out.fillna(50)


def macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    """Moving Average Convergence Divergence. Returns macd, signal, histogram."""
    fast_ema = ema(series, fast)
    slow_ema = ema(series, slow)
    macd_line = fast_ema - slow_ema
    signal_line = macd_line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    histogram = macd_line - signal_line
    return pd.DataFrame({"macd": macd_line, "signal": signal_line, "histogram": histogram})


def bollinger_bands(series: pd.Series, window: int = 20, num_std: float = 2.0) -> pd.DataFrame:
    """Bollinger Bands: middle (SMA), upper, lower, and %B."""
    mid = sma(series, window)
    std = series.rolling(window=window, min_periods=window).std()
    upper = mid + num_std * std
    lower = mid - num_std * std
    percent_b = (series - lower) / (upper - lower)
    return pd.DataFrame({"mid": mid, "upper": upper, "lower": lower, "percent_b": percent_b})


def atr(df: pd.DataFrame, window: int = 14) -> pd.Series:
    """Average True Range. df must have high, low, close columns."""
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / window, min_periods=window, adjust=False).mean()


def stochastic_oscillator(df: pd.DataFrame, k_window: int = 14, d_window: int = 3) -> pd.DataFrame:
    """Stochastic oscillator %K and %D. df must have high, low, close columns."""
    low_min = df["low"].rolling(window=k_window).min()
    high_max = df["high"].rolling(window=k_window).max()
    percent_k = 100 * (df["close"] - low_min) / (high_max - low_min)
    percent_d = percent_k.rolling(window=d_window).mean()
    return pd.DataFrame({"k": percent_k, "d": percent_d})


def adx(df: pd.DataFrame, window: int = 14) -> pd.Series:
    """Average Directional Index -- trend strength regardless of direction."""
    high, low, close = df["high"], df["low"], df["close"]

    up_move = high.diff()
    down_move = -low.diff()

    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

    tr = pd.concat([
        high - low,
        (high - close.shift(1)).abs(),
        (low - close.shift(1)).abs(),
    ], axis=1).max(axis=1)

    atr_val = tr.ewm(alpha=1 / window, min_periods=window, adjust=False).mean()
    plus_di = 100 * pd.Series(plus_dm, index=df.index).ewm(alpha=1 / window, min_periods=window, adjust=False).mean() / atr_val
    minus_di = 100 * pd.Series(minus_dm, index=df.index).ewm(alpha=1 / window, min_periods=window, adjust=False).mean() / atr_val

    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return dx.ewm(alpha=1 / window, min_periods=window, adjust=False).mean().fillna(0)


def obv(df: pd.DataFrame) -> pd.Series:
    """On-Balance Volume. df must have close and volume columns."""
    direction = np.sign(df["close"].diff()).fillna(0)
    return (direction * df["volume"]).cumsum()


def vwap(df: pd.DataFrame) -> pd.Series:
    """Volume Weighted Average Price (cumulative, intraday-style)."""
    typical_price = (df["high"] + df["low"] + df["close"]) / 3
    cum_vol = df["volume"].cumsum()
    cum_vol_price = (typical_price * df["volume"]).cumsum()
    return cum_vol_price / cum_vol.replace(0, np.nan)


def rate_of_change(series: pd.Series, window: int = 10) -> pd.Series:
    """Percentage rate of change over `window` periods."""
    return series.pct_change(periods=window) * 100


def annotate_all(df: pd.DataFrame) -> pd.DataFrame:
    """
    Convenience helper used by the strategy engine: attaches a standard
    battery of indicators onto a copy of the OHLCV dataframe so strategies
    can reference columns by name instead of recomputing them.
    """
    out = df.copy()
    out["sma_20"] = sma(out["close"], 20)
    out["sma_50"] = sma(out["close"], 50)
    out["sma_200"] = sma(out["close"], 200)
    out["ema_12"] = ema(out["close"], 12)
    out["ema_26"] = ema(out["close"], 26)
    out["rsi_14"] = rsi(out["close"], 14)

    macd_df = macd(out["close"])
    out["macd"] = macd_df["macd"]
    out["macd_signal"] = macd_df["signal"]
    out["macd_hist"] = macd_df["histogram"]

    bb_df = bollinger_bands(out["close"])
    out["bb_mid"] = bb_df["mid"]
    out["bb_upper"] = bb_df["upper"]
    out["bb_lower"] = bb_df["lower"]
    out["bb_percent_b"] = bb_df["percent_b"]

    if {"high", "low"}.issubset(out.columns):
        out["atr_14"] = atr(out, 14)
        out["adx_14"] = adx(out, 14)
        stoch_df = stochastic_oscillator(out)
        out["stoch_k"] = stoch_df["k"]
        out["stoch_d"] = stoch_df["d"]

    if "volume" in out.columns:
        out["obv"] = obv(out)

    out["roc_10"] = rate_of_change(out["close"], 10)
    return out
