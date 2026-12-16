"""Nhận diện mẫu hình trendline dạng vùng (docs/knowledge/chart-patterns.md) trên một hay nhiều khung.

Tại nến k, mẫu hình dựng từ dữ liệu tới nến k-1 (swing đã xác nhận, nến đã đóng); nến k quyết định tín hiệu:
- phá cạnh (đóng cửa vượt cạnh quá `break_atr` × ATR): flag (cùng chiều cán cờ) / channel_break / triangle_break /
  broadening_break; cạnh đơn ≥ `neck_touches` chạm bị thủng: neckline_break.
- bật cạnh kênh song song: channel_bounce (chạm vùng cạnh, đóng cửa quay vào, nến cùng màu).
- `edge_bounce` (bật `edge_bounce: true`): như channel_bounce nhưng cho mọi mẫu hình hai cạnh (kênh, tam giác, loe);
  mục tiêu = cạnh đối diện (chốt `bounce_tp1.fraction` ở đó nếu cấu hình), phần còn lại gồng theo biến thể.
Chọn cạnh (`edge_pick`): newest = đường có điểm neo thứ hai mới nhất (mặc định); touches = nhiều điểm chạm nhất
(hoà thì dài hơn); longest = dài nhất (hoà thì nhiều chạm hơn). Râu swing được vượt cạnh tới `pierce_atr` × ATR
(mặc định = `zone_atr`) — trendline có thể cắt qua râu; nến đóng cửa vượt cạnh thì đường vẫn bị loại.
`channel_break: against_slope` (tuỳ chọn): chỉ nhận phá kênh ngược chiều dốc của kênh (kênh giảm phá lên, kênh tăng
phá xuống); phá cùng chiều dốc thường là cú tăng tốc cuối nhịp, dễ bị quét ngược.
`edge_pick` dạng danh sách (vd [{pick: touches, pierce_atr: 1.0}, newest]): quét theo từng cách rồi gộp; cùng nến
cùng chiều thì giữ tín hiệu của cách đứng trước.
`anchor` (tuỳ chọn, playbook.indicators.anchor_candles): nến râu dài / thân quá bé không làm điểm neo của cạnh, râu của
chúng không làm hỏng cạnh (vẫn đếm điểm chạm nếu sát cạnh). `neck_anchor`: lọc như vậy chỉ cho neckline (cạnh đơn),
cạnh mẫu hình hai cạnh giữ theo `anchor`.
"""
from __future__ import annotations

import dataclasses
from bisect import bisect_left, bisect_right
from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.orders import MARKET, Order, Signals

B, S = Direction.BUY, Direction.SELL
UPPER, LOWER = 1, -1  # cạnh trên nối đỉnh, cạnh dưới nối đáy
# mẫu hình đảo chiều: SL luôn ngoài đỉnh cao nhất / đáy thấp nhất của mô hình (bảng mô hình kinh điển)
EXTREME_SL = {"double_top", "double_bottom", "head_shoulders", "inv_head_shoulders", "wedge_break"}


@dataclass(frozen=True, slots=True)
class Edge:
    i1: int
    p1: float
    i2: int
    p2: float
    touches: int

    @property
    def slope(self) -> float:
        return (self.p2 - self.p1) / (self.i2 - self.i1)

    def value(self, x: float) -> float:
        return self.p1 + self.slope * (x - self.i1)


@dataclass(frozen=True)
class Bars:
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    atr: np.ndarray
    highs: list[int]  # vị trí swing high đã xác nhận (theo thứ tự)
    lows: list[int]
    confirm: int      # số nến phải để xác nhận swing
    good_high: np.ndarray | None = None  # nến được làm điểm neo cạnh trên / dưới (None = mọi swing)
    good_low: np.ndarray | None = None


def _bars(df: pd.DataFrame, swing: int, atr_period: int, anchor: dict | None = None) -> Bars:
    is_high, is_low = ind.fractal_swings(df, swing, swing)
    good = ind.anchor_candles(df, anchor) or (None, None)
    return Bars(*(df[c].to_numpy(float) for c in ("open", "high", "low", "close")),
                ind.atr(df, atr_period).to_numpy(float), list(np.flatnonzero(is_high)), list(np.flatnonzero(is_low)),
                swing, *good)


