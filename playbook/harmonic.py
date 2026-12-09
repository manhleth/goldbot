"""Mô hình giá Harmonic (docs/knowledge/active-trading.md mục 2.6 — lớp học hè; đề xuất T8): Gartley, Dơi, Bướm, Cua, ABCD.

Dò trên khung `tf` bằng đỉnh/đáy swing đã xác nhận (fractal `swing` nến mỗi bên, xen kẽ đỉnh–đáy, cùng loại liền nhau giữ
điểm cực hơn). Mô hình tăng (mua ở D; giảm đối xứng): X đáy, A đỉnh, B đáy, C đỉnh. Tỉ lệ theo tài liệu, nới ± `tol`:
| Mô hình | AB/XA | BC/AB | D theo XA | CD/BC |
| Gartley | 0,618 | 0,382–0,886 | A − 0,786·XA | 1,272–1,618 |
| Dơi | 0,382–0,5 | 0,382–0,886 | A − 0,886·XA | 1,618–2,618 |
| Bướm | 0,786 | 0,382–0,886 | A − 1,27·XA | 1,618–2,618 |
| Cua | 0,382–0,618 | 0,382–0,886 | A − 1,618·XA | 2,24–3,618 |
| ABCD | — | 0,382–0,886 | D = C − AB (AB = CD) | — |
(Tài liệu ghi ABCD "BC 0,618, CD 1,272 BC, AB = CD" — ba điều kiện không cùng đúng được; dùng AB = CD + BC 0,382–0,886.)
Khi C được xác nhận: nếu giá chưa chạm D, đặt lệnh LIMIT tại D (hết hạn sau `max_bars` nến); SL = D lùi `sl_atr` × ATR
(tài liệu: "vài pip sau D"); TP = D + 0,618 × (A − D) (cố định, không gồng); đóng sau `max_hold_bars` nến.
Nhóm `harmonic` (suất riêng), không qua học kinh nghiệm; chiều lọc theo xu hướng EMA của bot như lệnh chính.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.timeframes import TF_MINUTES
from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.orders import LIMIT, Order

PATTERNS = {  # AB/XA, BC/AB, D theo XA, CD/BC
    "gartley": ((0.618, 0.618), (0.382, 0.886), 0.786, (1.272, 1.618)),
    "bat": ((0.382, 0.5), (0.382, 0.886), 0.886, (1.618, 2.618)),
    "butterfly": ((0.786, 0.786), (0.382, 0.886), 1.27, (1.618, 2.618)),
    "crab": ((0.382, 0.618), (0.382, 0.886), 1.618, (2.24, 3.618)),
}


def zigzag(df: pd.DataFrame, n: int) -> list[tuple[int, int, float]]:
    """(vị trí, +1 đỉnh / −1 đáy, giá) xen kẽ, theo thứ tự thời gian; chỉ swing đã có đủ n nến phải."""
    is_high, is_low = ind.fractal_swings(df, n, n)
    h, l = df["high"].to_numpy(float), df["low"].to_numpy(float)
    pts = sorted([(int(i), 1, float(h[i])) for i in np.flatnonzero(is_high)] +
                 [(int(i), -1, float(l[i])) for i in np.flatnonzero(is_low)])
    out: list[tuple[int, int, float]] = []
    for p in pts:
        if out and out[-1][1] == p[1]:
            if (p[2] - out[-1][2]) * p[1] > 0:
                out[-1] = p
            continue
        out.append(p)
    return out


def _within(x: float, rng: tuple[float, float], tol: float) -> bool:
    return rng[0] * (1 - tol) <= x <= rng[1] * (1 + tol)


def harmonic(data: MarketData, cfg: dict, code: str, since: pd.Timestamp | None = None) -> list[Order]:
    tf, n, tol = cfg["tf"], cfg["swing"], cfg.get("tol", 0.05)
    df = data.frame(tf)
    h, l = df["high"].to_numpy(float), df["low"].to_numpy(float)
    atr = ind.atr(df, cfg.get("atr", 14)).to_numpy(float)
    zz = zigzag(df, n)
    kinds = cfg.get("kinds") or [*PATTERNS, "abcd"]
    orders: list[Order] = []
    for idx in range(3, len(zz)):
        c_i, c_type, C = zz[idx]
        d = c_type  # C là đỉnh → mô hình tăng (mua ở D thấp hơn); C là đáy → mô hình giảm
        ready = c_i + n  # nến xác nhận C
        if ready >= len(df) or not np.isfinite(atr[ready]):
            continue
        t_ready = df["close_time"].iat[ready]
        if since is not None and t_ready <= since:
            continue
        b_i, _, B = zz[idx - 1]
        a_i, _, A = zz[idx - 2]
        cand = []
        ab = (A - B) * d  # độ dài AB (dương)
        bc = (C - B) * d
        if ab <= 0 or bc <= 0 or (C - A) * d >= 0:
            continue
        if idx >= 4:
            x_i, _, X = zz[idx - 3]
            xa = (A - X) * d
            if xa > 0:
                for name in kinds:
                    if name not in PATTERNS:
                        continue
                    ab_xa, bc_ab, d_xa, cd_bc = PATTERNS[name]
                    if not (_within(ab / xa, ab_xa, tol) and _within(bc / ab, bc_ab, tol)):
                        continue
                    D = A - d * d_xa * xa
                    cd = (C - D) * d
                    if cd > 0 and _within(cd / bc, cd_bc, tol):
                        cand.append((name, D))
        if "abcd" in kinds and _within(bc / ab, (0.382, 0.886), tol):
            cand.append(("abcd", C - d * ab))  # sau XABCD: mô hình cụ thể hơn được ưu tiên
        if not cand:
            continue
        seg_lo, seg_hi = l[c_i:ready + 1].min(), h[c_i:ready + 1].max()
        for name, D in cand:
            reached = (seg_lo <= D) if d == 1 else (seg_hi >= D)
            if reached:
                continue  # giá đã tới D trước khi C được xác nhận
            a_atr = atr[ready]
            sl = D - d * cfg["sl_atr"] * a_atr
            tp = D + d * 0.618 * abs(A - D)
            direction = Direction.BUY if d == 1 else Direction.SELL
            expiry = df["close_time"].iat[min(ready + cfg["max_bars"], len(df) - 1)]
            orders.append(Order(
                f"{code}:harmonic_{name}@{tf}:{t_ready:%Y%m%d%H%M}:{direction.name}", t_ready, direction, LIMIT,
                price=float(D), sl=float(sl), tp=float(tp), expiry=expiry,
                max_hold=pd.Timedelta(minutes=TF_MINUTES[tf] * cfg["max_hold_bars"]),
                risk_scale=cfg.get("risk_mult", 1.0),
                reasons=(f"Harmonic {name} {tf}: D {D:.2f}, TP 0,618 AD {tp:.2f}",),
                meta={"tf": tf, "kind": f"harmonic_{name}", "entry": float(D), "group": "harmonic", "keep_tp": True,
                      "no_trail": True, "no_learning": True}))
            break  # một lệnh mỗi điểm C (mô hình đầu tiên khớp tỉ lệ)
    return sorted(orders, key=lambda x: x.time)
