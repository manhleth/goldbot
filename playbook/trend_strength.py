"""Lọc "xu hướng rõ ràng" ở khung lớn (mặc định D1): chỉ giữ lệnh khi nến khung lớn ĐÃ ĐÓNG gần nhất cho thấy xu hướng mạnh.

Cấu hình `trend_strength` (mỗi điều kiện null = tắt, bật nhiều thì phải thỏa tất cả):
- `adx: {period, min}`: ADX ≥ min (ADX không có chiều, chỉ đo độ mạnh);
- `ema_slope: {period, bars, min_atr, atr}`: EMA(period) đi CÙNG CHIỀU lệnh ít nhất `min_atr` × ATR trong `bars` nến.
Dùng merge_asof theo close_time ≤ thời điểm lệnh → không nhìn trước.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from playbook import indicators as ind
from playbook.common import MarketData
from playbook.orders import Order
from structure.indicators import adx


def strength_frame(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    out = pd.DataFrame({"close_time": df["close_time"]})
    if cfg.get("adx"):
        out["adx"] = adx(df, cfg["adx"]["period"]).to_numpy()
    if cfg.get("ema_slope"):
        es = cfg["ema_slope"]
        ema = ind.ema(df["close"], es["period"])
        out["slope"] = ((ema - ema.shift(es["bars"])) / ind.atr(df, es.get("atr", 14))).to_numpy()
    return out


def passes(row: pd.Series, direction: int, cfg: dict) -> bool:
    if cfg.get("adx") and not (np.isfinite(row["adx"]) and row["adx"] >= cfg["adx"]["min"]):
        return False
    if cfg.get("ema_slope") and not (np.isfinite(row["slope"]) and row["slope"] * direction >= cfg["ema_slope"]["min_atr"]):
        return False
    return True


def apply_trend_strength(orders: list[Order], data: MarketData, cfg: dict) -> list[Order]:
    if not orders:
        return orders
    frame = strength_frame(data.frame(cfg.get("tf", "D1")), cfg)
    times = pd.DataFrame({"close_time": [o.time for o in orders]})
    at = pd.merge_asof(times, frame, on="close_time", direction="backward")
    # to_dict giữ kiểu từng cột (iterrows ép cả dòng về datetime → ADX rỗng thành NaT khi lệnh có trước nến D1 đầu tiên)
    return [o for o, row in zip(orders, at.to_dict("records")) if passes(row, int(o.direction), cfg)]
