"""Môi trường thị trường D1 (docs/knowledge/active-trading.md mục 3.1 và 7, Lớp 10 "Hoàn cảnh thị trường").

Trạng thái theo ADX(`adx`) của nến `tf` (D1) ĐÃ ĐÓNG gần nhất trước thời điểm lệnh (merge_asof theo close_time):
- trend: ADX ≥ `trend` (tài liệu Lớp 10: > 25 là có xu hướng);
- range: ADX < `range` (Lớp 5: < 20 là xu hướng yếu / đi ngang);
- transition: ở giữa (hoặc chưa đủ dữ liệu).
Kiểm tra phụ (chỉ ghi lại để thống kê): SMA 7/20/65 xòe đúng thứ tự (`fan`: +1 tăng / −1 giảm / 0) và vị trí giá đóng cửa
so với 2 dải Bollinger 20 (`dbb`: +1 vùng mua ≥ +1SD, −1 vùng bán ≤ −1SD, 0 "vùng không chơi").

Cấu hình `environment` (mọi mục tuỳ chọn):
  tf: D1, adx: 14, trend: 25, range: 20
  risk: {trend: 1.0, transition: 1.0, range: 0.5}   # hệ số rủi ro tiền theo trạng thái (Order.risk_scale)
  groups: [main]                                     # nhóm lệnh được áp hệ số (main = lệnh không có meta group)
  block: [range]                                     # bỏ lệnh của `groups` trong các trạng thái này
Mọi lệnh được ghi meta["env"] = {state, adx, fan, dbb}.
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd

from playbook import indicators as ind
from playbook.common import MarketData
from playbook.orders import Order
from structure.indicators import adx

DEFAULTS = {"tf": "D1", "adx": 14, "trend": 25.0, "range": 20.0}


def env_frame(data: MarketData, cfg: dict | None = None) -> pd.DataFrame:
    """close_time, adx, state, fan, dbb trên từng nến D1 (giá trị dùng được từ lúc nến đó đóng)."""
    c = {**DEFAULTS, **(cfg or {})}
    df = data.frame(c["tf"])
    value = adx(df, c["adx"]).to_numpy(float)
    state = np.where(value >= c["trend"], "trend", np.where(value < c["range"], "range", "transition"))
    state = np.where(np.isfinite(value), state, "transition")
    close = df["close"]
    s7, s20, s65 = (close.rolling(n).mean() for n in (7, 20, 65))
    spread = (s7 - s65).abs()
    widening = spread > spread.shift(5)
    fan = np.where((s7 > s20) & (s20 > s65) & widening, 1, np.where((s7 < s20) & (s20 < s65) & widening, -1, 0))
    lo1, mid, hi1 = ind.bollinger(close, 20, 1.0)
    dbb = np.where(close >= hi1, 1, np.where(close <= lo1, -1, 0))
    return pd.DataFrame({"close_time": df["close_time"], "adx": value, "state": state, "fan": fan, "dbb": dbb})


def lookup(frame: pd.DataFrame, times: list[pd.Timestamp]) -> pd.DataFrame:
    return pd.merge_asof(pd.DataFrame({"close_time": times}), frame, on="close_time", direction="backward")


def state_at(frame: pd.DataFrame, t: pd.Timestamp) -> str:
    i = int(frame["close_time"].searchsorted(t, side="right")) - 1
    return str(frame["state"].iat[i]) if i >= 0 else "transition"


def _group(o: Order) -> str:
    return o.meta.get("group") or "main"


def apply_environment(orders: list[Order], data: MarketData, cfg: dict, frame: pd.DataFrame | None = None
                      ) -> list[Order]:
    """Ghi meta["env"] cho mọi lệnh; nhân rủi ro / bỏ lệnh theo trạng thái cho các nhóm trong `groups`."""
    if not orders:
        return orders
    frame = env_frame(data, cfg) if frame is None else frame
    at = lookup(frame, [o.time for o in orders])
    risk = cfg.get("risk") or {}
    groups = set(cfg.get("groups") or ["main"])
    block = set(cfg.get("block") or [])
    out = []
    for o, row in zip(orders, at.to_dict("records")):
        state = row["state"] if isinstance(row["state"], str) else "transition"
        value = row["adx"]
        env = {"state": state, "adx": None if pd.isna(value) else round(float(value), 1),
               "fan": int(row["fan"]) if pd.notna(row["fan"]) else 0, "dbb": int(row["dbb"]) if pd.notna(row["dbb"]) else 0}
        applies = _group(o) in groups
        if applies and state in block:
            continue
        scale = float(risk.get(state, 1.0)) if applies and risk else 1.0
        changes: dict = {"meta": {**o.meta, "env": env}}
        if scale != 1.0:
            changes["risk_scale"] = o.risk_scale * scale
            changes["reasons"] = (*o.reasons, f"môi trường D1 {state} (ADX {env['adx']}): rủi ro × {scale:g}")
        out.append(dataclasses.replace(o, **changes))
    return out
