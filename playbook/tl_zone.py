"""Sóng hồi ngắn: giá chạm vùng S/R mạnh W1/D1 rồi PHÁ TRENDLINE ngược chiều — quy tắc xác định, không nhìn trước.

1. Trendline đa tỉ lệ (playbook/tl_scales._breaks, cấu hình `lines`): đường nối đỉnh (kháng cự) bị nến khung `tf` đóng
   cửa vượt lên quá `break_atr` × ATR → BUY; đường nối đáy bị phá xuống → SELL. Đường dài ≥ `min_line_bars` nến.
2. Vùng: trong `touch_bars` nến tính tới nến phá, giá đã chạm vùng hỗ trợ (BUY: low ≤ cạnh trên) / kháng cự (SELL:
   high ≥ cạnh dưới) W1/D1 (playbook/sr_zones.build_book, cấu hình `zones`) đã biết tại nến chạm, và chưa đóng cửa
   xuyên cạnh xa quá `invalid_atr` × ATR.
3. Vào lệnh: market ở giá đóng nến phá. SL = đáy thấp nhất (BUY) / đỉnh cao nhất (SELL) từ lần chạm vùng đầu tiên tới
   nến phá ∓ `sl_buffer_atr` × ATR; bỏ nếu SL xa hơn `max_sl_atr` × ATR. Mỗi trendline vào tối đa một lệnh.
4. TP = `tp_r` × khoảng SL (giữ cả khi biến thể bỏ TP); `tp_r: null` = không TP, thoát theo biến thể (gồng đỉnh/đáy).
Khoá lệnh `<code>:tl_zone@<tf>:...`.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.orders import MARKET, Order
from playbook.sr_zones import ZoneBook, build_book
from playbook.tl_scales import _breaks
from playbook.trendlines import LineBreak

KIND = "tl_zone"


def _zone_touch(df: pd.DataFrame, book: ZoneBook, d: int, lo_i: int, k: int, atr: float,
                invalid_atr: float) -> tuple[int, tuple[float, float]] | None:
    """Nến đầu tiên trong [lo_i, k] chạm vùng hỗ trợ (d=1) / kháng cự (d=−1) mà chưa bị đóng cửa xuyên qua."""
    low, high, close = (df[c].to_numpy(float) for c in ("low", "high", "close"))
    for j in range(lo_i, k + 1):
        zones, _ = book.at(df["close_time"].iat[j])
        if not len(zones):
            continue
        near, far = (zones[:, 1], zones[:, 0]) if d == 1 else (zones[:, 0], zones[:, 1])
        reached = ((low[j] if d == 1 else high[j]) - near) * d <= 0
        held = (close[j:k + 1, None] - far[None, :]) * d >= -invalid_atr * atr
        hit = np.flatnonzero(reached & held.all(axis=0))
        if len(hit):
            z = hit[np.argmax(near[hit] * d)]   # vùng gần giá nhất
            return j, (float(zones[z, 0]), float(zones[z, 1]))
    return None


def _order(code: str, tf: str, df: pd.DataFrame, brk: LineBreak, d: int, sl: float, zone: tuple[float, float],
           touch: int, tp_r: float | None) -> Order:
    k, line = brk.index, brk.line
    t, close = df["close_time"].iat[k], float(df["close"].iat[k])
    direction = Direction(d)
    times = df["time"]
    what = "đỉnh" if d == 1 else "đáy"
    dist = float((close - sl) * d)
    return Order(
        f"{code}:{KIND}@{tf}:{t:%Y%m%d%H%M}:{direction.name}", t, direction, MARKET, sl_dist=dist,
        tp_dist=None if tp_r is None else tp_r * dist,
        reasons=(f"{KIND} {tf}: chạm vùng {'hỗ trợ' if d == 1 else 'kháng cự'} W1/D1 {zone[0]:.2f}–{zone[1]:.2f} "
                 f"({times.iat[touch]:%d/%m/%Y})",
                 f"phá trendline nối {line.touches} {what} ({k - line.i1} nến, từ {times.iat[line.i1]:%d/%m/%Y})"),
        meta={"tf": tf, "kind": KIND, "entry": close, "keep_tp": tp_r is not None, "zone": list(zone), "line": float(line.value(k)),
              "breakout_time": str(times.iat[k]),
              "edges": [[str(times.iat[line.i1]), float(line.p1), str(times.iat[line.i2]), float(line.p2)]]})


def _scan(df: pd.DataFrame, tf: str, book: ZoneBook, cfg: dict, code: str) -> list[Order]:
    atr = ind.atr(df, cfg["lines"]["atr"]).to_numpy(float)
    low, high = df["low"].to_numpy(float), df["high"].to_numpy(float)
    orders: list[Order] = []
    used: set[tuple[int, int]] = set()
    for brk in _breaks(df, cfg["lines"]):
        k, d = brk.index, -int(brk.side)        # đường nối đỉnh (side SELL) bị phá lên → BUY
        ident = (brk.line.i1, d)
        a = atr[k]
        if ident in used or not np.isfinite(a) or k - brk.line.i1 < cfg["min_line_bars"]:
            continue
        found = _zone_touch(df, book, d, max(0, k - cfg["touch_bars"] + 1), k, a, cfg["invalid_atr"])
        if found is None:
            continue
        touch, zone = found
        extreme = low[touch:k + 1].min() if d == 1 else high[touch:k + 1].max()
        sl = extreme - d * cfg["sl_buffer_atr"] * a
        if not 0 < (df["close"].iat[k] - sl) * d <= cfg["max_sl_atr"] * a:
            continue
        used.add(ident)
        orders.append(_order(code, tf, df, brk, d, sl, zone, touch, cfg.get("tp_r")))
    return orders


def tl_zone(data: MarketData, cfg: dict, code: str, since: pd.Timestamp | None = None) -> list[Order]:
    book = build_book(data, cfg["zones"])
    orders = [o for tf in cfg["timeframes"] for o in _scan(data.frame(tf), tf, book, cfg, code)]
    return sorted((o for o in orders if since is None or o.time >= since), key=lambda o: o.time)
