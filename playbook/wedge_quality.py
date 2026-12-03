"""Nêm chuẩn (người dùng 2026-12-02: bỏ nêm vì bot nhận diện sai, nêm vẽ đúng vẫn tốt).

Kiểm tra hình học của tín hiệu `wedge_break` (hai cạnh trong meta `edges`, thứ tự [cạnh trên, cạnh dưới]) trên các đỉnh/
đáy swing đã xác nhận trước nến phá k:
- `min_touches_each` / `min_touches_total`: số đỉnh swing nằm trên cạnh trên và đáy swing nằm trên cạnh dưới
  (± `touch_tol_atr` × ATR khung mẫu hình).
- `max_violations`: số đỉnh/đáy swing nằm NGOÀI cạnh quá dung sai (cạnh phải ôm trọn giá, không chỉ nối 2 điểm).
- `min_alternations`: số lần điểm chạm đổi cạnh theo thời gian (giá dao động qua lại giữa hai cạnh).
- `min_converge`: độ rộng nêm tại nến phá thu hẹp ít nhất tỉ lệ này so với lúc bắt đầu.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from playbook import indicators as ind


@dataclass(frozen=True)
class WedgeCheck:
    ok: bool
    touches: tuple[int, int]
    violations: int
    alternations: int
    converge: float
    reason: str | None


class WedgeJudge:
    """Chấm nêm trên một khung (tính swing + ATR một lần)."""

    def __init__(self, df: pd.DataFrame, swing: int, atr_period: int, cfg: dict) -> None:
        self.df, self.swing, self.cfg = df, swing, cfg
        self.h, self.l = df["high"].to_numpy(float), df["low"].to_numpy(float)
        self.is_high, self.is_low = ind.fractal_swings(df, swing, swing)
        self.atr = ind.atr(df, atr_period).to_numpy(float)
        self.times = df["time"]

    def _i(self, t) -> int:
        return int(self.times.searchsorted(pd.Timestamp(t)))

    def check(self, edges: list, k: int) -> WedgeCheck:
        cfg = self.cfg
        (ut1, up1, ut2, up2), (lt1, lp1, lt2, lp2) = edges
        ui1, ui2, li1, li2 = self._i(ut1), self._i(ut2), self._i(lt1), self._i(lt2)
        upper = lambda i: up1 + (up2 - up1) * (np.asarray(i, float) - ui1) / max(ui2 - ui1, 1)
        lower = lambda i: lp1 + (lp2 - lp1) * (np.asarray(i, float) - li1) / max(li2 - li1, 1)
        start, last = min(ui1, li1), k - 1 - self.swing      # swing tại s biết khi nến s + swing đóng
        tol = cfg["touch_tol_atr"] * self.atr[k - 1]
        hi = np.flatnonzero(self.is_high[start:last + 1]) + start
        lo = np.flatnonzero(self.is_low[start:last + 1]) + start
        du, dl = self.h[hi] - upper(hi), lower(lo) - self.l[lo]     # > 0: nằm ngoài cạnh
        tu, tl = hi[np.abs(du) <= tol], lo[np.abs(dl) <= tol]
        violations = int((du > tol).sum() + (dl > tol).sum())
        seq = sorted([(i, "u") for i in tu] + [(i, "l") for i in tl])
        alternations = sum(1 for a, b in zip(seq, seq[1:]) if a[1] != b[1])
        w0, w1 = float(upper(start) - lower(start)), float(upper(k) - lower(k))
        converge = 1 - w1 / w0 if w0 > 0 else 0.0
        reason = ("ít điểm chạm" if min(len(tu), len(tl)) < cfg["min_touches_each"]
                  or len(tu) + len(tl) < cfg["min_touches_total"] else
                  "cạnh không ôm trọn giá" if violations > cfg["max_violations"] else
                  "giá không dao động qua lại hai cạnh" if alternations < cfg["min_alternations"] else
                  "không hội tụ" if converge < cfg["min_converge"] else None)
        return WedgeCheck(reason is None, (len(tu), len(tl)), violations, alternations, round(converge, 2), reason)
