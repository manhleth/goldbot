"""Hợp lưu (confluence): đếm số LOẠI mức giá độc lập trùng nhau tại một mức (docs/knowledge/confluence.md).

Khung ngữ cảnh `factors.tf` (swing H4, scalp H1); tại thời điểm t chỉ dùng nến ngữ cảnh đã đóng. Loại mức (`families`):
- `zone`: vùng S/R cứng của bot (ZoneBook truyền vào), dải [thấp, cao].
- `fib`: 38,2 / 50 / 61,8 % nhịp đẩy gần nhất cùng chiều (đỉnh swing đã xác nhận, gốc = cực trị từ đỉnh swing trước,
  ≤ `leg_bars` nến, nhịp ≥ `min_leg_atr` ATR); hết hiệu lực khi giá vượt đỉnh nhịp hoặc đóng cửa qua gốc nhịp.
- `ema`: EMA `ema` khung ngữ cảnh.
- `tl`: trendline ≥ `min_touches` chạm đang hiệu lực (playbook/trendlines.build), ngoại suy tới thời điểm t.
- `round`: bội số `round` USD.
- `fvg`: FVG cùng chiều chưa bị đóng cửa xuyên, tuổi ≤ `max_age` nến (structure/fvg.py).
"Chiều" của mức: d = +1 là mức đỡ giá (hỗ trợ: trendline nối đáy, Fibo nhịp tăng, FVG tăng), d = −1 là mức cản.
Hai mức trùng khi khoảng cách ≤ `tol_atr` × ATR khung ngữ cảnh (dải: khoảng cách giữa hai dải).

Ba cách dùng:
- `annotate` + `apply_confluence` (C0/C1): ghi meta `conf` cho lệnh bật trendline / phá mẫu hình (mức tham chiếu: giá trị
  đường `tl_level` / cạnh bị phá `line`), lọc theo số loại tối thiểu (`require`), đồng thuận khung (`mtf`).
- `confluence_entries` (C2): nến kích hoạt khung nhỏ (`candles`, mặc định nhấn chìm / búa) chạm cụm mức có
  ≥ `min_families` loại → lệnh market theo chiều nến.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.fib_pullback import _candle
from playbook.orders import MARKET, Order
from playbook.sr_zones import ZoneBook
from playbook.trendlines import LineRules, build
from structure.fvg import find_fvgs

FIB_LEVELS = (0.382, 0.5, 0.618)
MEASURED = {"tl_bounce": 1, "patterns": -1}  # nhóm lệnh được chấm → chiều mức tham chiếu so với chiều lệnh


def _utc(t) -> np.ndarray:
    """Giờ (Series/Timestamp có múi) → datetime64[ns] UTC không múi để so sánh nhanh."""
    if isinstance(t, pd.Series):
        return t.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy("datetime64[ns]")
    return np.datetime64(pd.Timestamp(t).tz_convert("UTC").tz_localize(None), "ns")


def _fib_levels(df: pd.DataFrame, atr: np.ndarray, cfg: dict) -> dict[int, np.ndarray]:
    """Mỗi chiều: mảng (n, 3) mức Fibo hồi của nhịp đẩy đang hiệu lực tại nến j (NaN nếu không có)."""
    n, sw = len(df), cfg["swing"]
    is_high, is_low = ind.fractal_swings(df, sw, sw)
    h, l, c = (df[x].to_numpy(float) for x in ("high", "low", "close"))
    out = {}
    for d, peaks_mask, ext, base in ((1, is_high, h, l), (-1, is_low, l, h)):
        levels = np.full((n, len(FIB_LEVELS)), np.nan)
        prev_peak, impulse = -1, None  # impulse = (đỉnh, gốc)
        for j in range(n):
            s = j - sw
            if s >= 0 and peaks_mask[s] and np.isfinite(atr[j]):
                lo_i = max(prev_peak + 1, s - cfg["leg_bars"], 0)
                prev_peak = s
                seg = base[lo_i:s + 1]
                root = float(seg.min() if d == 1 else seg.max())
                top = float(ext[s])
                if (top - root) * d >= cfg["min_leg_atr"] * atr[j]:
                    impulse = (top, root)
            if impulse is not None:
                top, root = impulse
                if (ext[j] - top) * d > 0 or (c[j] - root) * d < 0:
                    impulse = None  # vượt đỉnh nhịp (nhịp kéo dài) hoặc đóng cửa qua gốc → hết hiệu lực
                    continue
                leg = (top - root) * d
                levels[j] = [top - d * x * leg for x in FIB_LEVELS]
        out[d] = levels
    return out


def _fvg_lists(df: pd.DataFrame, cfg: dict) -> dict[int, list[list[tuple[float, float]]]]:
    """Mỗi chiều: danh sách FVG (thấp, cao) đang hiệu lực tại từng nến j."""
    n = len(df)
    gaps = find_fvgs(df, cfg["min_size_atr"], cfg["body_atr"])
    c = df["close"].to_numpy(float)
    out: dict[int, list[list[tuple[float, float]]]] = {1: [[] for _ in range(n)], -1: [[] for _ in range(n)]}
    for g in gaps:
        d = int(g.direction)
        end = min(n, g.index + cfg["max_age"] + 1)
        for j in range(g.index, end):
            far = g.low if d == 1 else g.high
            if j > g.index and (c[j] - far) * d < 0:
                break  # nến đóng cửa xuyên hết FVG → đã lấp
            out[d][j].append((g.low, g.high))
    return out


@dataclass(frozen=True)
class Context:
    """Mức giá các loại của khung ngữ cảnh theo từng nến đã đóng."""
    tf: str
    close: np.ndarray            # datetime64 giờ đóng nến ngữ cảnh
    step: np.timedelta64
    atr: np.ndarray
    ema: np.ndarray
    fib: dict[int, np.ndarray]
    tl_value: dict[int, np.ndarray]
    tl_slope: dict[int, np.ndarray]
    fvg: dict[int, list]
    families: tuple[str, ...]
    tol_atr: float
    round_step: float

    def index(self, t: np.datetime64) -> int:
        """Nến ngữ cảnh đã đóng gần nhất tại t (−1 nếu chưa có)."""
        return int(np.searchsorted(self.close, t, side="right")) - 1

    def tol(self, j: int) -> float:
        return self.tol_atr * self.atr[j] if j >= 0 and np.isfinite(self.atr[j]) else np.nan

    def levels(self, j: int, t: np.datetime64, d: int, lo: float, hi: float, book: ZoneBook | None
               ) -> list[tuple[str, float, float]]:
        """Các mức (loại, thấp, cao) chiều d giao với [lo, hi] tại nến ngữ cảnh j / thời điểm t."""
        out: list[tuple[str, float, float]] = []
        if j < 0:
            return out
        fam = self.families

        def add(name: str, a: float, b: float) -> None:
            if np.isfinite(a) and np.isfinite(b) and b >= lo and a <= hi:
                out.append((name, float(a), float(b)))
        if "zone" in fam and book is not None:
            i = int(np.searchsorted(book.times, t, side="right")) - 1
            for a, b in (book.zones[i] if i >= 0 else ()):
                add("zone", a, b)
        if "fib" in fam:
            for v in self.fib[d][j]:
                add("fib", v, v)
        if "ema" in fam:
            add("ema", self.ema[j], self.ema[j])
        if "tl" in fam:
            v = self.tl_value[d][j]
            if np.isfinite(v):
                frac = (t - self.close[j]) / self.step
                v = v + self.tl_slope[d][j] * frac
                add("tl", v, v)
        if "round" in fam and self.round_step > 0:
            k0, k1 = int(np.ceil(lo / self.round_step)), int(np.floor(hi / self.round_step))
            for k in range(k0, k1 + 1):
                add("round", k * self.round_step, k * self.round_step)
        if "fvg" in fam:
            for a, b in self.fvg[d][j]:
                add("fvg", a, b)
        return out


def context(data: MarketData, cfg: dict) -> Context:
    df = data.frame(cfg["tf"]).copy()
    atr = ind.atr(df, cfg["atr"]).to_numpy(float)
    df["atr"] = atr
    fam = tuple(cfg["families"])
    tc = cfg["tl"]
    tl_value: dict[int, np.ndarray] = {1: np.full(len(df), np.nan), -1: np.full(len(df), np.nan)}
    tl_slope = {1: np.zeros(len(df)), -1: np.zeros(len(df))}
    if "tl" in fam:
        series = build(df, tc["swing"], LineRules(tc["min_touches"], tc["touch_tol_atr"], tc["channel_min_touches"],
                                                  tc["max_pivots"]), tc["break_atr"], cfg["atr"])
        for d in (Direction.BUY, Direction.SELL):
            tl_value[int(d)] = series.value[d]
            tl_slope[int(d)] = np.nan_to_num(series.slope[d])
    close = _utc(df["close_time"])
    return Context(
        tf=cfg["tf"], close=close, step=close[1] - close[0], atr=atr,
        ema=ind.ema(df["close"], cfg["ema"]).to_numpy(float),
        fib=_fib_levels(df, atr, cfg["fib"]) if "fib" in fam else {1: np.full((len(df), 0), np.nan),
                                                                   -1: np.full((len(df), 0), np.nan)},
        tl_value=tl_value, tl_slope=tl_slope,
        fvg=_fvg_lists(df, cfg["fvg"]) if "fvg" in fam else {1: [[]] * len(df), -1: [[]] * len(df)},
        families=fam, tol_atr=cfg["tol_atr"], round_step=float(cfg.get("round") or 0.0))


def _gap(a: tuple[str, float, float], b: tuple[str, float, float]) -> float:
    return max(a[1] - b[2], b[1] - a[2], 0.0)


def families_at(ctx: Context, t: pd.Timestamp, d: int, price: float, book: ZoneBook | None,
                exclude: tuple[str, ...] = ()) -> list[str]:
    """Các loại mức chiều d cách `price` ≤ tol tại t (đã sắp, không trùng)."""
    ts = _utc(t)
    j = ctx.index(ts)
    tol = ctx.tol(j)
    if not np.isfinite(tol):
        return []
    found = ctx.levels(j, ts, d, price - tol, price + tol, book)
    return sorted({f for f, _, _ in found if f not in exclude})


# ---------- C0 / C1: chấm và lọc lệnh có sẵn ----------

def _group(o: Order) -> str | None:
    """Nhóm lệnh được chấm: bật trendline / phá mẫu hình (lệnh chính); còn lại None."""
    if o.meta.get("group") or o.meta.get("regime"):
        return None
    kind = o.key.split(":")[1].split("@")[0] if o.key.count(":") >= 1 else ""
    if kind == "tl_bounce" and o.meta.get("tl_level") is not None:
        return "tl_bounce"
    if o.meta.get("line") is not None and o.meta.get("edges") is not None:
        return "patterns"
    return None


def _trend_at(data: MarketData, tfs: list[str], fast: int, slow: int) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Mỗi khung: (giờ đóng, chiều EMA nhanh/chậm +1/−1/0) — cùng quy tắc bộ lọc EMA H4 của bot."""
    out = {}
    for tf in tfs:
        df = data.frame(tf)
        c = df["close"]
        f, s = ind.ema(c, fast), ind.ema(c, slow)
        trend = np.where((c > s) & (f > s), 1, np.where((c < s) & (f < s), -1, 0))
        trend = np.where(np.arange(len(df)) >= slow, trend, 0)
        out[tf] = (_utc(df["close_time"]), trend)
    return out


