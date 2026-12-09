"""Hồi Fibonacci có hợp lưu, vào theo 3 khung (docs/knowledge/active-trading.md mục 1.4, 3.5 — ví dụ "Lọ Lem"; đề xuất A1).

Khung nhịp `impulse_tf` (vd H4) → khung vào lệnh `trigger_tf` (vd H1). Mô tả cho BUY (SELL đối xứng):
1. Nhịp đẩy: đỉnh swing H (fractal `swing` nến mỗi bên, tài liệu: 2) đã xác nhận; gốc nhịp L = đáy thấp nhất từ đỉnh swing
   trước đó (tối đa `leg_bars` nến) tới H; H − L ≥ `min_leg_atr` × ATR khung nhịp.
2. Từ lúc H được xác nhận, xét các nến khung vào lệnh (tối đa `max_bars` nến): giá đã chạm vùng hồi
   [`zone[1]`, `zone[0]`] (mặc định 38,2–61,8%) và chưa có nến nào ĐÓNG CỬA dưới mức `zone[1]`; giá vượt H → hết setup.
3. Hợp lưu (`confluence`, cần ít nhất một): vùng S/R của bot (`sr` → playbook/sr_zones) hoặc EMA(`ema`) khung nhịp nằm trong
   vùng hồi nới ± `confluence_atr` × ATR khung nhịp.
4. Kích hoạt (nến khung vào lệnh đã đóng, đóng cửa trên mức zone[1]): nhấn chìm / búa (pin) / doji ở nến trước + nến này
   đóng vượt đỉnh doji; và `confirm`: stoch = Stoch chậm (14,3,3) %K cắt lên %D trong `within` nến, có giá trị < `oversold`;
   divergence = phân kỳ ẩn RSI (đáy nhịp hồi cao hơn đáy swing trước, RSI thấp hơn); none = chỉ cần nến.
5. SL (`sl`): next_fib = sau mức Fibo kế tiếp sâu hơn mức đã chạm (38,2 → 50 → 61,8 → 78,6), không cao hơn đáy nhịp hồi;
   impulse = sau gốc nhịp L. Trừ `sl_buffer_atr` × ATR khung vào lệnh. Một lệnh mỗi nhịp đẩy.
Lệnh đi qua các bộ lọc của bot như lệnh chính (EMA, S/R room, vĩ mô, học kinh nghiệm `fib_pullback@<khung vào>`);
gồng theo đỉnh/đáy khung nhịp (meta `trail_tf`).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.environment import env_frame, state_at
from playbook.orders import MARKET, Order
from playbook.sr_zones import ZoneBook

LEVELS = (0.382, 0.5, 0.618, 0.786, 1.0)


def _candle(o, h, l, c, j: int, d: int, t: dict) -> str | None:
    """Nến kích hoạt chiều d tại j: nhấn chìm, pin (búa), doji ở j−1 + nến j đóng vượt cực trị doji."""
    if j < 1:
        return None
    po, pc = o[j - 1], c[j - 1]
    if (c[j] - o[j]) * d > 0 and (pc - po) * d < 0 and (c[j] - po) * d >= 0 and (pc - o[j]) * d >= 0:
        return "engulfing"
    rng, body = h[j] - l[j], abs(c[j] - o[j])
    lower, upper = min(o[j], c[j]) - l[j], h[j] - max(o[j], c[j])
    wick, other = (lower, upper) if d == 1 else (upper, lower)
    if rng > 0 and wick >= t["pin_wick_body_ratio"] * body and wick > other and wick >= t["pin_min_wick_range"] * rng:
        return "pin_bar"
    prng = h[j - 1] - l[j - 1]
    if prng > 0 and abs(pc - po) <= t["doji_body_ratio"] * prng:
        if (c[j] - (h[j - 1] if d == 1 else l[j - 1])) * d > 0:
            return "doji"
    return None


def _stoch_ok(k: np.ndarray, dd: np.ndarray, j: int, d: int, within: int, oversold: float) -> bool:
    lo = max(1, j - within + 1)
    for x in range(lo, j + 1):
        if not (np.isfinite(k[x]) and np.isfinite(dd[x]) and np.isfinite(k[x - 1]) and np.isfinite(dd[x - 1])):
            continue
        crossed = (k[x] - dd[x]) * d > 0 and (k[x - 1] - dd[x - 1]) * d <= 0
        extreme = min(k[x - 1], k[x]) < oversold if d == 1 else max(k[x - 1], k[x]) > 100 - oversold
        if crossed and extreme:
            return True
    return False


def fib_pullback(data: MarketData, cfg: dict, code: str, book: ZoneBook | None = None,
                 since: pd.Timestamp | None = None) -> list[Order]:
    big, small = data.frame(cfg["impulse_tf"]), data.frame(cfg["trigger_tf"])
    n = cfg["swing"]
    is_high, is_low = ind.fractal_swings(big, n, n)
    bh, bl = big["high"].to_numpy(float), big["low"].to_numpy(float)
    batr = ind.atr(big, cfg.get("atr", 14)).to_numpy(float)
    ema = ind.ema(big["close"], cfg.get("ema", 50)).to_numpy(float)
    big_close = big["close_time"]
    o, h, l, c = (small[col].to_numpy(float) for col in ("open", "high", "low", "close"))
    satr = ind.atr(small, cfg.get("atr", 14)).to_numpy(float)
    st = cfg.get("stoch", [14, 3, 3])
    sk, sd = (s.to_numpy(float) for s in ind.stochastic(small, st[0], st[1], st[2]))
    rsi = ind.rsi(small["close"], 14).to_numpy(float)
    s_high, s_low = ind.fractal_swings(small, 2, 2)
    s_highs, s_lows = np.flatnonzero(s_high), np.flatnonzero(s_low)
    small_close = small["close_time"]
    env = env_frame(data, cfg.get("environment")) if cfg.get("regime") else None
    zone_lo, zone_hi = cfg["zone"][0], cfg["zone"][1]  # tỉ lệ hồi (0.382, 0.618)
    tc = cfg["trigger"]
    orders: list[Order] = []
    highs, lows = np.flatnonzero(is_high), np.flatnonzero(is_low)
    for d, peaks, troughs in ((1, highs, lows), (-1, lows, highs)):
        ext = bh if d == 1 else bl      # đỉnh nhịp (BUY) / đáy nhịp (SELL)
        base = bl if d == 1 else bh     # gốc nhịp
        prev_peak = -1
        for s in peaks:
            lo_i = max(prev_peak + 1, s - cfg["leg_bars"], 0)
            prev_peak = s
            seg = base[lo_i:s + 1]
            if not len(seg):
                continue
            g = lo_i + int(np.argmin(seg) if d == 1 else np.argmax(seg))
            top, root = ext[s], base[g]
            leg = (top - root) * d
            ready = s + n  # nến khung nhịp xác nhận đỉnh
            if ready >= len(big) or not np.isfinite(batr[ready]) or leg < cfg["min_leg_atr"] * batr[ready]:
                continue
            t_ready = big_close.iat[ready]
            if since is not None and t_ready < since - pd.Timedelta(days=30):
                continue
            level = lambda x, top=top, leg=leg, d=d: top - d * x * leg  # noqa: E731  giá tại mức hồi x
            j0 = int(small_close.searchsorted(t_ready, side="left"))
            j0 = j0 + 1 if j0 < len(small_close) and small_close.iat[j0] == t_ready else j0
            deepest = None
            for j in range(j0, min(j0 + cfg["max_bars"], len(c))):
                if ((h[j] if d == 1 else l[j]) - top) * d > 0:
                    break  # vượt đỉnh nhịp → nhịp kéo dài, hết setup
                far = l[j] if d == 1 else h[j]
                deepest = far if deepest is None else (min(deepest, far) if d == 1 else max(deepest, far))
                if (c[j] - level(zone_hi)) * d < 0:
                    break  # đóng cửa quá mức hồi sâu nhất cho phép → có thể là đảo chiều
                touched = (deepest - level(zone_lo)) * d <= 0
                if not touched:
                    continue
                kind = _candle(o, h, l, c, j, d, tc)
                if kind is None:
                    continue
                confirm = cfg.get("confirm", "stoch")
                if confirm == "stoch" and not _stoch_ok(sk, sd, j, d, cfg.get("within", 3), cfg.get("oversold", 20)):
                    continue
                if confirm == "divergence":
                    piv = s_lows if d == 1 else s_highs
                    prior = piv[(piv + 2 <= j - 5) & (piv >= j - 40)]
                    if not len(prior):
                        continue
                    p_i = prior[-1]
                    recent = slice(max(j - 4, 0), j + 1)
                    pull_low = (l[recent].min() if d == 1 else h[recent].max())
                    pull_rsi = (np.nanmin(rsi[recent]) if d == 1 else np.nanmax(rsi[recent]))
                    price_prev = l[p_i] if d == 1 else h[p_i]
                    if not ((pull_low - price_prev) * d > 0 and (pull_rsi - rsi[p_i]) * d < 0):
                        continue
                t = small_close.iat[j]
                kb = int(big_close.searchsorted(t, side="right")) - 1  # nến khung nhịp đã đóng gần nhất
                tol = cfg["confluence_atr"] * batr[kb] if kb >= 0 and np.isfinite(batr[kb]) else 0.0
                band = sorted((level(zone_lo), level(zone_hi)))
                band = (band[0] - tol, band[1] + tol)
                hits = []
                if "ema" in cfg["confluence"] and kb >= 0 and band[0] <= ema[kb] <= band[1]:
                    hits.append(f"EMA{cfg.get('ema', 50)} {cfg['impulse_tf']}")
                if "zone" in cfg["confluence"] and book is not None:
                    zones, _ = book.at(t)
                    if len(zones) and ((zones[:, 0] <= band[1]) & (zones[:, 1] >= band[0])).any():
                        hits.append("vùng S/R")
                if not hits:
                    continue
                if env is not None and state_at(env, t) not in cfg["regime"]:
                    break
                touched_levels = [x for x in LEVELS[:-1] if (deepest - level(x)) * d <= 0]
                deepest_level = max(touched_levels) if touched_levels else zone_lo
                if cfg.get("sl", "next_fib") == "impulse":
                    anchor = root
                else:
                    nxt = next((x for x in LEVELS if x > deepest_level + 1e-9), 1.0)
                    anchor = level(nxt)
                    anchor = min(anchor, deepest) if d == 1 else max(anchor, deepest)
                sl = anchor - d * cfg["sl_buffer_atr"] * satr[j]
                dist = (c[j] - sl) * d
                if not (dist > 0 and np.isfinite(dist)):
                    break
                direction = Direction.BUY if d == 1 else Direction.SELL
                tf = cfg["trigger_tf"]
                orders.append(Order(
                    f"{code}:fib_pullback@{tf}:{t:%Y%m%d%H%M}:{direction.name}", t, direction, MARKET,
                    sl_dist=float(dist), tp=float(deepest + d * leg),
                    reasons=(f"hồi Fibo {deepest_level:.1%} nhịp {cfg['impulse_tf']} {root:.2f}→{top:.2f}",
                             f"hợp lưu: {', '.join(hits)}", f"nến {kind} {tf}",
                             f"xác nhận {confirm}"),
                    meta={"tf": tf, "kind": "fib_pullback", "entry": float(c[j]), "prev_close": float(c[j - 1]),
                          "trail_tf": cfg["impulse_tf"], "leg": [float(root), float(top)],
                          "breakout_time": str(small["time"].iat[j])}))
                break  # một lệnh mỗi nhịp đẩy
    return sorted(orders, key=lambda x: x.time)