def _neck_bars(df: pd.DataFrame, bars: Bars, p: dict) -> Bars:
    """Nến cho neckline: `neck_anchor` lọc điểm neo riêng cho cạnh đơn; không có thì dùng chung `bars`."""
    cfg = p.get("neck_anchor")
    if not cfg:
        return bars
    good_high, good_low = ind.anchor_candles(df, cfg)
    return dataclasses.replace(bars, good_high=good_high, good_low=good_low)


def _recent(pivots: list[int], last: int, confirm: int, window: int, limit: int) -> list[int]:
    """Swing đã xác nhận tới nến `last` (s + confirm <= last), nằm trong `window` nến gần nhất, tối đa `limit` điểm."""
    return pivots[bisect_left(pivots, last - window):bisect_right(pivots, last - confirm)][-limit:]  # pivots tăng dần


def _touches(xs: list[int], ys: list[float], ia: int, slope: float, side: int, tol: float, pierce: float,
             solid: set[int]) -> int | None:
    """Số swing (từ điểm neo đầu `ia`) nằm trên đường trong dung sai; None = có swing `solid` vượt cạnh quá `pierce`."""
    a, pa, touches = xs[ia], ys[ia], 0
    for i in range(ia, len(xs)):
        gap = (ys[i] - (pa + slope * (xs[i] - a))) * side  # >0: vượt ra ngoài cạnh
        if gap > pierce and i in solid:
            return None
        if abs(gap) <= tol:
            touches += 1
    return touches


PICK = {"touches": lambda e: (e.touches, -e.i1), "longest": lambda e: (-e.i1, e.touches)}


def _edge(bars: Bars, side: int, last: int, p: dict, tol: float, break_tol: float, min_touches: int) -> Edge | None:
    """Cạnh qua 2 swing gần đây: swing cùng phía không vượt cạnh quá `pierce`, không nến nào đóng cửa vượt cạnh từ
    điểm đầu tới `last`. Chọn theo `edge_pick` (mặc định: điểm thứ hai mới nhất, rồi nhiều điểm chạm nhất)."""
    prices = bars.h if side == UPPER else bars.l
    pts = _recent(bars.highs if side == UPPER else bars.lows, last, bars.confirm, p["window_bars"], p["max_pivots"])
    pierce = tol * p.get("pierce_atr", p["zone_atr"]) / p["zone_atr"]
    pick = PICK.get(p.get("edge_pick", "newest"))
    good = bars.good_high if side == UPPER else bars.good_low
    steep = p.get("max_slope_atr")
    max_slope = None if steep is None else steep * tol / p["zone_atr"]
    # Vài điểm swing mỗi lần gọi nhưng hàm được gọi hàng chục nghìn lần → số Python thuần nhanh hơn mảng numpy nhỏ; kiểm
    # tra rẻ (điểm swing) trước, quét giá đóng cửa sau cùng và chỉ khi đường đó tốt hơn đường đang giữ.
    xs = [int(q) for q in pts]
    ys = [float(prices[q]) for q in xs]
    anchors = [i for i, q in enumerate(xs) if good is None or good[q]]
    solid = set(anchors)  # swing nến xấu: râu không làm hỏng cạnh
    best: Edge | None = None
    for j in range(len(anchors) - 1, 0, -1):
        ib = anchors[j]
        for ia in anchors[:j]:
            a, pa = xs[ia], ys[ia]
            slope = (ys[ib] - pa) / (xs[ib] - a)
            if max_slope is not None and abs(slope) > max_slope:
                continue  # đường quá dốc (> N × ATR mỗi nến) dễ gãy — trendline chuẩn: độ dốc vừa phải
            touches = _touches(xs, ys, ia, slope, side, tol, pierce, solid)
            if touches is None or touches < min_touches:
                continue
            edge = Edge(pts[ia], prices[a], pts[ib], prices[xs[ib]], touches)
            if best is not None and not (pick(edge) > pick(best) if pick else touches > best.touches):
                continue
            if ((bars.c[a:last + 1] - (pa + slope * np.arange(last + 1 - a))) * side > break_tol).any():
                continue
            best = edge
        if best is not None and pick is None:
            return best  # newest: ưu tiên đường có điểm thứ hai mới nhất
    return best


