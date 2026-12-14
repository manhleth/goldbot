"""Chỉ báo SMC cho nút "SMC" trên chart chính — CHỈ HIỂN THỊ, bot không dùng (phương pháp ONE không đổi).

Tính trên nến ĐÃ ĐÓNG của khung chart đang xem (cấu hình `web.smc`), dùng lại các module `structure/`:
- Cấu trúc: BOS / CHoCH của cấu trúc lớn (`swing`, fractal lớn) và nhỏ (`internal`); nến ĐÓNG CỬA phá swing gần nhất —
  cùng chiều xu hướng swing = BOS, ngược chiều = CHoCH (structure/breaks.py).
- Đỉnh/đáy mạnh – yếu + vùng giá (dealing range) theo lần phá cấu trúc lớn gần nhất: phá lên → đáy của nhịp tạo cú phá
  (từ swing bị phá tới nến phá) = Strong Low, đỉnh cao nhất từ đó tới nay = Weak High; phá xuống đối xứng.
  Premium = nửa trên range, Discount = nửa dưới, EQ = 50%; OTE = vùng hồi `ote` (62–79%) tính từ đỉnh (range tăng) hoặc
  từ đáy (range giảm). Giá đã ĐÓNG CỬA qua đỉnh/đáy mạnh mà cấu trúc lớn chưa ghi nhận cú phá → `broken` (range hết ý
  nghĩa, giao diện chỉ còn hai mức, ẩn Premium/Discount/OTE).
- EQH / EQL: hai đỉnh (đáy) swing liên tiếp chênh ≤ `equal_atr` × ATR; trạng thái sau đỉnh/đáy thứ hai: `swept` (râu vượt,
  đóng cửa quay lại), `broken` (đóng cửa vượt), `active` (chưa chạm).
- Quét thanh khoản: lần đầu râu nến vượt một đỉnh/đáy swing nhỏ rồi đóng cửa quay lại (đóng cửa vượt luôn = phá, không phải quét).
- Breaker: order block (structure/order_block.py) bị đóng cửa xuyên qua → đổi vai, còn hiệu lực tới khi bị đóng cửa xuyên
  ngược lại.
- Mức thanh khoản: PDH/PDL (nến D1 đã đóng gần nhất), PWH/PWL (nến W1), đỉnh/đáy phiên Á gần nhất đã kết thúc (`session`).
Chỉ giữ điểm quan trọng (người dùng 2026-12-14: chart quá rối): cấu trúc lớn (`internal: null` = bỏ cấu trúc nhỏ),
`max_breaks` lần phá gần nhất; EQH/EQL CHƯA bị lấy gần giá nhất mỗi phía (`equal_each_side`); quét đỉnh/đáy cấu trúc lớn
gần nhất (`max_sweeps`); Breaker từ order block của cấu trúc lớn, gần giá nhất mỗi phía (`breakers_each_side`); đỉnh/đáy
phiên chỉ trên khung `session_tfs`.
Thời gian trả về = giây Unix UTC (giờ mở nến).
"""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from core.types import Direction
from structure.breaks import StructureBreak, find_breaks
from structure.liquidity import session_bounds
from structure.order_block import find_order_blocks
from structure.swings import Swing, find_swings, of_kind


def ts(value) -> int:
    return int(pd.Timestamp(value).timestamp())


# ---------- cấu trúc ----------
def structure(df: pd.DataFrame, swings: list[Swing], scope: str, limit: int) -> tuple[list[StructureBreak], list[dict]]:
    """(mọi lần phá, `limit` lần gần nhất dạng JSON)."""
    breaks = find_breaks(df, swings)
    times = df["time"]
    return breaks, [{"scope": scope, "kind": b.kind, "direction": b.direction.name, "level": b.level,
                     "from": ts(b.swing.time), "to": ts(times.iat[b.index])} for b in breaks[-limit:]]


