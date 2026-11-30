"""Đảo chiều tại vùng hỗ trợ/kháng cự mạnh khung lớn (W1/D1) — quy tắc xác định, không nhìn trước.

1. Vùng: cụm swing W1/D1 (playbook/sr_zones.build_book, cấu hình `zones`), chỉ dùng vùng đã biết tại thời điểm nến đóng.
2. Chạm vùng: nến khung vào lệnh (H4/H1) chạm vùng từ phía xu hướng đang tới (nến trước đóng ngoài vùng) → mở setup
   chờ tối đa `window` nến; vùng gần giá nhất. BUY tại hỗ trợ (giá đi xuống chạm), SELL tại kháng cự.
3. Huỷ: nến đóng xuyên qua cạnh xa của vùng quá `invalid_atr` × ATR.
4. Xác nhận (`confirm`):
   - `rejection`: nến pin bar / engulfing đúng chiều đóng cửa ra ngoài cạnh gần của vùng;
   - `sweep`: giá đã đâm qua cạnh xa của vùng (quét thanh khoản) rồi một nến đúng chiều đóng cửa trở lại trên cạnh xa;
   - `choch`: nến đóng cửa vượt đỉnh (BUY) / đáy (SELL) swing gần nhất đã xác nhận lúc chạm vùng (đổi tính chất).
5. Vào lệnh: market ở giá đóng nến xác nhận; SL = cực trị từ lúc chạm (hoặc cạnh xa vùng, lấy xa hơn) ∓ `sl_buffer_atr`;
   bỏ nếu SL xa hơn `max_sl_atr` × ATR. Mỗi chiều nghỉ `cooldown_bars` nến sau một lệnh.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.orders import MARKET, Order
from playbook.retest import Frame, _trigger
from playbook.sr_zones import ZoneBook, build_book

CONFIRMS = ("rejection", "sweep", "choch")


def _touch(f: Frame, k: int, d: int, zones: np.ndarray) -> int | None:
    """Vùng (gần nhất) mà nến k chạm từ phía trên (BUY, hỗ trợ) / dưới (SELL, kháng cự); nến trước đóng ngoài vùng."""
    near = zones[:, 1] if d == 1 else zones[:, 0]
    prev_out = (f.c[k - 1] - near) * d > 0
    reached = ((f.l[k] if d == 1 else f.h[k]) - near) * d <= 0
    hit = np.flatnonzero(prev_out & reached)
    return int(hit[np.argmax(near[hit] * d)]) if len(hit) else None


def _last_swing(pivots: np.ndarray, swing: int, k: int) -> int | None:
    known = pivots[pivots + swing <= k]
    return int(known[-1]) if len(known) else None


def _confirmed(mode: str, f: Frame, j: int, d: int, near: float, far: float, extreme: float, level: float | None,
               trigger: dict) -> str | None:
    c, o = f.c[j], f.o[j]
    if mode == "rejection":
        kind = _trigger(f, j, d, trigger)
        return kind if kind and (c - near) * d > 0 else None
    if mode == "sweep":
        return "sweep" if (extreme - far) * d < 0 and (c - far) * d > 0 and (c - o) * d > 0 else None
    if mode == "choch":
        return "choch" if level is not None and (c - level) * d > 0 else None
    raise ValueError(f"confirm không hỗ trợ: {mode}")


def _scan(df: pd.DataFrame, tf: str, book: ZoneBook, cfg: dict, code: str, since: pd.Timestamp | None) -> list[Order]:
    f = Frame.of(df)
    atr = ind.atr(df, cfg["atr"]).to_numpy(float)
    highs, lows = ind.fractal_swings(df, cfg["swing"], cfg["swing"])
    swing_hi, swing_lo = np.flatnonzero(highs), np.flatnonzero(lows)
    mode = cfg["confirm"]
    first = 1 if since is None else max(1, int(df["close_time"].searchsorted(since, side="right")) - cfg["window"])
    orders: list[Order] = []
    for d in (1, -1):
        setup: dict | None = None
        cooldown_until = -1
        for k in range(1, len(df)):
            a = atr[k]
            if not np.isfinite(a):
                continue
            if setup is None:
                if k < first or k < cooldown_until:
                    continue
                zones, _ = book.at(df["close_time"].iat[k])
                z = _touch(f, k, d, zones) if len(zones) else None
                if z is None:
                    continue
                lo, hi = zones[z]
                piv = _last_swing(swing_hi if d == 1 else swing_lo, cfg["swing"], k)
                level = None if piv is None else float((f.h if d == 1 else f.l)[piv])
                setup = {"k": k, "lo": float(lo), "hi": float(hi), "extreme": f.l[k] if d == 1 else f.h[k], "level": level}
            near, far = (setup["hi"], setup["lo"]) if d == 1 else (setup["lo"], setup["hi"])
            setup["extreme"] = min(setup["extreme"], f.l[k]) if d == 1 else max(setup["extreme"], f.h[k])
            if (f.c[k] - far) * d < -cfg["invalid_atr"] * a or k - setup["k"] >= cfg["window"]:
                setup = None
                continue
            kind = _confirmed(mode, f, k, d, near, far, setup["extreme"], setup["level"], cfg["trigger"])
            if kind is None:
                continue
            anchor = min(setup["extreme"], far) if d == 1 else max(setup["extreme"], far)
            sl = anchor - d * cfg["sl_buffer_atr"] * a
            dist = (f.c[k] - sl) * d
            t = df["close_time"].iat[k]
            zone = (setup["lo"], setup["hi"])
            setup = None
            if not (0 < dist <= cfg["max_sl_atr"] * a) or (since is not None and t <= since):
                continue
            cooldown_until = k + cfg["cooldown_bars"]
            direction = Direction.BUY if d == 1 else Direction.SELL
            name = f"sr_rev_{mode}"
            orders.append(Order(
                f"{code}:{name}@{tf}:{t:%Y%m%d%H%M}:{direction.name}", t, direction, MARKET, sl_dist=float(dist),
                reasons=(f"{name} {tf}: {kind} tại vùng {'hỗ trợ' if d == 1 else 'kháng cự'} khung lớn "
                         f"{zone[0]:.2f}–{zone[1]:.2f}",),
                meta={"tf": tf, "kind": name, "entry": float(f.c[k]), "zone": [zone[0], zone[1]],
                      "breakout_time": str(df["time"].iat[k])}))
    return orders


def sr_reversal(data: MarketData, cfg: dict, code: str, since: pd.Timestamp | None = None) -> list[Order]:
    book = build_book(data, cfg["zones"])
    orders = [o for tf in cfg["timeframes"] for o in _scan(data.frame(tf), tf, book, cfg, code, since)]
    return sorted(orders, key=lambda o: o.time)