def _pole(bars: Bars, start: int, p: dict) -> tuple[int, float]:
    """Cán cờ trước điểm bắt đầu mẫu hình: (+1 tăng / -1 giảm / 0, độ dài)."""
    lo = max(0, start - p["pole_bars"])
    up = bars.h[start] - bars.l[lo:start + 1].min()
    down = bars.h[lo:start + 1].max() - bars.l[start]
    length, direction = (up, 1) if up >= down else (down, -1)
    return (direction, float(length)) if length >= p["pole_atr"] * bars.atr[start] else (0, 0.0)


def _shape(upper: Edge, lower: Edge, span: int, height: float, p: dict) -> str:
    change = (upper.slope - lower.slope) * span  # chiều cao thay đổi qua mẫu hình
    if abs(change) <= p["parallel_tol"] * height:
        return "channel"
    if change < 0 and p.get("wedge") and upper.slope * lower.slope > 0:
        return "wedge"  # hai cạnh cùng dốc lên (nêm tăng) hoặc cùng dốc xuống (nêm giảm), hội tụ
    return "triangle" if change < 0 else "broadening"


def _break_kind(d: Direction, shape: str, pole_dir: int, pole_len: float, height: float, upper: Edge, lower: Edge,
                p: dict) -> str | None:
    """Loại tín hiệu khi mẫu hình hai cạnh bị phá theo chiều `d`; None = cấu hình bỏ cú phá này."""
    flag = pole_dir == d and pole_len >= p["pole_height_ratio"] * height
    kind = "flag" if flag else f"{shape}_break"
    with_slope = (upper.slope + lower.slope) * d > 0
    if kind == "wedge_break" and with_slope:
        kind = "triangle_break"  # nêm chỉ đánh ngược dốc (nêm tăng → SELL); phá cùng dốc như tam giác
    if kind == "channel_break" and p.get("channel_break") == "against_slope" and with_slope:
        return None  # kênh bị phá cùng chiều dốc (kênh giảm phá xuống / kênh tăng phá lên): bỏ
    return kind


@dataclass(frozen=True)
class Signal:
    k: int
    direction: Direction
    kind: str
    line: float      # giá trị cạnh liên quan tại nến k
    target: float    # measured move
    detail: str
    edges: tuple[Edge, ...] = ()
    extreme: float | None = None  # đỉnh cao nhất (SELL) / đáy thấp nhất (BUY) của mô hình — mốc SL kiểu `extreme`
    shape: str = ""               # mẫu hình hai cạnh: channel / triangle / broadening / wedge ("" = một cạnh, đảo chiều)