def dealing_range(df: pd.DataFrame, breaks: list[StructureBreak], ote: list[float]) -> dict | None:
    """Đỉnh/đáy mạnh – yếu, Premium/Discount, OTE theo lần phá cấu trúc lớn gần nhất."""
    if not breaks:
        return None
    last = breaks[-1]
    high, low, close = (df[c].to_numpy(float) for c in ("high", "low", "close"))
    times = df["time"]
    start, brk = last.swing.index, last.index
    up = last.direction == Direction.BUY
    if up:  # đáy của nhịp tạo cú phá = mạnh, đỉnh cao nhất từ đó tới nay = yếu
        b = start + int(np.argmin(low[start:brk + 1]))
        t = start + int(np.argmax(high[start:]))
    else:
        t = start + int(np.argmax(high[start:brk + 1]))
        b = start + int(np.argmin(low[start:]))
    top, bottom = float(high[t]), float(low[b])
    after = close[brk + 1:]
    broken = bool((after < bottom).any() if up else (after > top).any())
    span = top - bottom
    if span <= 0:
        return None
    lo, hi = sorted(ote)
    zone = [top - hi * span, top - lo * span] if up else [bottom + lo * span, bottom + hi * span]
    return {"direction": last.direction.name, "start": ts(times.iat[min(t, b)]), "broken": broken,
            "top": {"price": top, "time": ts(times.iat[t]), "label": "Weak High" if up else "Strong High"},
            "bottom": {"price": bottom, "time": ts(times.iat[b]), "label": "Strong Low" if up else "Weak Low"},
            "equilibrium": bottom + span / 2, "ote": {"low": zone[0], "high": zone[1], "from": lo, "to": hi}}


# ---------- thanh khoản ----------
def _taken(high: np.ndarray, low: np.ndarray, close: np.ndarray, start: int, level: float, side: str
           ) -> tuple[str, int | None]:
    """Lần đầu giá vượt `level` từ nến `start`: ("swept" | "broken", vị trí) hoặc ("active", None)."""
    beyond = high[start:] > level if side == "high" else low[start:] < level
    if not beyond.any():
        return "active", None
    k = start + int(np.argmax(beyond))
    closed = close[k] > level if side == "high" else close[k] < level
    return ("broken" if closed else "swept"), k


def nearest_each_side(items: list[dict], price: float, n: int) -> list[dict]:
    """`n` mục gần giá nhất phía trên và phía dưới (mục chứa giá tính cả hai phía); mỗi mục có low/high hoặc level."""
    lo = lambda x: x.get("low", x.get("level"))  # noqa: E731
    hi = lambda x: x.get("high", x.get("level"))  # noqa: E731
    inside = [x for x in items if lo(x) <= price <= hi(x)]
    above = sorted((x for x in items if lo(x) > price), key=lambda x: lo(x) - price)[:n]
    below = sorted((x for x in items if hi(x) < price), key=lambda x: price - hi(x))[:n]
    return inside + above + below


def equal_levels(df: pd.DataFrame, swings: list[Swing], tol_atr: float) -> list[dict]:
    high, low, close = (df[c].to_numpy(float) for c in ("high", "low", "close"))
    atr, times = df["atr"].to_numpy(float), df["time"]
    out = []
    for side, name in (("high", "EQH"), ("low", "EQL")):
        same = of_kind(swings, side)
        for a, b in zip(same, same[1:]):
            tol = tol_atr * atr[b.index]
            if not np.isfinite(tol) or abs(a.price - b.price) > tol:
                continue
            level = max(a.price, b.price) if side == "high" else min(a.price, b.price)
            status, k = _taken(high, low, close, b.confirmed_index + 1, level, side)
            out.append({"kind": name, "side": side, "level": level, "a": {"t": ts(a.time), "p": a.price},
                        "b": {"t": ts(b.time), "p": b.price}, "status": status,
                        "end": ts(times.iat[k]) if k is not None else None, "index": b.index})
    out.sort(key=lambda x: x.pop("index"))
    return out


def sweeps(df: pd.DataFrame, swings: list[Swing], lookback: int, limit: int) -> list[dict]:
    """Lần đầu râu nến vượt đỉnh/đáy swing rồi đóng cửa quay lại, trong `lookback` nến cuối."""
    high, low, close = (df[c].to_numpy(float) for c in ("high", "low", "close"))
    times, first = df["time"], len(df) - lookback
    out = []
    for s in swings:
        status, k = _taken(high, low, close, s.confirmed_index + 1, s.price, s.kind)
        if status != "swept" or k < first:
            continue
        out.append({"direction": "SELL" if s.kind == "high" else "BUY", "level": s.price, "from": ts(s.time),
                    "time": ts(times.iat[k]), "extreme": float(high[k] if s.kind == "high" else low[k]), "k": k})
    out.sort(key=lambda x: x.pop("k"))
    return out[-limit:]


