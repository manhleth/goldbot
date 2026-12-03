"""Phá vùng đi ngang tại kháng cự / hỗ trợ (người dùng 2026-12-03, lệnh 2019: "sw kháng cự" — giá đi ngang dưới vùng
1339–1348 nhiều tháng rồi phá lên, SL ngắn, TP rất xa).

Quy tắc xác định trên khung `tf` (mặc định D1), tại nến k chỉ dùng nến đã đóng:
- Vùng S/R W1/D1 (build_book; `range.zones` nếu có, không thì vùng của lệnh đảo chiều; tại nến k-1) phía trên giá (BUY; SELL đối xứng với vùng phía dưới).
- Trong `min_bars`…`lookback` nến trước k: chưa nến nào đóng cửa trên mép trên vùng; có ≥ `min_tests` đỉnh swing chạm
  vùng (high ≥ mép dưới − `touch_tol_atr` × ATR) — giá bị chặn nhiều lần (đi ngang dưới kháng cự); hộp đi ngang
  (mép trên vùng − đáy thấp nhất từ lần chạm đầu) ≤ `max_height_atr` × ATR.
- Phá: nến k đóng cửa trên mép trên vùng quá `break_atr` × ATR (nến trước chưa). Vào ở giá đóng; meta `line` = mép dưới
  vùng (SL `broken` đặt dưới vùng vừa phá), `extreme` = đáy hộp, mục tiêu = mép trên + chiều cao hộp.
"""
from __future__ import annotations

import numpy as np

from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.orders import MARKET, Order
from playbook.sr_zones import ZoneBook

KIND = "range_break"


def range_orders(data: MarketData, rc: dict, code: str, book: ZoneBook, since=None) -> list[Order]:
    cfg = rc["range"]
    tf = cfg.get("tf", "D1")
    df = data.frame(tf)
    h, l, c = (df[x].to_numpy(float) for x in ("high", "low", "close"))
    atr = ind.atr(df, cfg.get("atr", 14)).to_numpy(float)
    is_high, is_low = ind.fractal_swings(df, cfg["swing"], cfg["swing"])
    start = int(df["close_time"].searchsorted(since, side="right")) if since is not None else cfg["lookback"]
    times, out, seen = df["time"], [], set()
    for k in range(max(start, cfg["lookback"]), len(df)):
        a = atr[k - 1]
        if not np.isfinite(a):
            continue
        zones = book.at(df["close_time"].iat[k - 1])[0]
        tol, brk = cfg["touch_tol_atr"] * a, cfg["break_atr"] * a
        lo_k, known = k - cfg["lookback"], k - 1 - cfg["swing"]
        for d in (1, -1):
            for lo_z, hi_z in zones:
                near, far = (lo_z, hi_z) if d > 0 else (hi_z, lo_z)
                if not ((c[k] - far) * d > brk and (c[k - 1] - far) * d <= brk):
                    continue
                pivots = np.flatnonzero((is_high if d > 0 else is_low)[lo_k:known + 1]) + lo_k
                top = h if d > 0 else l
                tests = pivots[(top[pivots] - (near - d * tol)) * d >= 0]
                if len(tests) < cfg["min_tests"] or k - tests[0] < cfg["min_bars"]:
                    continue
                seg = np.arange(tests[0], k)
                if ((c[seg] - far) * d > 0).any():
                    continue                                # đã đóng cửa vượt vùng trước đó: không còn đi ngang
                bottom = float(l[seg].min() if d > 0 else h[seg].max())
                height = (far - bottom) * d
                if height <= 0 or height > cfg["max_height_atr"] * a:
                    continue
                t = df["close_time"].iat[k]
                key = (d, k)  # một tín hiệu mỗi nến mỗi chiều (vùng sát nhau cùng bị phá)
                if key in seen:
                    continue
                seen.add(key)
                close = float(c[k])
                out.append(Order(
                    f"{code}:{KIND}@{tf}:{t:%Y%m%d%H%M}:{Direction(d).name}", t, Direction(d), MARKET,
                    sl_dist=float(abs(close - bottom)),
                    reasons=(f"{KIND} {tf}", f"đi ngang {k - tests[0]} nến, chạm vùng {lo_z:.2f}–{hi_z:.2f} "
                             f"{len(tests)} lần rồi đóng cửa vượt vùng"),
                    meta={"tf": tf, "kind": KIND, "entry": close, "line": float(near), "extreme": bottom,
                          "target": float(far + d * height), "prev_close": float(c[k - 1]),
                          "breakout_time": str(times.iat[k]), "reversal_zone": [float(lo_z), float(hi_z)],
                          "choch": [], "edges": [[str(times.iat[int(tests[0])]), float(far), str(times.iat[k]),
                                                  float(far)]]}))
    return out
