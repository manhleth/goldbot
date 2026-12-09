"""Chất lượng cú phá mẫu hình (docs/knowledge/active-trading.md mục 3.2 và 7 — Lớp 11 "Phá vỡ và phá vỡ sai").

Tính trên khung của mẫu hình (meta["tf"]) tại nến phá k (nến đóng lúc lệnh có hiệu lực), chỉ dùng nến tới k:
- q1 tốc độ: close[k] − close[k − bars] theo chiều phá ≥ `min_atr` × ATR (giá tiến NHANH tới đường → dễ phá thật).
- q2 nén trước: độ rộng Bollinger(period, width) ở nến k − 1 ≤ phân vị `pct`% của `lookback` nến trước đó.
- q3 động lượng: histogram MACD(fast, slow, signal) cùng dấu chiều phá và lớn hơn (theo chiều phá) `bars` nến trước.
- q4 không phân kỳ ngược: không có phân kỳ thường RSI giữa 2 đỉnh swing gần nhất (BUY: giá đỉnh cao hơn, RSI đỉnh thấp
  hơn) / 2 đáy swing gần nhất (SELL) đã xác nhận trong `lookback` nến.

Cấu hình `break_quality`:
  checks: [q1]          # điều kiện bắt buộc (rỗng = chỉ ghi lại meta["q"] để thống kê)
  when: [range]         # áp khi môi trường D1 (playbook/environment.py) thuộc các trạng thái này; "always" = mọi lúc
  kinds: [flag, triangle_break, channel_break, neckline_break]
  q1: {bars: 3, min_atr: 1.0}, q2: {period: 20, width: 2.0, lookback: 120, pct: 30},
  q3: {fast: 12, slow: 26, signal: 9, bars: 3}, q4: {rsi: 14, swing: 3, lookback: 40}, atr: 14
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd

from playbook import indicators as ind
from playbook.common import MarketData
from playbook.environment import env_frame, lookup
from playbook.orders import Order

KINDS = ("flag", "triangle_break", "channel_break", "neckline_break")
DEFAULTS = {"q1": {"bars": 3, "min_atr": 1.0}, "q2": {"period": 20, "width": 2.0, "lookback": 120, "pct": 30},
            "q3": {"fast": 12, "slow": 26, "signal": 9, "bars": 3}, "q4": {"rsi": 14, "swing": 3, "lookback": 40},
            "atr": 14}


class _Frame:
    """Chỉ báo của một khung, tính một lần."""

    def __init__(self, df: pd.DataFrame, c: dict) -> None:
        self.close_time = df["close_time"]
        self.c = df["close"].to_numpy(float)
        self.h, self.l = df["high"].to_numpy(float), df["low"].to_numpy(float)
        self.atr = ind.atr(df, c["atr"]).to_numpy(float)
        lo, _, hi = ind.bollinger(df["close"], c["q2"]["period"], c["q2"]["width"])
        self.width = (hi - lo).to_numpy(float)
        main, signal = ind.macd(df["close"], c["q3"]["fast"], c["q3"]["slow"], c["q3"]["signal"])
        self.hist = (main - signal).to_numpy(float)
        self.rsi = ind.rsi(df["close"], c["q4"]["rsi"]).to_numpy(float)
        is_high, is_low = ind.fractal_swings(df, c["q4"]["swing"], c["q4"]["swing"])
        self.highs, self.lows = np.flatnonzero(is_high), np.flatnonzero(is_low)
        self.swing = c["q4"]["swing"]

    def index(self, t: pd.Timestamp) -> int:
        return int(self.close_time.searchsorted(t, side="left"))


def flags(f: _Frame, k: int, d: int, c: dict) -> dict[str, bool]:
    q1c, q2c, q3c, q4c = c["q1"], c["q2"], c["q3"], c["q4"]
    out = {}
    b = q1c["bars"]
    out["q1"] = bool(k >= b and np.isfinite(f.atr[k]) and (f.c[k] - f.c[k - b]) * d >= q1c["min_atr"] * f.atr[k])
    lb = q2c["lookback"]
    if k - 1 >= lb and np.isfinite(f.width[k - 1]):
        window = f.width[k - 1 - lb:k - 1]
        window = window[np.isfinite(window)]
        out["q2"] = bool(len(window) and f.width[k - 1] <= np.percentile(window, q2c["pct"]))
    else:
        out["q2"] = False
    b3 = q3c["bars"]
    out["q3"] = bool(k >= b3 and np.isfinite(f.hist[k]) and f.hist[k] * d > 0 and f.hist[k] * d > f.hist[k - b3] * d)
    pivots = f.highs if d == 1 else f.lows
    known = pivots[(pivots + f.swing <= k) & (pivots >= k - q4c["lookback"])]
    diverge = False
    if len(known) >= 2:
        a, b2 = known[-2], known[-1]
        price = f.h if d == 1 else f.l
        if d == 1:
            diverge = price[b2] > price[a] and f.rsi[b2] < f.rsi[a]
        else:
            diverge = price[b2] < price[a] and f.rsi[b2] > f.rsi[a]
    out["q4"] = not bool(diverge)
    return out


def apply_quality(orders: list[Order], data: MarketData, cfg: dict, env: pd.DataFrame | None = None,
                  env_cfg: dict | None = None) -> list[Order]:
    """Ghi meta["q"] cho lệnh phá mẫu hình; bỏ lệnh không đạt `checks` khi môi trường thuộc `when`."""
    if not orders:
        return orders
    c = {**DEFAULTS, **cfg, **{q: {**DEFAULTS[q], **(cfg.get(q) or {})} for q in ("q1", "q2", "q3", "q4")}}
    kinds = set(c.get("kinds") or KINDS)
    checks = list(c.get("checks") or [])
    when = c.get("when", "always")
    states = None
    if checks and when != "always":
        env = env_frame(data, env_cfg) if env is None else env
        states = lookup(env, [o.time for o in orders])["state"].tolist()
    frames: dict[str, _Frame] = {}
    out = []
    for i, o in enumerate(orders):
        tf, kind = o.meta.get("tf"), o.meta.get("kind")
        if kind not in kinds or tf is None or o.meta.get("group"):
            out.append(o)
            continue
        f = frames.get(tf) or frames.setdefault(tf, _Frame(data.frame(tf), c))
        k = f.index(o.time)
        if k >= len(f.c):
            out.append(o)
            continue
        q = flags(f, k, int(o.direction), c)
        applies = bool(checks) and (when == "always" or (states is not None and states[i] in when))
        if applies and not all(q[name] for name in checks):
            continue
        out.append(dataclasses.replace(o, meta={**o.meta, "q": q}))
    return out