def breakers(df: pd.DataFrame, breaks: list[StructureBreak], ob_cfg: dict) -> list[dict]:
    """Order block bị đóng cửa xuyên → breaker đổi vai, còn hiệu lực (chưa bị xuyên ngược lại)."""
    close, times = df["close"].to_numpy(float), df["time"]
    out = []
    for ob in find_order_blocks(df, breaks, ob_cfg["min_move_atr"], ob_cfg["search_bars"]):
        after = close[ob.break_index + 1:]
        failed = after < ob.low if ob.direction == Direction.BUY else after > ob.high
        if not failed.any():
            continue
        k = ob.break_index + 1 + int(np.argmax(failed))
        rest = close[k + 1:]
        reclaimed = rest > ob.high if ob.direction == Direction.BUY else rest < ob.low
        if reclaimed.any():
            continue
        out.append({"direction": Direction(-int(ob.direction)).name, "low": ob.low, "high": ob.high, "start": ts(times.iat[k])})
    return out


def key_levels(frames: dict[str, pd.DataFrame], sessions: dict, session: str | None, now: pd.Timestamp
               ) -> list[dict]:
    """PDH/PDL, PWH/PWL (nến D1/W1 đã đóng gần nhất) và đỉnh/đáy phiên `session` gần nhất đã kết thúc."""
    out = []
    for tf, (hi_name, lo_name) in (("D1", ("PDH", "PDL")), ("W1", ("PWH", "PWL"))):
        df = frames.get(tf)
        done = df[df["close_time"] <= now] if df is not None else None
        if done is None or done.empty:
            continue
        row = done.iloc[-1]
        out += [{"name": hi_name, "price": float(row["high"]), "start": ts(row["time"])},
                {"name": lo_name, "price": float(row["low"]), "start": ts(row["time"])}]
    intraday = frames.get("M15")
    if session and intraday is not None and session in sessions["windows"]:
        tz = sessions["timezone"]
        day = now.tz_convert(tz).date()
        begin, finish = session_bounds(day, *sessions["windows"][session], tz)
        if finish > now:  # phiên hôm nay chưa xong → phiên hôm trước
            begin, finish = session_bounds(day - timedelta(days=1), *sessions["windows"][session], tz)
        local = intraday["time"].dt.tz_convert(tz)
        part = intraday[((local >= begin) & (local < finish)).to_numpy()]
        if len(part):
            label = session.capitalize()
            out += [{"name": f"{label} H", "price": float(part["high"].max()), "start": ts(begin)},
                    {"name": f"{label} L", "price": float(part["low"].min()), "start": ts(begin)}]
    return out


# ---------- gộp ----------
def smc_payload(frames: dict[str, pd.DataFrame], tf: str, cfg: dict, sessions: dict, now: pd.Timestamp) -> dict:
    df = frames[tf]
    df = df[df["close_time"] <= now].tail(cfg["max_bars"]).reset_index(drop=True)
    if len(df) < 4 * cfg["swing"]:
        return {"tf": tf, "error": "Chưa đủ nến"}
    price = float(df["close"].iat[-1])
    major = find_swings(df, cfg["swing"])
    major_breaks, marks = structure(df, major, "swing", cfg["max_breaks"])
    if cfg.get("internal"):
        marks += structure(df, find_swings(df, cfg["internal"]), "internal", cfg["max_breaks"])[1]
    equal = [e for e in equal_levels(df, find_swings(df, cfg["equal_swing"]), cfg["equal_atr"]) if e["status"] == "active"]
    session = cfg.get("session") if tf in (cfg.get("session_tfs") or []) else None
    return {
        "tf": tf,
        "structure": marks,
        "range": dealing_range(df, major_breaks, cfg["ote"]),
        "equal": nearest_each_side(equal, price, cfg["equal_each_side"]),
        "sweeps": sweeps(df, major, cfg["sweep_lookback"], cfg["max_sweeps"]),
        "breakers": nearest_each_side(breakers(df, major_breaks, cfg["order_block"]), price, cfg["breakers_each_side"]),
        "levels": key_levels(frames, sessions, session, now),
    }
