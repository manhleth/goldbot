"""Nén vào vùng S/R (người dùng 2026-12-02, ảnh mẫu: vai-đầu-vai tại kháng cự W1/D1 nhưng đáy cao dần → giá phá lên).

Đáy cao dần ép vào kháng cự → không bán đảo chiều, chờ phá kháng cự để BUY; đỉnh thấp dần ép vào hỗ trợ → không mua đảo
chiều, chờ phá hỗ trợ để SELL. Quy tắc xác định trên mỗi khung `patterns.timeframes`, chỉ dùng nến đã đóng:

Trạng thái nén BUY tại nến j (SELL đối xứng):
1. Có trendline tăng đang hiệu lực (playbook/trendlines: nối các đáy swing `swing` cao dần, ≥ `line.min_touches` chạm,
   không nến nào đóng cửa dưới đường).
2. Vùng S/R W1/D1 (build_book) gần nhất có mép trên cao hơn giá đóng nến j và mép dưới cao hơn đường; mép dưới cách đường tại j
   ≤ `near_atr` × ATR khung (giá bị ép giữa đường tăng và kháng cự).
3. Từ điểm đầu của đường tới j: đã có đỉnh chạm vùng (high ≥ mép dưới − `touch_atr` × ATR) và chưa nến nào đóng cửa
   trên mép trên của vùng.

Chặn (`block`): tín hiệu đảo chiều SELL có vùng S/R trùng vùng của trạng thái nén BUY ở nến ngay trước nến phá mẫu hình.
Vào lệnh (`trade`): nến k đóng cửa trên mép trên vùng quá `break_atr` × ATR khi nến k-1 đang nén → BUY ở giá đóng;
SL = đáy thấp nhất từ đáy swing cuối của đường tới nến phá − `sl_buffer_atr` × ATR; mục tiêu = mép trên vùng + (mép dưới − điểm đầu đường).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.orders import MARKET, Order
from playbook.sr_zones import ZoneBook
from playbook.trendlines import Line, LineRules, build

KIND = "squeeze_break"


@dataclass(frozen=True)
class Squeeze:
    d: int                    # +1: đáy cao dần ép kháng cự (chờ phá lên); -1: đỉnh thấp dần ép hỗ trợ
    zone: tuple[float, float]
    line: Line
    j: int


def _overlap(a, b) -> bool:
    return a[0] <= b[1] and b[0] <= a[1]


class Scanner:
    """Trạng thái nén của một khung."""

    def __init__(self, df: pd.DataFrame, cfg: dict, swing: int, atr_period: int) -> None:
        lc = cfg["line"]
        rules = LineRules(lc["min_touches"], lc["touch_tol_atr"], 99, lc["max_pivots"], anchor=lc.get("anchor"))
        self.df = df
        self.cfg = cfg
        self.series = build(df, swing, rules, lc.get("break_atr", 0.2), atr_period)
        self.h, self.l, self.c = (df[x].to_numpy(float) for x in ("high", "low", "close"))
        self.atr = ind.atr(df, atr_period).to_numpy(float)

    def index_before(self, t: pd.Timestamp) -> int:
        """Nến cuối đã đóng < t (nến ngay trước nến đóng lúc t)."""
        return int(self.df["close_time"].searchsorted(t, side="left")) - 1

    def state(self, j: int, d: int, zones: np.ndarray) -> Squeeze | None:
        if j < 0 or not len(zones) or not np.isfinite(self.atr[j]):
            return None
        line = self.series.history[Direction(d)][j]
        if line is None:
            return None
        a, v, c = self.atr[j], float(line.value(j)), self.c[j]
        low, high = zones[:, 0], zones[:, 1]
        ahead = (high > c) & (low > v) if d > 0 else (low < c) & (high < v)  # vùng phía trước (giá có thể đã vào vùng)
        if not ahead.any():
            return None
        idx = np.flatnonzero(ahead)
        z = idx[int(np.argmin(low[idx]))] if d > 0 else idx[int(np.argmax(high[idx]))]
        lo, hi = float(low[z]), float(high[z])
        near, far = (lo, hi) if d > 0 else (hi, lo)
        if (near - v) * d > self.cfg["near_atr"] * a:
            return None
        seg = slice(line.i1, j + 1)
        tested = (self.h[seg].max() >= near - self.cfg["touch_atr"] * a) if d > 0 else \
                 (self.l[seg].min() <= near + self.cfg["touch_atr"] * a)
        broken = ((self.c[seg] - far) * d > 0).any()
        return Squeeze(d, (lo, hi), line, j) if tested and not broken else None


def scanners(data: MarketData, rc: dict) -> dict[str, Scanner]:
    sc, pc = rc["squeeze"], rc["patterns"]
    swing = sc.get("swing") or pc["swing"]
    return {tf: Scanner(data.frame(tf), sc, swing[tf] if isinstance(swing, dict) else swing, pc["atr"])
            for tf in pc["timeframes"]}


def blocking(o: Order, scans: dict[str, Scanner], book: ZoneBook) -> Squeeze | None:
    """Trạng thái nén ngược chiều tín hiệu đảo chiều `o` tại cùng vùng, ở nến ngay trước nến phá mẫu hình."""
    zone = o.meta.get("reversal_zone")
    scan = scans.get(o.meta["tf"])
    if zone is None or scan is None:
        return None
    j = scan.index_before(o.time)
    if j < 0:
        return None
    sq = scan.state(j, -int(o.direction), book.at(scan.df["close_time"].iat[j])[0])
    return sq if sq is not None and _overlap(sq.zone, zone) else None


def _order(scan: Scanner, sq: Squeeze, k: int, tf: str, code: str) -> Order:
    df, d, line = scan.df, sq.d, sq.line
    lo, hi = sq.zone
    near, far = (lo, hi) if d > 0 else (hi, lo)
    seg = slice(line.i2, k + 1)
    extreme = float(scan.l[seg].min() if d > 0 else scan.h[seg].max())
    close = float(scan.c[k])
    t = df["close_time"].iat[k]
    times = df["time"]
    target = far + (near - line.p1)
    edges = [[str(times.iat[line.i1]), float(line.p1), str(times.iat[line.i2]), float(line.p2)]]  # chart tự kéo dài
    side = "kháng cự" if d > 0 else "hỗ trợ"
    reasons = (f"{KIND} {tf}", f"{'đáy cao dần' if d > 0 else 'đỉnh thấp dần'} ({line.touches} chạm) ép {side} "
               f"{lo:.2f}–{hi:.2f}", f"đóng {close:.2f} {'trên' if d > 0 else 'dưới'} vùng")
    return Order(f"{code}:{KIND}@{tf}:{t:%Y%m%d%H%M}:{Direction(d).name}", t, Direction(d), MARKET,
                 sl_dist=abs(close - extreme) + scan.cfg["sl_buffer_atr"] * scan.atr[k], reasons=reasons,
                 meta={"tf": tf, "kind": KIND, "edges": edges, "line": float(far), "entry": close,
                       "prev_close": float(scan.c[k - 1]), "target": float(target),
                       "breakout_time": str(times.iat[k]), "extreme": extreme,
                       "reversal_zone": [lo, hi], "choch": [],
                       "squeeze": {"line": [str(times.iat[line.i1]), float(line.p1), str(times.iat[line.i2]),
                                            float(line.p2), line.touches]}})


def squeeze_signals(scans: dict[str, Scanner], book: ZoneBook, code: str, since=None) -> list[Order]:
    """Lệnh phá vùng theo hướng nén (mỗi cặp đường + vùng báo một lần)."""
    out, seen = [], set()
    for tf, scan in scans.items():
        df = scan.df
        start = max(1, int(df["close_time"].searchsorted(since, side="right")) if since is not None else 1)
        for k in range(start, len(df)):
            zones = book.at(df["close_time"].iat[k - 1])[0]
            for d in (1, -1):
                sq = scan.state(k - 1, d, zones)
                if sq is None:
                    continue
                far = sq.zone[1] if d > 0 else sq.zone[0]
                key = (tf, d, sq.line.i1, sq.line.i2, sq.zone)
                if (scan.c[k] - far) * d > scan.cfg["break_atr"] * scan.atr[k - 1] and key not in seen:
                    seen.add(key)
                    out.append(_order(scan, sq, k, tf, code))
    return sorted(out, key=lambda o: o.time)
