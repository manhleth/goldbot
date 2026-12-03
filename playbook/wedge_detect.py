"""Dò nêm hai cạnh CÙNG khoảng thời gian (người dùng 2026-12-03: "2 trendline của nêm cần có chiều ngang không quá chênh
lệch"; bot cũ chọn từng cạnh riêng nên cạnh trên hay neo vào đỉnh cũ hơn nhiều).

Nêm giảm (BUY khi phá lên; nêm tăng → SELL đối xứng) tại nến k, chỉ dùng swing đã xác nhận trước k:
1. Điểm bắt đầu: đáy swing l1 trong `window_bars` nến; đỉnh h1 = đỉnh swing đầu tiên sau (hoặc trước) l1 trong
   `max_start_gap` × độ dài nêm.
2. Cạnh trên nối h1 với một đỉnh swing sau đó sao cho mọi đỉnh swing nằm dưới cạnh (± `touch_tol_atr` × ATR); cạnh dưới
   nối l1 với một đáy swing sau đó sao cho mọi đáy nằm trên cạnh; chọn đường nhiều điểm chạm nhất (bằng nhau → mới nhất).
3. Hai cạnh cùng dốc xuống, mỗi cạnh ≥ `min_touches_each` chạm; điểm chạm cuối hai cạnh lệch ≤ `max_end_gap` × độ dài;
   độ dài hai cạnh (chạm đầu → chạm cuối) tỉ lệ ≥ `min_len_ratio`; độ rộng tại k ≤ (1 − `min_converge`) × lúc đầu;
   nêm dài ≥ `min_bars` nến; không nến nào đóng cửa ngoài hai cạnh trước k.
4. Phá: nến k đóng cửa trên cạnh trên quá `break_atr` × ATR (nến trước chưa). Vào ở giá đóng; SL ngoài đáy thấp nhất
   của nêm `sl_extreme_atr` × ATR; mục tiêu = giá bắt đầu cạnh trên (đầu nêm).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.orders import MARKET, Order

KIND = "wedge_break"


@dataclass(frozen=True)
class Edge:
    i1: int
    p1: float
    i2: int
    p2: float
    touches: int
    last: int        # vị trí điểm chạm cuối

    def value(self, i):
        return self.p1 + (self.p2 - self.p1) * (np.asarray(i, float) - self.i1) / (self.i2 - self.i1)


def _edge(price: np.ndarray, pivots: np.ndarray, start: int, side: int, tol: float) -> Edge | None:
    """Đường từ pivot `start` ôm mọi pivot sau đó (side +1: cạnh trên — pivot không vượt lên; −1: cạnh dưới)."""
    later = pivots[pivots > start]
    best = None
    for end in later:
        e = Edge(int(start), float(price[start]), int(end), float(price[end]), 0, int(end))
        pts = pivots[pivots >= start]
        gap = (price[pts] - e.value(pts)) * side          # > tol: pivot nằm ngoài cạnh
        if (gap > tol).any():
            continue
        on = pts[np.abs(gap) <= tol]
        cand = Edge(e.i1, e.p1, e.i2, e.p2, len(on), int(on.max()))
        if best is None or cand.touches >= best.touches:
            best = cand
    return best


def _scan(df: pd.DataFrame, cfg: dict, swing: int, atr_period: int, start_k: int) -> list[tuple]:
    """(k, chiều, cạnh trên, cạnh dưới, cực trị) của mỗi lần phá nêm."""
    h, l, c = (df[x].to_numpy(float) for x in ("high", "low", "close"))
    atr = ind.atr(df, atr_period).to_numpy(float)
    is_high, is_low = ind.fractal_swings(df, swing, swing)
    highs_all, lows_all = np.flatnonzero(is_high), np.flatnonzero(is_low)
    out, seen = [], set()
    for k in range(max(start_k, cfg["window_bars"]), len(df)):
        a = atr[k - 1]
        if not np.isfinite(a):
            continue
        tol, lo_k = cfg["touch_tol_atr"] * a, k - cfg["window_bars"]
        known = k - 1 - swing                               # pivot ≤ known đã xác nhận trước nến k
        highs = highs_all[(highs_all >= lo_k) & (highs_all <= known)]
        lows = lows_all[(lows_all >= lo_k) & (lows_all <= known)]
        if len(highs) < 2 or len(lows) < 2:
            continue
        for d in (1, -1):                                   # 1: nêm giảm → BUY; −1: nêm tăng → SELL
            anchors, partners = (lows, highs) if d > 0 else (highs, lows)
            for s in anchors[:-1]:
                if k - s < cfg["min_bars"]:
                    continue
                near = partners[np.abs(partners - s) <= cfg["max_start_gap"] * (k - s)]
                if not len(near):
                    continue
                p0 = int(near[0])
                up = _edge(h, highs, p0 if d > 0 else s, 1, tol)
                dn = _edge(l, lows, s if d > 0 else p0, -1, tol)
                if up is None or dn is None or min(up.touches, dn.touches) < cfg["min_touches_each"]:
                    continue
                slope_u, slope_d = up.p2 - up.p1, dn.p2 - dn.p1
                if not (slope_u * d < 0 and slope_d * d < 0):
                    continue                                # nêm giảm: cả hai cạnh dốc xuống (nêm tăng: lên)
                first = min(up.i1, dn.i1)
                span = k - first
                if abs(up.last - dn.last) > cfg["max_end_gap"] * span:
                    continue
                lu, ld = up.last - up.i1, dn.last - dn.i1
                if min(lu, ld) <= 0 or min(lu, ld) / max(lu, ld) < cfg["min_len_ratio"]:
                    continue
                w0, w1 = float(up.value(first) - dn.value(first)), float(up.value(k) - dn.value(k))
                if w0 <= 0 or w1 <= 0 or 1 - w1 / w0 < cfg["min_converge"]:
                    continue
                idx = np.arange(first + 1, k)
                if ((c[idx] > up.value(idx)) | (c[idx] < dn.value(idx))).any():
                    continue
                edge = up if d > 0 else dn
                brk = cfg["break_atr"] * a
                if not ((c[k] - edge.value(k)) * d > brk and (c[k - 1] - edge.value(k - 1)) * d <= brk):
                    continue
                key = (d, up.i1, dn.i1)
                if key in seen:
                    continue
                seen.add(key)
                extreme = float(l[first:k + 1].min() if d > 0 else h[first:k + 1].max())
                out.append((k, d, up, dn, extreme))
                break                                       # một nêm mỗi chiều mỗi nến
    return out


def wedge_orders(data: MarketData, rc: dict, code: str, since=None) -> list[Order]:
    cfg, pc = rc["wedge_detect"], rc["patterns"]
    out = []
    for tf in cfg.get("timeframes", pc["timeframes"]):
        df = data.frame(tf)
        swing = cfg.get("swing") or pc["swing"]
        swing = swing[tf] if isinstance(swing, dict) else swing
        start = int(df["close_time"].searchsorted(since, side="right")) if since is not None else 1
        atr = ind.atr(df, pc["atr"]).to_numpy(float)
        times = df["time"]
        for k, d, up, dn, extreme in _scan(df, cfg, swing, pc["atr"], start):
            close = float(df["close"].iat[k])
            sl = extreme - d * cfg["sl_extreme_atr"] * atr[k]
            edge = up if d > 0 else dn
            t = df["close_time"].iat[k]
            edges = [[str(times.iat[e.i1]), e.p1, str(times.iat[e.i2]), e.p2] for e in (up, dn)]
            out.append(Order(
                f"{code}:{KIND}@{tf}:{t:%Y%m%d%H%M}:{Direction(d).name}", t, Direction(d), MARKET,
                sl_dist=float(abs(close - sl)),
                reasons=(f"{KIND} {tf}", f"nêm {'giảm' if d > 0 else 'tăng'}: cạnh trên {up.touches} chạm, cạnh dưới "
                         f"{dn.touches} chạm, hai cạnh cùng khoảng thời gian"),
                meta={"tf": tf, "kind": KIND, "edges": edges, "line": float(edge.value(k)), "entry": close,
                      "prev_close": float(df["close"].iat[k - 1]), "target": float(up.p1 if d > 0 else dn.p1),
                      "breakout_time": str(times.iat[k]), "extreme": extreme}))
    return out
