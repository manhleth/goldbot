"""Thoát lệnh phá vỡ khi biến động lắng xuống (docs/knowledge/active-trading.md mục 3.2 — Lớp 11: "vào khi phá vỡ, đi theo
thị trường cho đến khi biến động lắng xuống"; đề xuất T8).

Với lệnh phá mẫu hình (kinds) trên khung mẫu hình: sau nến phá k, độ rộng Bollinger(period, width) thường giãn ra. Nến j
đầu tiên (j ≥ k + `min_bars`) có độ rộng < `ratio` × độ rộng lớn nhất từ k tới j → đóng lệnh lúc nến j đóng (exit_at).
Chỉ dùng nến tới j tại thời điểm j (quyết định tại mỗi nến không nhìn trước); SL gồng vẫn hoạt động như cũ.
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd

from playbook import indicators as ind
from playbook.common import MarketData
from playbook.orders import Order

KINDS = ("flag", "triangle_break", "channel_break", "neckline_break")


def apply_vol_exit(orders: list[Order], data: MarketData, cfg: dict) -> list[Order]:
    kinds = set(cfg.get("kinds") or KINDS)
    widths: dict[str, tuple[pd.Series, np.ndarray]] = {}
    out = []
    for o in orders:
        tf = o.meta.get("tf")
        if o.meta.get("kind") not in kinds or tf is None or o.meta.get("group"):
            out.append(o)
            continue
        if tf not in widths:
            df = data.frame(tf)
            lo, _, hi = ind.bollinger(df["close"], cfg.get("period", 20), cfg.get("width", 2.0))
            widths[tf] = (df["close_time"], (hi - lo).to_numpy(float))
        times, w = widths[tf]
        k = int(times.searchsorted(o.time, side="left"))
        if k >= len(w) or not np.isfinite(w[k]):
            out.append(o)
            continue
        peak = w[k]
        exit_at = None
        for j in range(k + 1, len(w)):
            if not np.isfinite(w[j]):
                continue
            peak = max(peak, w[j])
            if j >= k + cfg.get("min_bars", 3) and w[j] < cfg.get("ratio", 0.8) * peak:
                exit_at = times.iat[j]
                break
        if exit_at is None:
            out.append(o)
            continue
        if o.exit_at is not None:
            exit_at = min(exit_at, o.exit_at)
        out.append(dataclasses.replace(o, exit_at=exit_at, meta={**o.meta, "vol_exit": str(exit_at)}))
    return out
