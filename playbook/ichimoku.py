"""Ichimoku Kinko Hyo (docs/knowledge/active-trading.md mục 1.6 — chỉ báo duy nhất lãi rõ trong bảng backtest của tài liệu).

Tenkan = (cao + thấp)/2 của 9 nến; Kijun = của 26 nến; Senkou A = (Tenkan + Kijun)/2 và Senkou B = (cao + thấp)/2 của 52 nến,
cả hai vẽ tới trước 26 nến → mây tại nến i là giá trị tính ở nến i − 26; Chikou = giá đóng cửa so với 26 nến trước.
- `trend_ichimoku`: chiều xu hướng +1 khi giá đóng cửa trên mây, Tenkan > Kijun và Chikou trên giá 26 nến trước; −1 đối xứng;
  còn lại 0 (trong mây = đi ngang). Dùng làm `trend_filter.method: ichimoku` của ONE.
- `ichimoku` (phương pháp đứng riêng, khung `tf`): Tenkan cắt Kijun theo chiều xu hướng trên (giá ngoài mây, Chikou xác nhận)
  → market; SL = Kijun (hoặc mép mây xa hơn) lùi `sl_buffer_atr` × ATR, kẹp trong [`min_sl_atr`, `max_sl_atr`] × ATR;
  thoát khi Tenkan cắt ngược Kijun (sự kiện exit) hoặc SL; không TP; `trail: true` = thêm dời SL theo đỉnh/đáy.
- `ichimoku_group` (gộp vào bot ONE, trigger `ichimoku`): cùng lệnh nhưng là nhóm riêng `ichimoku` (suất riêng qua
  separate_groups, không học, không qua bộ lọc lệnh chính); thoát bằng `exit_at` = lần cắt ngược đầu tiên sau giờ vào
  (sự kiện exit chung của simulator sẽ đóng cả lệnh chính cùng chiều nên không dùng). Live: `exit_times` tính lại giờ
  thoát mỗi chu kỳ trên nến đã đóng (lúc vào lệnh chưa biết) → bot đóng lệnh khi tới giờ đó.
"""
from __future__ import annotations

import bisect
import dataclasses

import numpy as np
import pandas as pd

from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.orders import EXIT, MARKET, Event, Order, Signals


def lines(df: pd.DataFrame, t: int = 9, k: int = 26, b: int = 52) -> dict[str, np.ndarray]:
    h, l = df["high"], df["low"]
    mid = lambda n: ((h.rolling(n).max() + l.rolling(n).min()) / 2)  # noqa: E731
    tenkan, kijun = mid(t), mid(k)
    span_a = ((tenkan + kijun) / 2).shift(k)
    span_b = mid(b).shift(k)
    close = df["close"]
    chikou = close - close.shift(k)
    return {"tenkan": tenkan.to_numpy(float), "kijun": kijun.to_numpy(float), "a": span_a.to_numpy(float),
            "b": span_b.to_numpy(float), "chikou": chikou.to_numpy(float), "close": close.to_numpy(float)}


def state(x: dict[str, np.ndarray]) -> np.ndarray:
    top, bot = np.fmax(x["a"], x["b"]), np.fmin(x["a"], x["b"])
    up = (x["close"] > top) & (x["tenkan"] > x["kijun"]) & (x["chikou"] > 0)
    down = (x["close"] < bot) & (x["tenkan"] < x["kijun"]) & (x["chikou"] < 0)
    return np.where(up, 1, np.where(down, -1, 0))


def trend_ichimoku(df: pd.DataFrame, tf_cfg: dict) -> np.ndarray:
    return state(lines(df, *tf_cfg.get("periods", (9, 26, 52))))


def _describe(x: dict[str, np.ndarray], i: int, d: int, tf: str, k: int, buffer: float, atr: float, raw: float,
              dist: float, top: float, bot: float) -> tuple[tuple[str, ...], dict]:
    """Lý do vào lệnh có số liệu (hiện trên thẻ lệnh + chart) và meta để vẽ lại."""
    tenkan, kijun, close, chikou = (float(x[c][i]) for c in ("tenkan", "kijun", "close", "chikou"))
    up = d == 1
    edge = top if up else bot
    on_kijun = (kijun <= bot) if up else (kijun >= top)  # SL neo ở mức xa hơn: Kijun hay mép mây
    anchor = kijun if on_kijun else (bot if up else top)
    clamp = "" if abs(raw - dist) < 1e-9 else f", kẹp từ {raw / atr:.1f} ATR"
    reasons = (
        f"Ichimoku {tf}: Tenkan {tenkan:.2f} cắt {'lên' if up else 'xuống'} Kijun {kijun:.2f}",
        f"Giá đóng {close:.2f} {'trên' if up else 'dưới'} mây (mép {'trên' if up else 'dưới'} {edge:.2f})",
        f"Chikou: đóng cửa {'cao' if up else 'thấp'} hơn {k} nến trước {abs(chikou):.2f}",
        f"SL {'dưới' if up else 'trên'} {'Kijun' if on_kijun else 'mép mây'} {anchor:.2f} thêm {buffer:g} ATR → cách "
        f"{dist:.2f} ({dist / atr:.1f} ATR {tf}{clamp})",
        f"Không TP: thoát khi Tenkan cắt {'xuống' if up else 'lên'} Kijun {tf} hoặc chạm SL",
    )
    meta = {"tenkan": tenkan, "kijun": kijun, "cloud_top": float(top), "cloud_bottom": float(bot), "chikou": chikou,
            "atr": float(atr), "sl_anchor": float(anchor)}
    return reasons, meta


