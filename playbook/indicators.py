"""Chỉ báo cho sổ tay (nhân quả: giá trị tại nến i chỉ dùng dữ liệu tới nến i)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from structure.indicators import atr, ema, rsi

__all__ = ["atr", "ema", "rsi", "macd", "bollinger", "stochastic", "donchian", "pivots", "fractal_swings"]


def macd(close: pd.Series, fast: int, slow: int, signal: int) -> tuple[pd.Series, pd.Series]:
    main = ema(close, fast) - ema(close, slow)
    return main, ema(main, signal)


def bollinger(close: pd.Series, period: int, width: float) -> tuple[pd.Series, pd.Series, pd.Series]:
    mid = close.rolling(period).mean()
    std = close.rolling(period).std(ddof=0)
    return mid - width * std, mid, mid + width * std


def stochastic(df: pd.DataFrame, k_period: int, k_smooth: int, d_period: int) -> tuple[pd.Series, pd.Series]:
    low, high = df["low"].rolling(k_period).min(), df["high"].rolling(k_period).max()
    raw = 100 * (df["close"] - low) / (high - low).replace(0, np.nan)
    k = raw.rolling(k_smooth).mean()
    return k, k.rolling(d_period).mean()


def donchian(df: pd.DataFrame, period: int) -> tuple[pd.Series, pd.Series]:
    """Đỉnh/đáy của `period` nến TRƯỚC nến hiện tại (để so close hiện tại với kênh)."""
    return df["high"].rolling(period).max().shift(1), df["low"].rolling(period).min().shift(1)


def pivots(day: pd.DataFrame) -> pd.DataFrame:
    """Pivot cổ điển từ nến ngày: P, R1, R2, S1, S2."""
    h, l, c = day["high"], day["low"], day["close"]
    p = (h + l + c) / 3
    return pd.DataFrame({"p": p, "r1": 2 * p - l, "s1": 2 * p - h, "r2": p + (h - l), "s2": p - (h - l)})


def anchor_candles(df: pd.DataFrame, cfg: dict | None) -> tuple[np.ndarray, np.ndarray] | None:
    """Nến được làm điểm neo trendline / cạnh kênh (đỉnh, đáy); None = không lọc (`cfg` rỗng).

    Nến xấu (người dùng 2026-12-14: hạn chế râu dài, thân quá bé): thân < `min_body` × biên độ nến (doji, con xoay) hoặc
    râu phía điểm neo (râu trên với đỉnh, râu dưới với đáy) > `max_wick` × biên độ nến (pin bar, râu quét).
    """
    if not cfg:
        return None
    o, h, l, c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    rng = h - l
    body_ok = np.abs(c - o) >= cfg["min_body"] * rng
    top, bottom = np.maximum(o, c), np.minimum(o, c)
    valid = rng > 0
    return (valid & body_ok & (h - top <= cfg["max_wick"] * rng),
            valid & body_ok & (bottom - l <= cfg["max_wick"] * rng))


def fractal_swings(df: pd.DataFrame, left: int, right: int) -> tuple[np.ndarray, np.ndarray]:
    """Mảng bool: nến là swing high / swing low (cao/thấp hơn hẳn `left` nến trái và `right` nến phải).

    Swing ở vị trí s chỉ được biết khi nến s + right đã đóng.
    """
    h, l = df["high"].to_numpy(float), df["low"].to_numpy(float)
    n, width = len(df), left + right + 1
    is_high, is_low = np.zeros(n, bool), np.zeros(n, bool)
    if n < width:
        return is_high, is_low
    others = np.r_[0:left, left + 1:width]  # vị trí các nến xung quanh trong cửa sổ (bỏ nến giữa)
    hw, lw = sliding_window_view(h, width), sliding_window_view(l, width)  # hàng j = nến j … j + width − 1
    is_high[left:n - right] = hw[:, left] > hw[:, others].max(axis=1)
    is_low[left:n - right] = lw[:, left] < lw[:, others].min(axis=1)
    return is_high, is_low
