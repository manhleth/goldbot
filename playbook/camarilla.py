"""Điểm xoay Camarilla + pivot chuẩn cho bot scalp (docs/knowledge/active-trading.md mục 2.3 — Lớp 8; đề xuất T8).

Mức từ nến D1 (UTC) đã đóng gần nhất (H, L, C; R = H − L), công thức Camarilla gốc (tài liệu in sai hệ số, xem mục 4):
H3/L3 = C ± R × 1,1/4; H4/L4 = C ± R × 1,1/2; pivot chuẩn PP = (H + L + C)/3.
- `fade` (tài liệu: đánh ngược ở H3/L3 khi đi ngang): nến khung `tf` chạm H3 rồi đóng cửa dưới H3 (và dưới H4) → SELL;
  SL trên đỉnh nến + `sl_buffer_atr` × ATR; TP = C hôm trước (giá quay về giá đóng cửa); bỏ nếu R:R < `min_rr`; chỉ khi
  môi trường D1 thuộc `fade_regime`; nhóm `fade` (suất riêng), không gồng, không học, đóng sau `max_hold_bars` nến,
  rủi ro × `risk_mult`. L3 đối xứng (BUY). Mỗi ngày tối đa một lệnh mỗi chiều.
- `breakout` (tài liệu: phá mạnh tới H4/L4 = ngày xu hướng, đi theo): nến đầu tiên trong ngày đóng cửa vượt H4 quá
  `break_atr` × ATR → BUY, SL dưới H3 − `sl_buffer_atr` × ATR; là lệnh chính (qua lọc EMA/S/R/học, gồng như lệnh chính).
- `apply_pivot_sentiment`: lệnh chính chỉ BUY khi giá vào trên PP ngày, chỉ SELL khi dưới PP (Lớp 8 "cảm tính").
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd

from core.timeframes import TF_MINUTES
from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.environment import env_frame, state_at
from playbook.orders import MARKET, Order


def levels(data: MarketData) -> pd.DataFrame:
    day = data.frame("D1")
    h, l, c = day["high"], day["low"], day["close"]
    r = h - l
    return pd.DataFrame({"close_time": day["close_time"], "day": day["close_time"], "c": c, "pp": (h + l + c) / 3,
                         "h3": c + r * 1.1 / 4, "l3": c - r * 1.1 / 4, "h4": c + r * 1.1 / 2, "l4": c - r * 1.1 / 2})


def _at(df: pd.DataFrame, lv: pd.DataFrame) -> pd.DataFrame:
    """Mức của nến D1 đã đóng trước giờ MỞ mỗi nến khung nhỏ (mức của ngày đang giao dịch)."""
    return pd.merge_asof(pd.DataFrame({"close_time": df["time"]}), lv, on="close_time", direction="backward")


def camarilla(data: MarketData, cfg: dict, code: str, since: pd.Timestamp | None = None) -> tuple[list[Order], list[Order]]:
    """(lệnh phá H4/L4 — lệnh chính, lệnh đánh ngược H3/L3 — nhóm fade)."""
    tf = cfg["tf"]
    df = data.frame(tf)
    o, h, l, c = (df[col].to_numpy(float) for col in ("open", "high", "low", "close"))
    atr = ind.atr(df, cfg.get("atr", 14)).to_numpy(float)
    at = _at(df, levels(data))
    day_id = at["day"].to_numpy()  # nến D1 cấp mức (close_time bên trái là giờ mở nến khung nhỏ)
    lv = {k: at[k].to_numpy(float) for k in ("c", "h3", "l3", "h4", "l4")}
    env = env_frame(data, cfg.get("environment")) if cfg.get("fade_regime") else None
    breaks, fades = [], []
    used: set = set()
    start = 1 if since is None else max(1, int(df["close_time"].searchsorted(since, side="right")))
    for k in range(start, len(df)):
        a = atr[k]
        if not (np.isfinite(a) and np.isfinite(lv["h3"][k])):
            continue
        t = df["close_time"].iat[k]
        same_day = day_id[k] == day_id[k - 1]
        for d in (1, -1):
            direction = Direction.BUY if d == 1 else Direction.SELL
            h4, h3 = (lv["h4"][k], lv["h3"][k]) if d == 1 else (lv["l4"][k], lv["l3"][k])
            # phá H4 (BUY) / L4 (SELL): nến đầu tiên trong ngày đóng cửa vượt mức
            if cfg.get("breakout") and ("brk", day_id[k], d) not in used and (c[k] - h4) * d > cfg["break_atr"] * a and \
                    (not same_day or (c[k - 1] - h4) * d <= 0):
                used.add(("brk", day_id[k], d))
                sl = h3 - d * cfg["sl_buffer_atr"] * a
                dist = (c[k] - sl) * d
                if dist > 0:
                    breaks.append(Order(
                        f"{code}:camarilla_break@{tf}:{t:%Y%m%d%H%M}:{direction.name}", t, direction, MARKET,
                        sl_dist=float(dist), reasons=(f"Camarilla: đóng cửa vượt {'H4' if d == 1 else 'L4'} {h4:.2f}",),
                        meta={"tf": tf, "kind": "camarilla_break", "entry": float(c[k]), "prev_close": float(c[k - 1]),
                              "breakout_time": str(df["time"].iat[k])}))
            # đánh ngược H3 (SELL) / L3 (BUY): d là chiều lệnh, mức nằm phía ngược chiều lệnh
            if cfg.get("fade") and ("fade", day_id[k], d) not in used:
                level = lv["l3"][k] if d == 1 else lv["h3"][k]
                outer = lv["l4"][k] if d == 1 else lv["h4"][k]
                ext = l[k] if d == 1 else h[k]
                touched = (ext - level) * d <= 0
                back = (c[k] - level) * d > 0 and (c[k] - outer) * d > 0
                if touched and back and (env is None or state_at(env, t) in cfg["fade_regime"]):
                    sl = ext - d * cfg["sl_buffer_atr"] * a
                    dist = (c[k] - sl) * d
                    tp_dist = (lv["c"][k] - c[k]) * d
                    if dist > 0 and tp_dist > 0 and tp_dist / dist >= cfg["min_rr"]:
                        used.add(("fade", day_id[k], d))
                        fades.append(Order(
                            f"{code}:camarilla_fade@{tf}:{t:%Y%m%d%H%M}:{direction.name}", t, direction, MARKET,
                            sl_dist=float(dist), tp_dist=float(tp_dist),
                            max_hold=pd.Timedelta(minutes=TF_MINUTES[tf] * cfg["max_hold_bars"]),
                            risk_scale=cfg.get("risk_mult", 1.0),
                            reasons=(f"Camarilla: từ chối {'L3' if d == 1 else 'H3'} {level:.2f}, TP về C {lv['c'][k]:.2f}",),
                            meta={"tf": tf, "kind": "camarilla_fade", "entry": float(c[k]), "group": "fade",
                                  "keep_tp": True, "no_trail": True, "no_learning": True}))
    return sorted(breaks, key=lambda x: x.time), sorted(fades, key=lambda x: x.time)


def apply_pivot_sentiment(orders: list[Order], data: MarketData) -> list[Order]:
    """Lệnh chính có giá vào (meta entry) chỉ giữ khi cùng phía PP ngày với chiều lệnh."""
    if not orders:
        return orders
    lv = levels(data)
    times = pd.DataFrame({"close_time": [o.time for o in orders]})
    pp = pd.merge_asof(times, lv[["close_time", "pp"]], on="close_time", direction="backward")["pp"].to_numpy(float)
    out = []
    for o, p in zip(orders, pp):
        entry = o.meta.get("entry")
        if o.meta.get("group") or entry is None or not np.isfinite(p):
            out.append(o)
            continue
        if (entry - p) * int(o.direction) > 0:
            out.append(dataclasses.replace(o, reasons=(*o.reasons, f"giá {'trên' if o.direction > 0 else 'dưới'} PP {p:.2f}")))
    return out
