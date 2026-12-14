"""Kênh giá / trendline theo thời gian (nhân quả) và giá phản ứng thế nào ở cạnh sau khi đường được vẽ.

Dùng chung cho nghiên cứu (`research/channel_quality.py`) và trang kiểm chứng trên web (`web/services/line_replay.py`).
- Kênh: mẫu hình hai cạnh của `playbook.patterns` (cùng tham số lớp vẽ), mỗi cặp cạnh tính một lần từ nến đầu tiên hợp lệ:
  đường biết ở nến đóng `last` chỉ dùng nến ≤ last; đo từ nến `last + 1`.
- Trendline: mỗi đường của `playbook.trendlines.build` (nối đáy = cạnh dưới, nối đỉnh = cạnh trên), tính từ nến sau nến
  đường xuất hiện.
- Chất lượng lúc vẽ (chỉ nến trước lúc vẽ): gọn = râu xuyên cạnh xa nhất từ điểm đầu ≤ `clean_atr` × ATR; phản ứng tốt =
  mọi đỉnh/đáy swing chạm cạnh (≤ dung sai) sau đó đi ngược ≥ `bounce_atr` × ATR trong `horizon` nến.
- Lần tới cạnh (≤ `fwd` nến, tới khi đường bị phá = đóng cửa vượt cạnh ≥ ngưỡng phá): râu chạm cạnh (≤ dung sai) sau khi
  đã có nến đóng cửa cách cạnh quá dung sai phía trong. GIỮ = trong `horizon` nến kế tiếp giá đi ngược ≥ `bounce_atr` ×
  ATR từ cạnh trước khi có nến đóng cửa vượt cạnh ≥ ngưỡng phá (cùng nến cả hai → PHÁ; nến chạm không tính bật).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from core.types import Direction
from playbook import indicators as ind
from playbook import patterns as P
from playbook.trendlines import LineRules, build

UPPER, LOWER = P.UPPER, P.LOWER


@dataclass(frozen=True)
class Rules:
    horizon: int        # số nến chờ giá bật sau khi chạm
    bounce_atr: float   # bật ≥ N × ATR từ cạnh = GIỮ
    fwd: int            # theo dõi tối đa N nến sau lúc vẽ
    clean_atr: float    # râu xuyên cạnh ≤ N × ATR = kênh gọn

    @classmethod
    def of(cls, cfg: dict) -> Rules:
        return cls(int(cfg["horizon"]), float(cfg["bounce_atr"]), int(cfg["fwd"]), float(cfg["clean_atr"]))


@dataclass(frozen=True)
class Edge:
    side: int      # UPPER: nối đỉnh (giá ở dưới) / LOWER: nối đáy (giá ở trên)
    i1: int
    p1: float
    i2: int
    p2: float
    touches: int

    def value(self, x):
        return self.p1 + (self.p2 - self.p1) / (self.i2 - self.i1) * (np.asarray(x, float) - self.i1)


@dataclass(frozen=True)
class Touch:
    index: int
    side: int
    price: float   # giá cạnh lúc chạm
    hold: bool


@dataclass
class LineEvent:
    kind: str                   # channel | trendline
    shape: str                  # channel / wedge / triangle | support / resistance
    found: int                  # nến đầu tiên đo (ngay sau nến đóng lúc vẽ)
    edges: tuple[Edge, ...]
    atr: float
    tol: float
    brk: float
    clean: bool
    reacted: bool
    touches: list[Touch] = field(default_factory=list)
    end: int = 0                # nến cuối cùng theo dõi
    broken: bool = False        # kết thúc vì đóng cửa phá cạnh

    @property
    def start(self) -> int:
        return min(e.i1 for e in self.edges)


@dataclass(frozen=True)
class Prices:
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    highs: list[int]   # swing high đã xác nhận
    lows: list[int]
    confirm: int

    @classmethod
    def of(cls, bars: P.Bars) -> Prices:
        return cls(bars.h, bars.l, bars.c, bars.highs, bars.lows, bars.confirm)


def _gap(px: Prices, e: Edge, idx, shift: float = 0.0) -> np.ndarray:
    """Khoảng giá vượt ra ngoài cạnh (> 0: râu xuyên cạnh)."""
    line = e.value(idx) + shift
    return px.h[idx] - line if e.side == UPPER else line - px.l[idx]


def _reacted(px: Prices, e: Edge, start: int, k: int, tol: float, a: float, rules: Rules) -> bool:
    pivots = px.highs if e.side == UPPER else px.lows
    prices = px.h if e.side == UPPER else px.l
    for i in (q for q in pivots if start <= q <= k - 1 - px.confirm):
        if abs(prices[i] - float(e.value(i))) > tol:
            continue
        seg = slice(i + 1, min(i + rules.horizon, k - 1) + 1)
        move = (float(e.value(i)) - px.l[seg].min()) if e.side == UPPER else (px.h[seg].max() - float(e.value(i)))
        if move < rules.bounce_atr * a:
            return False
    return True


def quality(px: Prices, edges: tuple[Edge, ...], k: int, tol: float, a: float, rules: Rules) -> tuple[bool, bool]:
    """(gọn, phản ứng tốt) của đường lúc vẽ, xét từ điểm đầu đường (kênh: điểm đầu sớm nhất) — chỉ dùng nến trước `k`."""
    start = min(e.i1 for e in edges)
    pierce = max(max(0.0, float(_gap(px, e, np.arange(start, k)).max())) for e in edges)
    return bool(pierce <= rules.clean_atr * a), all(_reacted(px, e, start, k, tol, a, rules) for e in edges)


def _hold(px: Prices, e: Edge, t: int, shift: float, brk: float, a: float, rules: Rules) -> bool:
    level = float(e.value(t)) + shift
    for s in range(t, min(len(px.c), t + rules.horizon + 1)):
        line = float(e.value(s)) + shift
        if (px.c[s] - line) * e.side > brk:
            return False
        if s > t and ((px.l[s] <= level - rules.bounce_atr * a) if e.side == UPPER
                      else (px.h[s] >= level + rules.bounce_atr * a)):
            return True
    return False


def forward(px: Prices, edges: tuple[Edge, ...], k: int, tol: float, brk: float, a: float, rules: Rules,
            shift: float = 0.0) -> tuple[list[Touch], int, bool]:
    """(lần tới cạnh, nến cuối theo dõi, có bị phá) của đường dời `shift` giá, từ nến `k`."""
    n = len(px.c)
    value = lambda e, x: float(e.value(x)) + shift  # noqa: E731
    armed = {e: (value(e, k - 1) - px.c[k - 1]) * e.side > tol for e in edges}
    out: list[Touch] = []
    t = k - 1
    for t in range(k, min(n, k + rules.fwd)):
        if len(edges) == 2 and value(edges[0], t) <= value(edges[1], t):
            return out, t - 1, False  # hai cạnh cắt nhau (nêm / tam giác hết)
        for e in edges:
            v = value(e, t)
            hit = px.h[t] >= v - tol if e.side == UPPER else px.l[t] <= v + tol
            if armed[e] and hit:
                out.append(Touch(t, e.side, v, _hold(px, e, t, shift, brk, a, rules)))
                armed[e] = False
            armed[e] = armed[e] or (v - px.c[t]) * e.side > tol
        if any((px.c[t] - value(e, t)) * e.side > brk for e in edges):
            return out, t, True
    return out, t, False


def channels(df: pd.DataFrame, p: dict, swing: int, shapes: set[str], first: int, rules: Rules,
             measure: bool = True) -> tuple[Prices, list[LineEvent]]:
    """Mọi kênh (mẫu hình hai cạnh dạng `shapes`) hợp lệ lần đầu tại nến ≥ `first` (đo từ nến sau)."""
    bars = P._bars(df, swing, p["atr"], p.get("anchor"))
    px = Prices.of(bars)
    picks = P._picks(p)
    seen: set[tuple] = set()
    out: list[LineEvent] = []
    for last in range(max(first, p["window_bars"]) - 1, len(df) - 1):
        a = bars.atr[last]
        if not np.isfinite(a):
            continue
        tol, brk, k = p["zone_atr"] * a, p["break_atr"] * a, last + 1
        for q in picks:
            up = P._edge(bars, UPPER, last, q, tol, brk, q["min_touches"])
            lo = P._edge(bars, LOWER, last, q, tol, brk, q["min_touches"]) if up is not None else None
            if lo is None:
                continue
            key = (up.i1, up.i2, lo.i1, lo.i2)
            if key in seen:
                continue
            start = min(up.i1, lo.i1)
            height, span = up.value(k) - lo.value(k), k - start
            if not (span >= q["min_bars"] and q["min_height_atr"] * a <= height <= q["max_height_atr"] * a):
                continue
            shape = P._shape(up, lo, span, height, q)
            if shape not in shapes:
                continue
            seen.add(key)
            edges = (Edge(UPPER, up.i1, up.p1, up.i2, up.p2, up.touches),
                     Edge(LOWER, lo.i1, lo.p1, lo.i2, lo.p2, lo.touches))
            ev = LineEvent("channel", shape, k, edges, float(a), tol, brk, *quality(px, edges, k, tol, a, rules))
            if measure:
                ev.touches, ev.end, ev.broken = forward(px, edges, k, tol, brk, a, rules)
            out.append(ev)
    return px, out


def trendlines(df: pd.DataFrame, swings: list[int], lrules: LineRules, break_atr: float, atr_period: int, first: int,
               rules: Rules) -> list[LineEvent]:
    """Mọi trendline (mỗi cỡ swing) xuất hiện tại nến ≥ `first` (đo từ nến sau); trùng điểm neo giữa các cỡ swing → một."""
    atr = ind.atr(df, atr_period).to_numpy(float)
    seen: set[tuple] = set()
    out: list[LineEvent] = []
    for swing in swings:
        series = build(df, swing, lrules, break_atr, atr_period)
        px = Prices.of(P._bars(df, swing, atr_period))
        for d, hist in (series.history or {}).items():
            side = LOWER if d == Direction.BUY else UPPER
            prev = None
            for k0, line in enumerate(hist):
                if line is None or line == prev:
                    prev = line
                    continue
                prev = line
                key = (side, line.i1, line.i2)
                if key in seen or k0 < first or k0 + 1 >= len(df) or not np.isfinite(atr[k0]):
                    continue
                seen.add(key)
                a = float(atr[k0])
                tol, brk, k = lrules.touch_tol_atr * a, break_atr * a, k0 + 1
                edges = (Edge(side, line.i1, float(line.p1), line.i2, float(line.p2), line.touches),)
                ev = LineEvent("trendline", "support" if side == LOWER else "resistance", k, edges, a, tol, brk,
                               *quality(px, edges, k, tol, a, rules))
                ev.touches, ev.end, ev.broken = forward(px, edges, k, tol, brk, a, rules)
                out.append(ev)
    out.sort(key=lambda e: e.found)
    return out
