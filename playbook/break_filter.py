"""Lọc lệnh sóng phá vùng (nén `squeeze_break`, đi ngang `range_break`) theo nhận xét người dùng 2026-12-03:
"chưa phá hẳn" / "phá nhưng không có nến xác nhận", "vùng này sw nên không phá vỡ mạnh", "ngược xu hướng khung lớn".

Cấu hình `reversal.break_filter` (mỗi khóa tùy chọn, null = tắt), chỉ dùng nến đã đóng:
- `confirm_closes` N ≥ 2: N nến liên tiếp (nến phá + N-1 nến sau) trên khung tín hiệu đều đóng cửa vượt mép xa vùng.
  Lệnh dời sang nến xác nhận cuối: vào ở giá đóng nến đó, SL giữ nguyên mức giá (khoảng SL đổi theo giá vào).
  Nến sau đóng quay lại → bỏ (`unconfirmed`).
- `sideway {bars, max_frac}`: trong `bars` nến trước nến phá, tỉ lệ nến đóng cửa bên trong vùng ≥ `max_frac` → bỏ
  (`sideway`: giá đi ngang trong vùng, phá thường yếu).
- `trend {tf, fast, slow}`: EMA nhanh − EMA chậm khung `tf` (nến đóng trước lúc vào) phải cùng chiều lệnh → không thì
  bỏ (`against_trend`).
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd

from core.timeframes import TF_MINUTES
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.orders import Order

KINDS = ("squeeze_break", "range_break")
BLOCKS = ("unconfirmed", "sideway", "against_trend")  # lý do bị lọc (meta `blocked`)


def lookback(cfg: dict | None, tfs) -> pd.Timedelta:
    """Lùi mốc quét để lệnh phá trước mốc nhưng xác nhận sau mốc vẫn được báo (live quét tăng dần)."""
    n = (cfg or {}).get("confirm_closes") or 1
    return pd.Timedelta(minutes=3 * (n - 1) * max((TF_MINUTES[tf] for tf in tfs), default=0))


def _bar(df: pd.DataFrame, t: pd.Timestamp) -> int:
    return int(df["close_time"].searchsorted(t, side="right")) - 1


def _confirm(o: Order, df: pd.DataFrame, k: int, n: int) -> Order | None:
    d = int(o.direction)
    lo, hi = o.meta["reversal_zone"]
    far = hi if d > 0 else lo
    end = k + n - 1
    if end >= len(df):
        return None                                   # chưa đủ nến xác nhận (live: chờ chu kỳ sau)
    closes = df["close"].to_numpy(float)
    if not ((closes[k + 1:end + 1] - far) * d > 0).all():
        return dataclasses.replace(o, meta={**o.meta, "blocked": "unconfirmed"})
    entry = float(closes[end])
    shift = (entry - o.meta["entry"]) * d
    return dataclasses.replace(o, time=df["close_time"].iat[end], sl_dist=o.sl_dist + shift,
                               reasons=(*o.reasons, f"{n - 1} nến sau vẫn đóng ngoài vùng"),
                               meta={**o.meta, "entry": entry, "prev_close": float(closes[end - 1]),
                                     "confirm_time": str(df["time"].iat[end])})


def _sideway(o: Order, df: pd.DataFrame, k: int, cfg: dict) -> bool:
    lo, hi = o.meta["reversal_zone"]
    c = df["close"].to_numpy(float)[max(0, k - cfg["bars"]):k]
    return len(c) > 0 and float(np.mean((c >= lo) & (c <= hi))) >= cfg["max_frac"]


class _Trend:
    def __init__(self, data: MarketData, cfg: dict) -> None:
        self._df = data.frame(cfg["tf"])
        self._gap = (ind.ema(self._df["close"], cfg["fast"]) - ind.ema(self._df["close"], cfg["slow"])).to_numpy(float)

    def against(self, o: Order) -> bool:
        i = _bar(self._df, o.time)
        return i < 0 or not np.isfinite(self._gap[i]) or self._gap[i] * int(o.direction) <= 0


def filter_breaks(data: MarketData, orders: list[Order], cfg: dict | None) -> list[Order]:
    """Áp `break_filter` cho lệnh phá vùng; lệnh bị lọc giữ lại với meta `blocked` (nơi gọi quyết định bỏ hay hiện)."""
    if not cfg:
        return orders
    trend = _Trend(data, cfg["trend"]) if cfg.get("trend") else None
    out = []
    for o in orders:
        if o.meta.get("kind") not in KINDS or o.meta.get("blocked"):
            out.append(o)
            continue
        df = data.frame(o.meta["tf"])
        k = _bar(df, o.time)
        if cfg.get("sideway") and _sideway(o, df, k, cfg["sideway"]):
            out.append(dataclasses.replace(o, meta={**o.meta, "blocked": "sideway"}))
            continue
        if (cfg.get("confirm_closes") or 1) > 1:
            o = _confirm(o, df, k, cfg["confirm_closes"])
            if o is None:
                continue
        if trend is not None and not o.meta.get("blocked") and trend.against(o):
            o = dataclasses.replace(o, meta={**o.meta, "blocked": "against_trend"})
        out.append(o)
    return out
