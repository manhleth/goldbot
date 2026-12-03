"""Mẫu hình đảo chiều kinh điển (docs/knowledge/lucytraining.md, post 28): hai đỉnh / hai đáy, vai-đầu-vai (thuận/ngược).
Quy tắc xác định, không nhìn trước: tại nến k chỉ dùng swing đã xác nhận tới nến k-1; nến k đóng cửa phá neckline.

Hai đỉnh (SELL; hai đáy ngược lại):
- hai swing high a < b trong `window_bars` nến, cách nhau ≥ `dt_min_gap` nến, chênh nhau ≤ `dt_tol_atr` × ATR, mọi nến
  giữa hai đỉnh thấp hơn đỉnh thấp hơn (đúng là hai đỉnh nổi bật);
- neckline = đáy thấp nhất giữa hai đỉnh (đường ngang); chiều cao = đỉnh cao hơn − neckline, trong
  [`min_height_atr`, `max_height_atr`] × ATR;
- từ đỉnh b tới nến k-1 chưa có nến đóng cửa dưới neckline và chưa có râu vượt đỉnh quá `dt_tol_atr` × ATR;
- nến k đóng cửa dưới neckline quá `break_atr` × ATR, trong vòng `max_break_bars` nến sau đỉnh b.
Vai-đầu-vai (SELL): ba swing high liên tiếp vai trái < đầu > vai phải, đầu cao hơn vai cao hơn ≥ `hs_head_atr` × ATR,
hai vai chênh ≤ `hs_shoulder_atr` × ATR; neckline nối đáy thấp nhất giữa vai trái–đầu và giữa đầu–vai phải; chưa có
nến đóng cửa xuyên neckline từ đáy thứ nhất; nến k đóng cửa xuyên neckline quá `break_atr` × ATR trong `max_break_bars`.
SL (ở playbook/patterns.patterns): ngoài đỉnh cao nhất / đáy thấp nhất của mô hình (`extreme`). Mục tiêu = chiều cao.
"""
from __future__ import annotations

import numpy as np

from core.types import Direction
from playbook.patterns import Bars, Edge, Signal, _recent

B, S = Direction.BUY, Direction.SELL


def _sides(bars: Bars):
    """(chiều lệnh, swing đỉnh mô hình, giá đỉnh, giá đáy) — hai đỉnh/vai-đầu-vai → SELL; bản ngược → BUY."""
    yield S, bars.highs, bars.h, bars.l
    yield B, bars.lows, bars.l, bars.h


def _double(bars: Bars, k: int, p: dict, a_tr: float, brk: float) -> list[Signal]:
    out = []
    c = bars.c[k]
    for d, pivots, top, bottom in _sides(bars):
        up = -int(d)  # +1: đỉnh nằm phía trên (SELL)
        pts = _recent(pivots, k - 1, bars.confirm, p["window_bars"], p["max_pivots"])
        for j in range(len(pts) - 1, 0, -1):
            b = pts[j]
            if k - b > p["max_break_bars"]:
                break
            for a in pts[:j]:
                if b - a < p["dt_min_gap"] or abs(top[a] - top[b]) > p["dt_tol_atr"] * a_tr:
                    continue
                peak = max(top[a] * up, top[b] * up) * up      # đỉnh cao hơn (SELL) / đáy thấp hơn (BUY)
                weaker = min(top[a] * up, top[b] * up) * up
                between = slice(a + 1, b)
                if ((top[between] - weaker) * up >= 0).any():
                    continue                                   # có đỉnh khác cao hơn ở giữa → không phải hai đỉnh
                neck = float(bottom[between].min() if up > 0 else bottom[between].max())
                height = (peak - neck) * up
                if not p["min_height_atr"] * a_tr <= height <= p["max_height_atr"] * a_tr:
                    continue
                after = slice(b + 1, k)
                if ((bars.c[after] - neck) * up < 0).any() or ((top[after] - peak) * up > p["dt_tol_atr"] * a_tr).any():
                    continue                                   # đã phá trước đó hoặc giá vượt đỉnh: mô hình hỏng
                if (neck - c) * up > brk:
                    kind = "double_top" if d == S else "double_bottom"
                    edge = Edge(a, float(neck), b, float(neck), 2)
                    out.append(Signal(k, d, kind, neck, neck - up * height,
                                      f"{kind} {b - a} nến, cao {height:.2f}", (edge,), extreme=float(peak)))
    return out


def _head_shoulders(bars: Bars, k: int, p: dict, a_tr: float, brk: float) -> list[Signal]:
    out = []
    c = bars.c[k]
    for d, pivots, top, bottom in _sides(bars):
        up = -int(d)
        pts = _recent(pivots, k - 1, bars.confirm, p["window_bars"], p["max_pivots"])
        for j in range(len(pts) - 1, 1, -1):
            ls, hd, rs = pts[j - 2], pts[j - 1], pts[j]
            if k - rs > p["max_break_bars"]:
                break
            shoulder = max(top[ls] * up, top[rs] * up) * up
            if (top[hd] - shoulder) * up < p["hs_head_atr"] * a_tr or abs(top[ls] - top[rs]) > p["hs_shoulder_atr"] * a_tr:
                continue
            pick = np.argmin if up > 0 else np.argmax
            t1 = ls + 1 + int(pick(bottom[ls + 1:hd]))
            t2 = hd + 1 + int(pick(bottom[hd + 1:rs]))
            neck = Edge(t1, float(bottom[t1]), t2, float(bottom[t2]), 2)
            seg = np.arange(t1, k)
            if ((bars.c[seg] - (neck.p1 + neck.slope * (seg - t1))) * up < 0).any():
                continue                                       # neckline đã bị đóng cửa xuyên trước nến k
            v = neck.value(k)
            height = (top[hd] - neck.value(hd)) * up
            if not p["min_height_atr"] * a_tr <= height <= p["max_height_atr"] * a_tr:
                continue
            if (v - c) * up > brk:
                kind = "head_shoulders" if d == S else "inv_head_shoulders"
                out.append(Signal(k, d, kind, float(v), float(v - up * height),
                                  f"{kind}: vai {top[ls]:.2f}/{top[rs]:.2f}, đầu {top[hd]:.2f}", (neck,),
                                  extreme=float(top[hd])))
    return out


def scan(bars: Bars, p: dict, start: int = 1) -> list[Signal]:
    """Tín hiệu hai đỉnh/đáy và vai-đầu-vai từ nến `start`; mỗi mô hình chỉ báo một lần (lần phá đầu tiên)."""
    out: list[Signal] = []
    seen: set[tuple] = set()
    kinds = set(p["reversals"])
    for k in range(max(1, start), len(bars.c)):
        a_tr = bars.atr[k - 1]
        if not np.isfinite(a_tr):
            continue
        brk = p["break_atr"] * a_tr
        found = (_double(bars, k, p, a_tr, brk) if kinds & {"double_top", "double_bottom"} else []) + \
                (_head_shoulders(bars, k, p, a_tr, brk) if kinds & {"head_shoulders", "inv_head_shoulders"} else [])
        for sig in found:
            key = (sig.kind, sig.edges[0].i1, sig.edges[0].i2)
            if sig.kind in kinds and key not in seen:
                seen.add(key)
                out.append(sig)
    return out
