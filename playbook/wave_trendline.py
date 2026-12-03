"""Phá trendline sóng D1 (người dùng 2026-12-02): thay mô hình nêm (hai cạnh, dễ vẽ sai) bằng MỘT trendline mỗi chiều.

Quy tắc xác định trên khung `tf` (mặc định D1), tại nến k chỉ dùng nến đã đóng tới k (swing xác nhận sau `swing` nến):
- BUY (SELL đối xứng): đỉnh neo a = đỉnh cao nhất trong `lookback` nến trước k; đỉnh b = đỉnh swing thấp hơn gần nhất
  sau a (đã xác nhận). Đường nối (a, high[a]) – (b, high[b]); vẽ lại mỗi khi có đỉnh thấp dần mới — luôn chỉ một đường.
  Hợp lệ khi không nến nào đóng cửa trên đường từ a tới k-1 và số đỉnh swing nằm trên đường (± `touch_tol_atr` × ATR)
  ≥ `min_touches`.
- Đáy L = giá thấp nhất từ a tới k-1 nằm tại vùng S/R W1/D1 (cùng quy tắc `zone` của lệnh đảo chiều) và nhịp giảm
  high[a] − L ≥ `reversal.min_height_atr` × ATR vùng (D1) — chỉ nhận sóng lớn.
- Phá (`trigger`): line = `confirm_closes` nến liên tiếp đóng cửa trên đường quá `break_atr` × ATR (nến trước đó chưa);
  swing = nến đầu tiên đóng cửa trên đỉnh b (phá đỉnh hồi gần nhất).
- Lệnh: vào ở giá đóng nến phá; meta `line` = giá trị đường tại nến phá (SL `broken` đặt sau mức này), `extreme` = L,
  mục tiêu = giá vào + (đường − L). Mỗi cặp (a, b) báo một lần.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.orders import MARKET, Order
from playbook.sr_zones import ZoneBook

KIND = "tl_wave"


def _zone_of(zones: np.ndarray, d: int, entry: float, extreme: float, pad: float) -> np.ndarray | None:
    """Vùng chứa cực trị (nới pad) nằm phía sau giá vào."""
    if not len(zones):
        return None
    low, high = zones[:, 0], zones[:, 1]
    behind = high < entry if d > 0 else low > entry
    hit = behind & (low - pad <= extreme) & (extreme <= high + pad)
    return zones[hit][0] if hit.any() else None


def _line(price: np.ndarray, a: int, b: int):
    slope = (price[b] - price[a]) / (b - a)
    return lambda i: price[a] + slope * (np.asarray(i, float) - a)


def tl_wave_signals(data: MarketData, rc: dict, code: str, book: ZoneBook, since=None) -> list[Order]:
    tc = rc["trendline"]
    df = data.frame(tc.get("tf", "D1"))
    n = len(df)
    if n < tc["lookback"]:
        return []
    h, l, c = (df[x].to_numpy(float) for x in ("high", "low", "close"))
    atr = ind.atr(df, tc.get("atr", 14)).to_numpy(float)
    is_high, is_low = ind.fractal_swings(df, tc["swing"], tc["swing"])
    sw, confirm, trigger = tc["swing"], tc.get("confirm_closes", 1), tc.get("trigger", "line")
    start = int(df["close_time"].searchsorted(since, side="right")) if since is not None else tc["lookback"]
    out, seen = [], set()
    for k in range(max(start, tc["lookback"] + confirm), n):
        j = k - confirm  # nến cuối trước chuỗi phá
        if not np.isfinite(atr[j]):
            continue
        zones, zatr = book.at(df["close_time"].iat[j])
        for d in (1, -1):
            top, bottom, pivots = (h, l, is_high) if d > 0 else (l, h, is_low)
            lo = j - tc["lookback"] + 1
            seg = top[lo:j + 1] * d
            a = lo + int(np.argmax(seg))                    # đỉnh neo (BUY) / đáy neo (SELL)
            known = np.flatnonzero(pivots[a + 1:j + 1 - sw]) + a + 1 if j - sw > a else np.array([], int)
            lower = known[(top[known] - top[a]) * d < 0]
            if not len(lower):
                continue
            b = int(lower[-1])
            line = _line(top, a, b)
            idx = np.arange(a + 1, j + 1)
            if ((c[idx] - line(idx)) * d > 0).any():
                continue                                    # đã có nến đóng vượt đường trước chuỗi phá
            on = np.flatnonzero(pivots[a:b + 1]) + a
            touches = int((np.abs(top[on] - line(on)) <= tc["touch_tol_atr"] * atr[j]).sum())
            if touches < tc["min_touches"]:
                continue
            ext_i = a + int(np.argmin(bottom[a:j + 1] * d))
            extreme = float(bottom[ext_i])
            if not np.isfinite(zatr) or (top[a] - extreme) * d < rc["min_height_atr"] * zatr:
                continue
            brk = tc["break_atr"] * atr[j]
            run = np.arange(j + 1, k + 1)
            if trigger == "swing":
                fired = (c[k] - top[b]) * d > brk and (c[j] - top[b]) * d <= brk
            else:
                fired = ((c[run] - line(run)) * d > brk).all()
            key = (d, a, b)
            if not fired or key in seen:
                continue
            zone = _zone_of(zones, d, c[k], extreme, rc["zone"]["near_atr"] * zatr)
            if zone is None:
                continue
            seen.add(key)
            lv = float(line(k)) if trigger == "line" else float(top[b])
            t = df["close_time"].iat[k]
            times = df["time"]
            out.append(Order(
                f"{code}:{KIND}@{tc.get('tf', 'D1')}:{t:%Y%m%d%H%M}:{Direction(d).name}", t, Direction(d), MARKET,
                sl_dist=abs(c[k] - extreme), reasons=(f"{KIND} {tc.get('tf', 'D1')}",
                f"trendline {touches} chạm {top[a]:.2f} → {top[b]:.2f}, đáy sóng {extreme:.2f} tại vùng S/R"),
                meta={"tf": tc.get("tf", "D1"), "kind": KIND, "entry": float(c[k]), "line": lv, "extreme": extreme,
                      "target": float(c[k] + d * abs(lv - extreme)), "prev_close": float(c[k - 1]),
                      "breakout_time": str(times.iat[k]), "reversal_zone": zone.tolist(), "choch": [],
                      "edges": [[str(times.iat[a]), float(top[a]), str(times.iat[b]), float(top[b])]]}))
    return out
