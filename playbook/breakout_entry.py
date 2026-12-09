"""Vào lệnh phá vỡ kiểu "vượt đỉnh mới sau nhịp hồi" (docs/knowledge/active-trading.md mục 3.2, Lớp 11 — hình EURUSD D1:
gãy trendline, nhịp lên đầu tiên tạo đỉnh, giá hồi, MUA khi vượt đỉnh đó). Đề xuất T5.

Thay lệnh market ở nến phá của mẫu hình (kinds) bằng lệnh STOP đặt sau nhịp hồi, trên khung mẫu hình (BUY; SELL đối xứng):
- Sau nến phá k, theo dõi đỉnh cao nhất từ k (đỉnh sau phá). Nến j (k < j ≤ k + `max_bars`) có đáy thấp hơn đỉnh đó ít nhất
  `pullback_atr` × ATR → có nhịp hồi: đặt lệnh BUY STOP tại đỉnh sau phá + `buffer_atr` × ATR từ lúc nến j đóng, hết hạn ở
  nến k + `max_bars`. SL giữ mốc vô hiệu của lệnh gốc (cạnh − 1 ATR).
- Đóng cửa dưới SL gốc trước khi có nhịp hồi → bỏ (cú phá đã hỏng). Không có nhịp hồi trong `max_bars` nến → không vào
  (chấp nhận lỡ nhịp chạy thẳng, như tài liệu nói).
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd

from playbook import indicators as ind
from playbook.common import MarketData
from playbook.orders import STOP, Order

KINDS = ("flag", "triangle_break", "channel_break", "neckline_break")


def apply_new_high(orders: list[Order], data: MarketData, cfg: dict) -> list[Order]:
    kinds = set(cfg.get("kinds") or KINDS)
    frames: dict[str, tuple] = {}
    out = []
    for o in orders:
        tf = o.meta.get("tf")
        if o.meta.get("kind") not in kinds or tf is None or o.meta.get("group") or o.sl_dist is None:
            out.append(o)
            continue
        if tf not in frames:
            df = data.frame(tf)
            frames[tf] = (df, df["high"].to_numpy(float), df["low"].to_numpy(float), df["close"].to_numpy(float),
                          ind.atr(df, cfg.get("atr", 14)).to_numpy(float))
        df, h, l, c, atr = frames[tf]
        k = int(df["close_time"].searchsorted(o.time, side="left"))
        if k >= len(df) or not np.isfinite(atr[k]):
            continue
        d = int(o.direction)
        sl = c[k] - d * o.sl_dist
        a = atr[k]
        peak = h[k] if d == 1 else l[k]
        last = min(k + cfg["max_bars"], len(df) - 1)
        placed = None
        for j in range(k + 1, last + 1):
            if (c[j] - sl) * d <= 0:
                break  # đóng cửa qua SL gốc: cú phá hỏng
            far = l[j] if d == 1 else h[j]
            if (peak - far) * d >= cfg["pullback_atr"] * a:
                placed = j
                break
            peak = max(peak, h[j]) if d == 1 else min(peak, l[j])
        if placed is None or placed >= last:
            continue
        price = peak + d * cfg["buffer_atr"] * a
        t = df["close_time"].iat[placed]
        expiry = df["close_time"].iat[last]
        out.append(dataclasses.replace(
            o, time=t, kind=STOP, price=float(price), sl=float(sl), sl_dist=None, expiry=expiry,
            reasons=(*o.reasons, f"vào khi vượt đỉnh sau phá {price:.2f} (nhịp hồi ≥ {cfg['pullback_atr']:g} ATR)"),
            meta={**o.meta, "entry_mode": "new_high", "entry": float(price)}))
    return sorted(out, key=lambda x: x.time)