def ichimoku(data: MarketData, p: dict) -> Signals:
    tf = p["tf"]
    df = data.frame(tf)
    periods = list(p.get("periods", (9, 26, 52)))
    x = lines(df, *periods)
    atr = ind.atr(df, p.get("atr", 14)).to_numpy(float)
    st = state(x)
    diff = x["tenkan"] - x["kijun"]
    orders, events = [], []
    top, bot = np.fmax(x["a"], x["b"]), np.fmin(x["a"], x["b"])
    for i in range(1, len(df)):
        if not (np.isfinite(diff[i]) and np.isfinite(diff[i - 1]) and np.isfinite(atr[i])):
            continue
        for d in (1, -1):
            crossed = diff[i] * d > 0 and diff[i - 1] * d <= 0
            if not crossed:
                continue
            t = df["close_time"].iat[i]
            direction = Direction.BUY if d == 1 else Direction.SELL
            events.append(Event(t, Direction.SELL if d == 1 else Direction.BUY, (EXIT,)))  # cắt ngược → thoát lệnh cũ
            if st[i] != d:
                continue
            anchor = min(x["kijun"][i], bot[i]) if d == 1 else max(x["kijun"][i], top[i])
            raw = (x["close"][i] - (anchor - d * p["sl_buffer_atr"] * atr[i])) * d
            dist = float(np.clip(raw, p["min_sl_atr"] * atr[i], p["max_sl_atr"] * atr[i]))
            reasons, info = _describe(x, i, d, tf, periods[1], p["sl_buffer_atr"], float(atr[i]), float(raw), dist,
                                      float(top[i]), float(bot[i]))
            orders.append(Order(f"{p['code']}:ichimoku@{tf}:{t:%Y%m%d%H%M}:{direction.name}", t, direction, MARKET,
                                sl_dist=dist, reasons=reasons,
                                meta={"tf": tf, "kind": "ichimoku", "entry": float(x["close"][i]),
                                      "prev_close": float(x["close"][i - 1]), "periods": periods, **info,
                                      "no_trail": not p.get("trail", False)}))  # mặc định: thoát khi cắt ngược
    return Signals(orders, events)


def ichimoku_group(data: MarketData, cfg: dict, code: str) -> list[Order]:
    signals = ichimoku(data, {**cfg, "code": code})
    exits = {d: sorted(e.time for e in signals.events if e.direction == d) for d in (Direction.BUY, Direction.SELL)}
    out = []
    for o in signals.orders:
        times = exits[o.direction]  # sự kiện cùng chiều lệnh = cắt ngược chiều lệnh
        i = bisect.bisect_right(times, o.time)
        exit_at = times[i] if i < len(times) else None
        out.append(dataclasses.replace(o, exit_at=exit_at, meta={**o.meta, "group": "ichimoku", "no_learning": True}))
    return out


def exit_times(data: MarketData, cfg: dict, code: str) -> dict[str, pd.Timestamp]:
    """Live: khoá lệnh Ichimoku → giờ Tenkan cắt ngược Kijun đầu tiên sau giờ vào (chỉ lệnh đã có lần cắt ngược)."""
    return {o.key: o.exit_at for o in ichimoku_group(data, cfg, code) if o.exit_at is not None}


def overlay(df: pd.DataFrame, periods=(9, 26, 52), bars: int = 500) -> dict[str, list[list[float]]]:
    """Đường Ichimoku để vẽ (Unix giây = giờ ĐÓNG nến, lúc giá trị đã biết; `bars` nến gần nhất): Tenkan, Kijun,
    Senkou A/B (gồm `k` nến vẽ tới trước, giờ tương lai = nến cuối + m × độ dài nến), Chikou (giá đóng vẽ lùi `k` nến)."""
    t, k, b = periods
    x = lines(df, t, k, b)
    close_t = ((df["close_time"] - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(seconds=1)).to_numpy()
    step = int(close_t[-1] - close_t[-2]) if len(close_t) > 1 else 0
    raw_a = (x["tenkan"] + x["kijun"]) / 2
    h, lo = df["high"], df["low"]
    raw_b = ((h.rolling(b).max() + lo.rolling(b).min()) / 2).to_numpy(float)
    future = [int(close_t[-1] + m * step) for m in range(1, k + 1)]
    start = max(0, len(df) - bars)

    def pts(times, values) -> list[list[float]]:
        return [[int(tt), round(float(v), 3)] for tt, v in zip(times, values) if np.isfinite(v)]

    tail = slice(start, None)
    return {
        "tenkan": pts(close_t[tail], x["tenkan"][tail]),
        "kijun": pts(close_t[tail], x["kijun"][tail]),
        "span_a": pts(close_t[tail], x["a"][tail]) + pts(future, raw_a[len(df) - k:]),
        "span_b": pts(close_t[tail], x["b"][tail]) + pts(future, raw_b[len(df) - k:]),
        "chikou": pts(close_t[max(0, start - k):len(df) - k], x["close"][max(start, k):]),
    }
