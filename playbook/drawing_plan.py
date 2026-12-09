"""Phương án trade từ nét vẽ tay trên chart chính — chỉ đề xuất, người dùng duyệt; bot không tự vào lệnh theo nét vẽ.

Nét vẽ (journal/reviews.db, scope `chart:<symbol>`): trendline (2 điểm), vùng (2 góc), đường ngang (1 điểm), mức Vào/SL/TP.
Mỗi nét tính trên khung người dùng vẽ (`tf` của nét; nét cũ chưa ghi khung → `default_tf`), toạ độ theo chỉ số nến như
chart (đường thẳng trên trục nến, bỏ khoảng nghỉ cuối tuần). Quy tắc xác định (tham số `web.drawing_plans`):
- Trendline: giá trên đường → đường là hỗ trợ, dưới → kháng cự.
  · Bật (`tl_bounce`, theo vai trò): nến chạm đường (cách ≤ touch_atr × ATR) rồi đóng cửa ngoài đường, thân cùng chiều →
    vào ở giá đóng cửa; SL cách đường line_sl_atr × ATR. Đóng cửa xuyên đường quá break_atr × ATR trước đó → huỷ.
  · Phá (`tl_break`, ngược vai trò): nến đóng cửa vượt đường quá break_atr × ATR → vào; SL cách đường line_sl_atr × ATR.
- Vùng / đường ngang: vùng dưới giá = hỗ trợ, trên giá = kháng cự, giá trong vùng → chỉ hai kịch bản phá.
  · Bật (`zone_bounce`): nến chạm mép gần rồi đóng cửa ra khỏi vùng về phía giá, thân cùng chiều; SL ngoài mép xa
    zone_sl_atr × ATR. Đóng cửa vượt mép xa quá break_atr × ATR trước đó → huỷ.
  · Phá (`zone_break`): đóng cửa vượt mép xa quá break_atr × ATR; SL ngoài mép kia của vùng zone_sl_atr × ATR.
- Mức Vào/SL/TP (`levels`): phương án của người dùng — chiều theo phía của SL; khớp khi giá chạm mức vào.
TP: mép gần của vùng S/R kế tiếp phía trước (vùng cứng của bot + vùng/đường ngang người vẽ) lùi tp_buffer_atr × ATR;
không có vùng → fallback_rr × rủi ro.
Theo dõi kết quả (`track`): chỉ dùng nến mở sau lúc lập phương án (không nhìn trước); chưa kích hoạt sau expire_bars nến
→ hết hạn; đã vào: SL và TP cùng nến → tính SL; giữ quá max_hold_bars nến → thoát ở giá đóng cửa.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from core.timeframes import TF_MINUTES
from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.sr_zones import weekly

B, S = Direction.BUY, Direction.SELL
LEVEL_TAGS = ("entry", "sl", "tp")
RESOLVED = ("win", "loss", "timeout")


# ---------- nét vẽ → khung / chỉ số nến ----------
def frame_for(data: MarketData, tf: str) -> tuple[str, pd.DataFrame]:
    """Khung để tính nét vẽ: đúng khung vẽ nếu có; W1 gộp từ D1; khung nhỏ hơn khung gốc → khung gốc."""
    if tf in data.frames:
        return tf, data.frame(tf)
    if tf == "W1":
        return tf, weekly(data.frame("D1"))
    return data.base, data.frame(data.base)


def _seconds(df: pd.DataFrame) -> np.ndarray:
    return (pd.DatetimeIndex(df["time"]).as_unit("ns").asi8 // 1_000_000_000).astype(float)


def logical(times: np.ndarray, t: float, step: float) -> float:
    """Thời điểm (UTC giây) → chỉ số nến có phần lẻ, ngoại suy theo `step` ngoài hai đầu (như lib/drawing.timeToLogical)."""
    n = len(times)
    if t <= times[0]:
        return (t - times[0]) / step
    if t >= times[-1]:
        return n - 1 + (t - times[-1]) / step
    j = int(np.searchsorted(times, t, side="right")) - 1
    return j + (t - times[j]) / (times[j + 1] - times[j])


@dataclass(frozen=True)
class Line:
    i1: float
    p1: float
    i2: float
    p2: float

    @property
    def slope(self) -> float:
        return (self.p2 - self.p1) / (self.i2 - self.i1) if self.i2 != self.i1 else 0.0

    def value(self, i: float) -> float:
        return self.p1 + self.slope * (i - self.i1)


def drawn_line(shape: dict, df: pd.DataFrame, tf: str) -> Line:
    a, b = sorted(shape["points"][:2], key=lambda p: p["t"])
    times, step = _seconds(df), TF_MINUTES[tf] * 60
    return Line(logical(times, a["t"], step), a["p"], logical(times, b["t"], step), b["p"])


def drawn_zone(shape: dict) -> tuple[float, float]:
    prices = [p["p"] for p in shape["points"]]
    return min(prices), max(prices)


def shape_tf(shape: dict, default: str) -> str:
    return shape.get("tf") or default


# ---------- phương án ----------
@dataclass(frozen=True)
class Plan:
    key: str            # ổn định khi nét vẽ không đổi: id nét + loại + chiều + băm toạ độ
    shape_id: str
    kind: str           # tl_bounce | tl_break | zone_bounce | zone_break | levels
    tf: str
    direction: Direction
    level: float        # mức kích hoạt ở nến kế tiếp (giá trị đường / mép vùng / mức vào)
    entry: float        # giá vào ước tính (bật: ở đường / mép gần; phá: mức phá; levels: mức vào)
    sl: float
    tp: float
    atr: float
    facts: dict = field(default_factory=dict)
    shapes: tuple[dict, ...] = ()   # nét vẽ gốc (lưu để theo dõi kết quả về sau)

    @property
    def risk(self) -> float:
        return (self.entry - self.sl) * int(self.direction)

    @property
    def rr(self) -> float | None:
        return (self.tp - self.entry) * int(self.direction) / self.risk if self.risk > 0 else None


def _key(shapes: list[dict], kind: str, d: Direction) -> str:
    geo = json.dumps([[s.get("tf"), s.get("tag"), [[p["t"], round(p["p"], 2)] for p in s["points"]]] for s in shapes])
    return f"{shapes[0]['id']}:{kind}:{d.name}:{hashlib.md5(geo.encode()).hexdigest()[:8]}"


def target(d: Direction, entry: float, sl: float, obstacles: np.ndarray, atr: float, dc: dict) -> tuple[float, dict]:
    """TP = mép gần của vùng cản kế tiếp phía trước lùi `tp_buffer_atr` × ATR; không có → `fallback_rr` × rủi ro."""
    if len(obstacles):
        near = obstacles[:, 0] if d == B else obstacles[:, 1]
        ahead = (near - entry) * int(d) > 0
        if ahead.any():
            i = int(np.flatnonzero(ahead)[np.argmin(np.abs(near[ahead] - entry))])
            tp = float(near[i] - int(d) * dc["tp_buffer_atr"] * atr)
            if (tp - entry) * int(d) > 0:
                return tp, {"basis": "zone", "zone": [float(obstacles[i, 0]), float(obstacles[i, 1])]}
    return float(entry + dc["fallback_rr"] * (entry - sl)), {"basis": "rr"}


def _touches(df: pd.DataFrame, swing: int, start: int, hit) -> list[int]:
    """Đỉnh/đáy swing đã xác nhận từ nến `start` thoả `hit(chỉ số, giá, là đỉnh)`."""
    is_high, is_low = ind.fractal_swings(df, swing, swing)
    h, lo = df["high"].to_numpy(float), df["low"].to_numpy(float)
    out = []
    for i in range(max(0, start), len(df)):
        if (is_high[i] and hit(i, h[i], True)) or (is_low[i] and hit(i, lo[i], False)):
            out.append(i)
    return out


def line_plans(shape: dict, df: pd.DataFrame, tf: str, obstacles: np.ndarray, dc: dict) -> list[Plan]:
    if len(df) < 2 or len(shape["points"]) < 2:
        return []
    a = float(ind.atr(df, dc["atr"]).iat[-1])
    if not np.isfinite(a) or a <= 0:
        return []
    line = drawn_line(shape, df, tf)
    k, c = len(df), df["close"].to_numpy(float)
    role = 1 if c[-1] >= line.value(k - 1) else -1   # +1: đường nằm dưới giá = hỗ trợ
    tol = dc["touch_atr"] * a
    side_low = role > 0
    touches = _touches(df, dc["swing"], math.floor(min(line.i1, line.i2)),
                       lambda i, p, high: high != side_low and abs(p - line.value(i)) <= tol)
    since = max(0, math.ceil(max(line.i1, line.i2)))
    crossed = int(((c[since:] - np.array([line.value(i) for i in range(since, k)])) * -role > dc["break_atr"] * a).sum())
    nxt = line.value(k)
    facts = {"role": role, "touches": touches, "slope": line.slope, "line": nxt, "crossed": crossed,
             "anchors": [line.i1, line.i2]}
    out = []
    for kind, d, level in (("tl_bounce", Direction(role), nxt), ("tl_break", Direction(-role), nxt - role * dc["break_atr"] * a)):
        sl = nxt - int(d) * dc["line_sl_atr"] * a
        tp, basis = target(d, level, sl, obstacles, a, dc)
        out.append(Plan(_key([shape], kind, d), shape["id"], kind, tf, d, float(level), float(level), float(sl), tp, a,
                        {**facts, "tp": basis}, (shape,)))
    return out


def zone_plans(shape: dict, df: pd.DataFrame, tf: str, obstacles: np.ndarray, dc: dict) -> list[Plan]:
    if len(df) < 2:
        return []
    a = float(ind.atr(df, dc["atr"]).iat[-1])
    if not np.isfinite(a) or a <= 0:
        return []
    lo, hi = drawn_zone(shape)
    close = float(df["close"].iat[-1])
    role = 1 if close > hi else -1 if close < lo else 0   # +1 hỗ trợ (vùng dưới giá), −1 kháng cự, 0 giá trong vùng
    tol = dc["touch_atr"] * a
    start = math.floor(logical(_seconds(df), min(p["t"] for p in shape["points"]), TF_MINUTES[tf] * 60))
    touches = _touches(df, dc["swing"], start, lambda i, p, high: lo - tol <= p <= hi + tol)
    facts = {"role": role, "touches": touches, "low": lo, "high": hi}
    others = obstacles[~((np.abs(obstacles[:, 0] - lo) < 1e-9) & (np.abs(obstacles[:, 1] - hi) < 1e-9))] \
        if len(obstacles) else obstacles
    buf, brk = dc["zone_sl_atr"] * a, dc["break_atr"] * a
    scenarios = []
    if role:
        d = Direction(role)
        near, far = (hi, lo) if role > 0 else (lo, hi)
        scenarios.append(("zone_bounce", d, near, far - role * buf))
        scenarios.append(("zone_break", Direction(-role), far - role * brk, near + role * buf))
    else:
        scenarios += [("zone_break", B, hi + brk, lo - buf), ("zone_break", S, lo - brk, hi + buf)]
    out = []
    for kind, d, level, sl in scenarios:
        tp, basis = target(d, level, sl, others, a, dc)
        out.append(Plan(_key([shape], kind, d), shape["id"], kind, tf, d, float(level), float(level), float(sl), tp, a,
                        {**facts, "tp": basis}, (shape,)))
    return out


def levels_plan(shapes: list[dict], df: pd.DataFrame, tf: str, obstacles: np.ndarray, dc: dict) -> Plan | None:
    at = {s["tag"]: s["points"][0]["p"] for s in shapes}
    e, s = at.get("entry"), at.get("sl")
    if e is None or s is None or e == s or len(df) < 2:
        return None
    a = float(ind.atr(df, dc["atr"]).iat[-1])
    d = B if e > s else S
    tp, basis = (at["tp"], {"basis": "user"}) if at.get("tp") is not None and (at["tp"] - e) * int(d) > 0 \
        else target(d, e, s, obstacles, a, dc)
    close = float(df["close"].iat[-1])
    ordered = sorted(shapes, key=lambda x: LEVEL_TAGS.index(x["tag"]))
    return Plan(_key(ordered, "levels", d), "levels", "levels", tf, d, float(e), float(e), float(s), float(tp), a,
                {"tp": basis, "mode": "limit" if (e - close) * int(d) < 0 else "stop", "user_tp": at.get("tp")},
                tuple(ordered))


def plans(shapes: list[dict], data: MarketData, bot_zones: np.ndarray, dc: dict) -> list[Plan]:
    """Mọi phương án từ nét vẽ hiện có. Vùng cản cho TP = vùng cứng của bot + vùng/đường ngang người vẽ."""
    drawn = [[*drawn_zone(s)] for s in shapes if s["kind"] in ("zone", "hline")]
    obstacles = np.array([*bot_zones.tolist(), *drawn], float).reshape(-1, 2)
    out: list[Plan] = []
    for s in shapes:
        if s["kind"] not in ("trend", "zone", "hline"):
            continue
        tf, df = frame_for(data, shape_tf(s, dc["default_tf"]))
        out += (line_plans if s["kind"] == "trend" else zone_plans)(s, df, tf, obstacles, dc)
    levels = [s for s in shapes if s["kind"] == "level" and s.get("tag") in LEVEL_TAGS]
    if levels:
        tf, df = frame_for(data, shape_tf(levels[0], dc["default_tf"]))
        plan = levels_plan(levels, df, tf, obstacles, dc)
        if plan is not None:
            out.append(plan)
    return out


# ---------- theo dõi kết quả ----------
@dataclass(frozen=True)
class Outcome:
    status: str                       # pending | open | win | loss | timeout | expired | invalidated
    entry_time: pd.Timestamp | None = None
    entry: float | None = None
    sl: float | None = None
    exit_time: pd.Timestamp | None = None
    exit: float | None = None
    r: float | None = None
    note: str = ""


def _trigger(kind: str, d: int, k: int, bars: dict, geo: dict, dc: dict) -> tuple[str, float, float] | None:
    """Nến k: ("enter", giá vào, SL) / ("invalid", …) / None (chưa có gì)."""
    o, h, lo, c, a = (bars[x][k] for x in ("o", "h", "l", "c", "atr"))
    if not np.isfinite(a):
        return None
    tol, brk = dc["touch_atr"] * a, dc["break_atr"] * a
    body = (c - o) * d > 0
    if kind in ("tl_bounce", "tl_break"):
        v = geo["line"].value(k)
        sl = v - d * dc["line_sl_atr"] * a
        if kind == "tl_break":
            return ("enter", c, sl) if (c - v) * d > brk else None
        if (v - c) * d > brk:
            return "invalid", c, sl
        touched = (lo <= v + tol) if d > 0 else (h >= v - tol)
        return ("enter", c, sl) if touched and (c - v) * d > 0 and body else None
    if kind in ("zone_bounce", "zone_break"):
        low, high = geo["zone"]
        near, far = (high, low) if d > 0 else (low, high)   # bật: mép gần phía giá / phá: mép theo chiều phá
        if kind == "zone_break":
            edge, back = (high, low) if d > 0 else (low, high)
            return ("enter", c, back - d * dc["zone_sl_atr"] * a) if (c - edge) * d > brk else None
        sl = far - d * dc["zone_sl_atr"] * a
        if (far - c) * d > brk:
            return "invalid", c, sl
        touched = (lo <= near + tol) if d > 0 else (h >= near - tol)
        return ("enter", c, sl) if touched and (c - near) * d > 0 and body else None
    e = geo["entry"]
    return ("enter", e, geo["sl"]) if lo <= e <= h else None


def track(kind: str, direction: int, shapes: list[dict], tp: float, df: pd.DataFrame, tf: str,
          created_at: pd.Timestamp, dc: dict) -> Outcome:
    """Kết quả phương án trên các nến khung `tf` mở từ `created_at` (nến đã đóng)."""
    times = pd.DatetimeIndex(df["time"])
    start = int(times.searchsorted(created_at, side="left"))
    if start >= len(df):
        return Outcome("pending")
    bars = {"o": df["open"].to_numpy(float), "h": df["high"].to_numpy(float), "l": df["low"].to_numpy(float),
            "c": df["close"].to_numpy(float), "atr": ind.atr(df, dc["atr"]).to_numpy(float)}
    if kind.startswith("tl_"):
        geo = {"line": drawn_line(shapes[0], df, tf)}
    elif kind.startswith("zone_"):
        geo = {"zone": drawn_zone(shapes[0])}
    else:
        at = {s["tag"]: s["points"][0]["p"] for s in shapes}
        geo = {"entry": at["entry"], "sl": at["sl"]}
    d = direction
    for k in range(start, len(df)):
        if k - start >= dc["expire_bars"]:
            return Outcome("expired", note=f"chưa kích hoạt sau {dc['expire_bars']} nến {tf}")
        hit = _trigger(kind, d, k, bars, geo, dc)
        if hit is None:
            continue
        what, entry, sl = hit
        if what == "invalid":
            return Outcome("invalidated", exit_time=times[k], exit=float(entry), note="đóng cửa xuyên qua trước khi bật")
        risk = (entry - sl) * d
        if risk <= 0 or (tp - entry) * d <= 0:
            return Outcome("invalidated", entry_time=times[k], entry=float(entry), note="giá vào đã vượt TP / SL sai phía")
        return _manage(kind, d, k, float(entry), float(sl), tp, bars, times, dc)
    return Outcome("pending")


def _manage(kind: str, d: int, k: int, entry: float, sl: float, tp: float, bars: dict, times: pd.DatetimeIndex,
            dc: dict) -> Outcome:
    """Đã vào ở nến k: SL/TP từ nến sau (mức Vào chạm trong nến: xét SL ngay nến đó), SL trước nếu cùng nến."""
    risk = (entry - sl) * d
    first = k if kind == "levels" else k + 1
    opened = {"entry_time": times[k], "entry": entry, "sl": sl}
    for j in range(first, len(bars["c"])):
        h, lo, c = bars["h"][j], bars["l"][j], bars["c"][j]
        if (lo <= sl) if d > 0 else (h >= sl):
            return Outcome("loss", **opened, exit_time=times[j], exit=sl, r=-1.0)
        if j > k and ((h >= tp) if d > 0 else (lo <= tp)):
            return Outcome("win", **opened, exit_time=times[j], exit=tp, r=(tp - entry) * d / risk)
        if j - k >= dc["max_hold_bars"]:
            return Outcome("timeout", **opened, exit_time=times[j], exit=float(c), r=(c - entry) * d / risk)
    return Outcome("open", **opened)