def scan(df: pd.DataFrame, p: dict, swing: int, start: int = 1) -> list[Signal]:
    """Quét các nến từ vị trí `start` (live chỉ cần quét nến mới; mẫu hình đã bị phá tự mất vì cạnh không còn hợp lệ)."""
    bars = _bars(df, swing, p["atr"], p.get("anchor"))
    neck_bars = _neck_bars(df, bars, p)
    out: list[Signal] = []
    seen: set[tuple] = set()
    for k in range(max(1, start), len(df)):
        a = bars.atr[k - 1]
        if not np.isfinite(a):
            continue
        tol, brk = p["zone_atr"] * a, p["break_atr"] * a
        upper = _edge(bars, UPPER, k - 1, p, tol, brk, p["min_touches"])
        lower = _edge(bars, LOWER, k - 1, p, tol, brk, p["min_touches"])
        c, o = bars.c[k], bars.o[k]
        if upper is not None and lower is not None:
            start = min(upper.i1, lower.i1)
            u, lo = upper.value(k), lower.value(k)
            height = u - lo
            span = k - start
            if span >= p["min_bars"] and p["min_height_atr"] * a <= height <= p["max_height_atr"] * a:
                shape = _shape(upper, lower, span, height, p)
                pole_dir, pole_len = _pole(bars, start, p)
                pattern = (upper.i1, upper.i2, lower.i1, lower.i2)
                for d, edge_value in ((B, u), (S, lo)):
                    if (c - edge_value) * d > brk and (pattern, d) not in seen:
                        seen.add((pattern, d))
                        kind = _break_kind(d, shape, pole_dir, pole_len, height, upper, lower, p)
                        if kind is None:
                            continue
                        target = edge_value + d * (pole_len if kind == "flag" else height)
                        extreme = bars.l[start:k + 1].min() if d == B else bars.h[start:k + 1].max()
                        out.append(Signal(k, d, kind, edge_value, target,
                                          f"{shape} {span} nến, cao {height:.2f}, chạm {upper.touches}/{lower.touches}",
                                          (upper, lower), extreme=float(extreme), shape=shape))
                bounce_kinds = (["channel_bounce"] if shape == "channel" else []) + (["edge_bounce"] if p.get("edge_bounce") else [])
                for bounce in bounce_kinds:
                    for d, edge_value, far in ((B, lo, u), (S, u, lo)):
                        zone_hit = (bars.l[k] <= edge_value + tol) if d == B else (bars.h[k] >= edge_value - tol)
                        back_in = (c - edge_value) * d > 0 and (c - o) * d > 0 and abs(c - edge_value) < height / 2
                        key = (bounce, pattern, d)
                        if zone_hit and back_in and key not in seen:
                            seen.add(key)
                            out.append(Signal(k, d, bounce, edge_value, far,
                                              f"{shape} {span} nến, cao {height:.2f}, chạm {upper.touches}/{lower.touches}",
                                              (upper, lower), shape=shape))
                continue
        if neck_bars is not bars:
            upper = _edge(neck_bars, UPPER, k - 1, p, tol, brk, p["min_touches"])
            lower = _edge(neck_bars, LOWER, k - 1, p, tol, brk, p["min_touches"])
        for side, edge in ((UPPER, upper), (LOWER, lower)):
            neck = edge if edge is not None and edge.touches >= p["neck_touches"] else None
            if neck is None:
                continue
            v = neck.value(k)
            d = B if side == UPPER else S
            key = ("neck", neck.i1, neck.i2, d)
            if (c - v) * d > brk and key not in seen:
                seen.add(key)
                seg = slice(neck.i1, k)
                head = (v - bars.l[seg].min()) if d == B else (bars.h[seg].max() - v)
                extreme = bars.l[neck.i1:k + 1].min() if d == B else bars.h[neck.i1:k + 1].max()
                out.append(Signal(k, d, "neckline_break", v, v + d * head, f"neckline {neck.touches} chạm", (neck,),
                                  extreme=float(extreme)))
    return out


def _bounce_tp1(sig: Signal, close: float, dist: float, atr: float, cfg: dict | None) -> tuple[float, float] | None:
    """edge_bounce: (khoảng chốt một phần tại biên đối diện − đệm, tỉ lệ) nếu ≥ `min_r` × khoảng SL; còn lại None."""
    if sig.kind != "edge_bounce" or not cfg:
        return None
    gap = (sig.target - close) * int(sig.direction) - cfg["buffer_atr"] * atr
    return (float(gap), cfg["fraction"]) if gap >= cfg["min_r"] * dist else None


def _picks(p: dict) -> list[dict]:
    """Các bộ tham số quét theo `edge_pick` (chuỗi hoặc danh sách chuỗi/{pick, pierce_atr})."""
    raw = p.get("edge_pick", "newest")
    items = raw if isinstance(raw, list) else [raw]
    out = []
    for item in items:
        spec = {"pick": item} if isinstance(item, str) else item
        out.append({**p, "edge_pick": spec["pick"], **({"pierce_atr": spec["pierce_atr"]} if "pierce_atr" in spec else {})})
    return out


def scan_all(df: pd.DataFrame, p: dict, swing: int, start: int = 1) -> list[Signal]:
    """Quét theo mọi cách chọn cạnh, bỏ trùng (cùng nến, cùng chiều, cùng loại phá/bật)."""
    seen, out = set(), []
    for q in _picks(p):
        for sig in scan(df, q, swing, start):
            key = (sig.k, sig.direction, sig.kind.endswith("_bounce"))
            if key not in seen:
                seen.add(key)
                out.append(sig)
    if p.get("reversals"):  # hai đỉnh/đáy, vai-đầu-vai (playbook/reversals.py)
        from playbook import reversals
        out += reversals.scan(_bars(df, swing, p["atr"]), p, start)
    return sorted(out, key=lambda s: s.k)