def annotate(orders: list[Order], data: MarketData, ctx: Context, book: ZoneBook | None, mtf: dict | None
             ) -> list[Order]:
    """Ghi meta `conf` = {group, families, n, mtf, frames} cho lệnh bật trendline / phá mẫu hình."""
    trends = _trend_at(data, mtf["tfs"], mtf["fast"], mtf["slow"]) if mtf else {}
    out = []
    for o in orders:
        group = _group(o)
        if group is None:
            out.append(o)
            continue
        d = int(o.direction)
        price = o.meta["tl_level"] if group == "tl_bounce" else o.meta["line"]
        fams = families_at(ctx, o.time, d * MEASURED[group], float(price), book,
                           ("tl",) if group == "tl_bounce" else ())
        ts = _utc(o.time)
        frames = {}
        for tf, (times, trend) in trends.items():
            k = int(np.searchsorted(times, ts, side="right")) - 1
            frames[tf] = int(trend[k]) if k >= 0 else 0
        conf = {"group": group, "families": fams, "n": len(fams), "frames": frames,
                "mtf": bool(frames) and all(v == d for v in frames.values())}
        out.append(dataclasses.replace(o, meta={**o.meta, "conf": conf}))
    return out


def apply_confluence(orders: list[Order], data: MarketData, cfg: dict, ctx: Context, book: ZoneBook | None
                     ) -> list[Order]:
    """C1: bỏ lệnh thiếu hợp lưu (`require`: {nhóm: số loại tối thiểu}); đồng thuận khung (`mtf.mode`: measure |
    block | risk → hệ số rủi ro `mtf.risk` khi không đồng thuận)."""
    marked = annotate(orders, data, ctx, book, cfg.get("mtf"))
    need = cfg.get("require") or {}
    mode = (cfg.get("mtf") or {}).get("mode", "measure")
    out = []
    for o in marked:
        conf = o.meta.get("conf")
        if conf is None or conf["group"] not in MEASURED:  # lệnh không được chấm (vd lệnh C2 tự ghi conf)
            out.append(o)
            continue
        if conf["n"] < need.get(conf["group"], 0):
            continue
        if not conf["mtf"] and mode == "block":
            continue
        if not conf["mtf"] and mode == "risk":
            o = dataclasses.replace(o, risk_scale=o.risk_scale * cfg["mtf"]["risk"],
                                    reasons=(*o.reasons, "các khung chưa đồng thuận: rủi ro giảm"))
        out.append(o)
    return out