@dataclass(frozen=True)
class Pending:
    """Mẫu hình đang hình thành tới nến cuối đã đóng: nến kế tiếp đóng cửa vượt `trigger` → tín hiệu `kind`."""
    direction: Direction
    kind: str
    line: float      # giá trị cạnh tại nến kế tiếp
    trigger: float   # cạnh ± break_atr × ATR
    target: float    # measured move
    sl: float        # SL nếu vào ở `trigger` (cùng cách đặt như `patterns`)
    atr: float
    detail: str
    edges: tuple[Edge, ...]   # (cạnh trên, cạnh dưới) hoặc (neckline,)
    shape: str                # channel / triangle / broadening / wedge / neckline
    span: int                 # số nến từ điểm đầu mẫu hình tới nến kế tiếp
    height: float             # chiều cao hai cạnh tại nến kế tiếp; neckline: khoảng đầu tới neckline
    extreme: float | None     # đỉnh/đáy mô hình khi SL đặt ngoài cực trị; None = SL lùi vào trong cạnh


def pending(df: pd.DataFrame, p: dict, swing: int) -> list[Pending]:
    """Cùng quy tắc `scan` nhưng xét nến kế tiếp (chưa có): mức đóng cửa sẽ thành tín hiệu phá cạnh. Chỉ để hiển thị —
    bot vẫn chỉ vào lệnh khi nến thật sự đóng vượt mức và qua mọi bộ lọc. Đỉnh/đáy mô hình (SL kiểu `extreme`) tính tới
    nến cuối đã đóng."""
    if len(df) < 2:
        return []
    bars = _bars(df, swing, p["atr"], p.get("anchor"))
    neck_bars = _neck_bars(df, bars, p)
    last, k = len(df) - 1, len(df)
    a = bars.atr[last]
    if not np.isfinite(a):
        return []
    tol, brk = p["zone_atr"] * a, p["break_atr"] * a
    out: dict[tuple[Direction, str], Pending] = {}
    for q in _picks(p):
        upper = _edge(bars, UPPER, last, q, tol, brk, q["min_touches"])
        lower = _edge(bars, LOWER, last, q, tol, brk, q["min_touches"])
        found, two_edge = [], False
        if upper is not None and lower is not None:
            start = min(upper.i1, lower.i1)
            u, lo = upper.value(k), lower.value(k)
            height, span = u - lo, k - start
            two_edge = span >= q["min_bars"] and q["min_height_atr"] * a <= height <= q["max_height_atr"] * a
            if two_edge:
                shape = _shape(upper, lower, span, height, q)
                pole_dir, pole_len = _pole(bars, start, q)
                detail = f"{shape} {span} nến, cao {height:.2f}, chạm {upper.touches}/{lower.touches}"
                for d, v in ((B, u), (S, lo)):
                    kind = _break_kind(d, shape, pole_dir, pole_len, height, upper, lower, q)
                    if kind is not None:
                        found.append((d, kind, v, v + d * (pole_len if kind == "flag" else height), start, detail,
                                      (upper, lower), shape, height))
        if not two_edge:  # như scan: neckline chỉ xét khi không có mẫu hình hai cạnh hợp lệ
            if neck_bars is not bars:
                upper = _edge(neck_bars, UPPER, last, q, tol, brk, q["min_touches"])
                lower = _edge(neck_bars, LOWER, last, q, tol, brk, q["min_touches"])
            for side, edge in ((UPPER, upper), (LOWER, lower)):
                if edge is None or edge.touches < q["neck_touches"]:
                    continue
                v, d = edge.value(k), (B if side == UPPER else S)
                seg = slice(edge.i1, k)
                head = (v - bars.l[seg].min()) if d == B else (bars.h[seg].max() - v)
                found.append((d, "neckline_break", v, v + d * head, edge.i1, f"neckline {edge.touches} chạm", (edge,),
                              "neckline", head))
        for d, kind, v, target, start, detail, edges, shape, height in found:
            extreme = bars.l[start:k].min() if d == B else bars.h[start:k].max()
            extreme_sl = kind in EXTREME_SL or q.get("sl_mode") == "extreme"
            sl = extreme - d * q.get("sl_extreme_atr", 0.2) * a if extreme_sl else v - d * q["sl_break_atr"] * a
            out.setdefault((d, kind), Pending(d, kind, float(v), float(v + d * brk), float(target), float(sl), float(a),
                                              detail, edges, shape, k - start, float(height),
                                              float(extreme) if extreme_sl else None))
    return list(out.values())


def _confirm(sig: Signal, close: np.ndarray) -> Signal | None:
    """Xác nhận phá bằng nến đóng cửa thứ hai: nến k+1 cũng đóng ngoài đường (đường kéo dài tới k+1) → vào ở k+1."""
    k = sig.k + 1
    if k >= len(close):
        return None  # chưa có nến kế (live: chu kỳ sau quét lại nến này)
    edge = min(sig.edges, key=lambda e: abs(e.value(sig.k) - sig.line)) if sig.edges else None
    line = edge.value(k) if edge is not None else sig.line
    if (close[k] - line) * sig.direction <= 0:
        return None
    return dataclasses.replace(sig, k=k, line=float(line))


def patterns(data: MarketData, p: dict) -> Signals:
    orders: list[Order] = []
    since = p.get("scan_since")  # live: chỉ quét các nến đóng sau thời điểm này
    confirm = p.get("confirm_closes", 1) > 1  # trendline chuẩn: phá thật = 2 nến đóng cửa liên tiếp ngoài đường
    for tf in p["timeframes"]:
        df = data.frame(tf)
        atr = ind.atr(df, p["atr"]).to_numpy(float)
        start = int(df["close_time"].searchsorted(since, side="right")) if since is not None else 1
        closes = df["close"].to_numpy(float)
        for sig in scan_all(df, p, p["swing"][tf], max(1, start - 1) if confirm else start):
            if confirm and not sig.kind.endswith("_bounce"):
                sig = _confirm(sig, closes)
                if sig is None or sig.k < start:
                    continue
            k, d = sig.k, sig.direction
            if sig.kind.endswith("_bounce"):
                anchor = (min(df["low"].iat[k], sig.line) if d == B else max(df["high"].iat[k], sig.line))
                sl = anchor - d * p["sl_buffer_atr"] * atr[k]
            elif sig.extreme is not None and (sig.kind in EXTREME_SL or p.get("sl_mode") == "extreme"):
                sl = sig.extreme - d * p.get("sl_extreme_atr", 0.2) * atr[k]  # ngoài đỉnh/đáy của cả mô hình
            else:
                sl = sig.line - d * p["sl_break_atr"] * atr[k]
            close = df["close"].iat[k]
            dist = (close - sl) * d
            if not (dist > 0 and np.isfinite(dist)):
                continue
            if p.get("max_sl_atr") and dist > p["max_sl_atr"] * atr[k]:
                continue  # SL quá xa so với biến động
            t = df["close_time"].iat[k]
            tp = sig.target if (sig.target - close) * d > 0 else None
            tp1 = _bounce_tp1(sig, close, dist, atr[k], p.get("bounce_tp1"))
            if sig.kind == "edge_bounce" and p.get("bounce_tp1") and tp1 is None:
                continue  # chưa đủ khoảng tới biên đối diện
            times = df["time"]
            edges = [[str(times.iat[e.i1]), float(e.p1), str(times.iat[e.i2]), float(e.p2)] for e in sig.edges]
            partial = {"tp1_dist": tp1[0], "tp1_fraction": tp1[1]} if tp1 else {}
            orders.append(Order(f"{p['code']}:{sig.kind}@{tf}:{t:%Y%m%d%H%M}:{d.name}", t, d, MARKET,
                                sl_dist=float(dist), tp=tp, **partial, reasons=(f"{sig.kind} {tf}", sig.detail,
                                                                       f"cạnh {sig.line:.2f}, mục tiêu {sig.target:.2f}"),
                                meta={"tf": tf, "kind": sig.kind, "edges": edges, "line": float(sig.line),
                                      "entry": float(close), "prev_close": float(df["close"].iat[k - 1]),
                                      "target": float(sig.target), "breakout_time": str(times.iat[k]),
                                      **({"extreme": float(sig.extreme)} if sig.extreme is not None else {})}))
    return Signals(sorted(orders, key=lambda o: o.time), [])