# ---------- C2: vào lệnh tại cụm mức có ≥ min_families loại ----------

def _best_cluster(levels: list[tuple[str, float, float]], touched: list[int], tol: float, d: int
                  ) -> tuple[list[tuple[str, float, float]], tuple[str, float, float]] | None:
    """Mức chạm có nhiều loại trùng nhất (hoà: mức gần giá nhất) → (các mức trong cụm, mức neo)."""
    best = None
    for i in touched:
        anchor = levels[i]
        members = [x for x in levels if _gap(x, anchor) <= tol]
        n = len({f for f, _, _ in members})
        key = (n, anchor[2] if d == 1 else -anchor[1])  # hoà: BUY mép trên cao nhất, SELL mép dưới thấp nhất
        if best is None or key > best[0]:
            best = (key, members, anchor)
    return None if best is None else (best[1], best[2])


def confluence_entries(data: MarketData, cfg: dict, code: str, book: ZoneBook | None = None,
                       since: pd.Timestamp | None = None) -> list[Order]:
    ctx = context(data, cfg["factors"])
    tf = cfg["trigger_tf"]
    df = data.frame(tf)
    o, h, l, c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    atr = ind.atr(df, cfg["factors"]["atr"]).to_numpy(float)
    times = _utc(df["close_time"])
    start = 1 if since is None else max(1, int(np.searchsorted(times, _utc(since), side="right")))
    candles = set(cfg.get("candles") or ("engulfing", "pin_bar"))
    last: dict[int, tuple[int, float]] = {}
    orders: list[Order] = []
    for k in range(start, len(df)):
        if not np.isfinite(atr[k]):
            continue
        for d in (1, -1):
            kind = _candle(o, h, l, c, k, d, cfg["trigger"])
            if kind not in candles:
                continue
            j = ctx.index(times[k])
            tol = ctx.tol(j)
            if not np.isfinite(tol):
                continue
            touch = cfg["touch_atr"] * atr[k]
            far = l[k] if d == 1 else h[k]
            lo, hi = (far - touch - tol, c[k] + tol) if d == 1 else (c[k] - tol, far + touch + tol)
            levels = ctx.levels(j, times[k], d, lo, hi, book)
            near = [x[2] if d == 1 else x[1] for x in levels]  # mép phía giá đến (BUY: mép trên)
            touched = [i for i, e in enumerate(near)
                       if (far - e) * d <= touch and (c[k] - e) * d > 0 and (c[k - 1] - e) * d > 0]
            if not touched:
                continue
            members, anchor = _best_cluster(levels, touched, tol, d)
            fams = sorted({f for f, _, _ in members})
            if len(fams) < cfg["min_families"]:
                continue
            level = anchor[2] if d == 1 else anchor[1]
            prev = last.get(d)
            if prev is not None and j - prev[0] <= cfg["cooldown_bars"] and abs(level - prev[1]) <= tol:
                continue
            edge = min(x[1] for x in members) if d == 1 else max(x[2] for x in members)
            sl = (min(far, edge) if d == 1 else max(far, edge)) - d * cfg["sl_buffer_atr"] * atr[k]
            dist = (c[k] - sl) * d
            if not (0 < dist <= cfg["max_sl_atr"] * ctx.atr[j]):
                continue
            last[d] = (j, level)
            direction = Direction.BUY if d == 1 else Direction.SELL
            t = df["close_time"].iat[k]
            detail = ", ".join(f"{f} {a:.2f}" + (f"–{b:.2f}" if b > a else "") for f, a, b in members)
            orders.append(Order(
                f"{code}:confluence@{tf}:{t:%Y%m%d%H%M}:{direction.name}", t, direction, MARKET, sl_dist=float(dist),
                reasons=(f"hợp lưu {len(fams)} loại tại {level:.2f} ({ctx.tf}): {detail}", f"nến {kind} {tf}"),
                meta={"tf": tf, "kind": "confluence", "entry": float(c[k]), "prev_close": float(c[k - 1]),
                      "trail_tf": cfg.get("trail_tf") or ctx.tf, "level": float(level),
                      "conf": {"group": "confluence", "families": fams, "n": len(fams)},
                      "breakout_time": str(df["time"].iat[k])}))
    return sorted(orders, key=lambda x: x.time)
