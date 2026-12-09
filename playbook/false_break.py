"""Đánh ngược phá vỡ sai ở biên hộp đi ngang (docs/knowledge/active-trading.md mục 3.2, đề xuất A2 mục 7).

Tài liệu (Lớp 11): phá vỡ sai hay xảy ra ở S/R, đỉnh/đáy ngày trước; dấu hiệu: giá tiến chậm tới biên, râu xuyên qua
nhưng đóng cửa quay lại, thị trường đi ngang; vào khi giá đóng cửa quay lại bên trong, SL sau râu nến phá sai;
là chiến lược NGẮN HẠN.

Quy tắc (tất định, chỉ dùng nến đã đóng):
- Hộp: cao nhất / thấp nhất của `box.bars` nến `box.tf` (D1) đã đóng trước giờ MỞ nến tín hiệu; cao trong
  [`min_atr`, `max_atr`] × ATR D1 (null = không giới hạn). `box.bars: 1` = đỉnh/đáy ngày hôm trước.
- Nến tín hiệu k (khung trong `timeframes`), SELL ở biên trên (BUY đối xứng):
  * một nến: high[k] ≥ biên + `pierce_atr` × ATR, close[k] < biên, close[k−1] ≤ biên;
  * hai nến (`two_bar`): close[k−1] > biên, high[k−1] hoặc high[k] ≥ biên + pierce, close[k] < biên (hộp và
    biên lấy tại nến phá k−1, chưa gồm nến phá).
  * tiến chậm: close[k−1] − close[k−1−`approach.bars`] (về phía biên) < `approach.max_atr` × ATR;
  * nến phá không quá mạnh: thân nến phá < `max_body_atr` × ATR.
- Môi trường (`regime`, tuỳ chọn): trạng thái D1 (playbook/environment.py) thuộc danh sách (vd [range]).
- Chiều (`trend`): null = hai phía; "with" = chỉ thuận xu hướng EMA khung `trend_tf` (bộ lọc của bot).
- Lệnh: market tại giá đóng nến k; SL = cực trị nến phá + `sl_buffer_atr` × ATR; TP (`tp`): mid = giữa hộp,
  far = biên đối diện lùi 0.1 ATR; bỏ nếu R:R < `min_rr`. Đóng sau `max_hold_bars` nến; rủi ro × `risk_mult`;
  nhóm `fade` (suất riêng qua separate_groups), không gồng, không qua học kinh nghiệm.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.timeframes import TF_MINUTES
from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.environment import env_frame, state_at
from playbook.orders import MARKET, Order

GROUP = "fade"


def _box(day: pd.DataFrame, bars: int) -> pd.DataFrame:
    """Hộp của `bars` nến D1 kết thúc ở mỗi nến (dùng được từ lúc nến cuối đóng)."""
    return pd.DataFrame({"close_time": day["close_time"], "hi": day["high"].rolling(bars).max(),
                         "lo": day["low"].rolling(bars).min(), "atr": ind.atr(day, 14)})


def false_break(data: MarketData, cfg: dict, code: str, trend: pd.DataFrame | None = None,
                since: pd.Timestamp | None = None) -> list[Order]:
    bc = cfg["box"]
    day = data.frame(bc.get("tf", "D1"))
    box = _box(day, bc["bars"])
    env = env_frame(data, cfg.get("environment")) if cfg.get("regime") else None
    orders: list[Order] = []
    for tf in cfg["timeframes"]:
        df = data.frame(tf)
        o, h, l, c = (df[col].to_numpy(float) for col in ("open", "high", "low", "close"))
        atr = ind.atr(df, cfg.get("atr", 14)).to_numpy(float)
        at = pd.merge_asof(pd.DataFrame({"close_time": df["time"]}), box, on="close_time", direction="backward")
        hi, lo, atr_d = (at[col].to_numpy(float) for col in ("hi", "lo", "atr"))
        trend_at = None
        if trend is not None and cfg.get("trend") == "with":
            trend_at = pd.merge_asof(df[["close_time"]], trend[["close_time", "trend"]], on="close_time",
                                     direction="backward")["trend"].fillna(0).to_numpy()
        ap = cfg["approach"]
        start = 2 + ap["bars"]
        if since is not None:
            start = max(start, int(df["close_time"].searchsorted(since, side="right")))
        last = {1: -10**9, -1: -10**9}
        cooldown = cfg.get("cooldown_bars", cfg["max_hold_bars"])
        def valid(b: int) -> bool:
            if not (np.isfinite(hi[b]) and np.isfinite(lo[b]) and np.isfinite(atr_d[b])):
                return False
            height = hi[b] - lo[b]
            return (bc.get("min_atr") is None or height >= bc["min_atr"] * atr_d[b]) and                 (bc.get("max_atr") is None or height <= bc["max_atr"] * atr_d[b])

        for k in range(start, len(df)):
            a = atr[k]
            if not np.isfinite(a):
                continue
            pierce = cfg["pierce_atr"] * a
            for d in (1, -1):  # d = chiều lệnh: SELL (−1) ở biên trên, BUY (+1) ở biên dưới
                if k - last[d] < cooldown:
                    continue
                out = -d  # phía bên ngoài biên
                ext_k = h[k] if d == -1 else l[k]
                ext_prev = h[k - 1] if d == -1 else l[k - 1]
                b = None  # nến mà hộp được tính tới (hộp lúc phá)
                edge = hi[k] if d == -1 else lo[k]
                if valid(k) and (c[k] - edge) * out < 0 and (ext_k - edge) * out >= pierce and                         (c[k - 1] - edge) * out <= 0:
                    b, brk = k, k  # một nến: đâm qua biên rồi đóng cửa quay vào
                elif cfg.get("two_bar") and valid(k - 1):
                    edge = hi[k - 1] if d == -1 else lo[k - 1]
                    if (c[k - 1] - edge) * out > 0 and (c[k] - edge) * out < 0 and                             max((ext_k - edge) * out, (ext_prev - edge) * out) >= pierce:
                        b, brk = k - 1, k - 1  # hai nến: nến trước đóng ngoài, nến này đóng quay vào
                if b is None:
                    continue
                if abs(c[brk] - o[brk]) >= cfg["max_body_atr"] * a:
                    continue  # nến phá quá mạnh → dễ là phá thật (tài liệu: không đánh ngược)
                ref = brk - 1
                move = (c[ref] - c[ref - ap["bars"]]) * out
                if move >= ap["max_atr"] * a:
                    continue  # tiến quá nhanh tới biên
                t = df["close_time"].iat[k]
                if env is not None and state_at(env, t) not in cfg["regime"]:
                    continue
                if trend_at is not None and int(trend_at[k]) != d:
                    continue
                extreme = max(h[brk], h[k]) if d == -1 else min(l[brk], l[k])
                sl = extreme + out * cfg["sl_buffer_atr"] * a
                dist = (c[k] - sl) * d
                if not dist > 0:
                    continue
                top, bottom = hi[b], lo[b]
                if cfg.get("tp", "mid") == "far":
                    target = (bottom + 0.1 * a) if d == -1 else (top - 0.1 * a)
                else:
                    target = (top + bottom) / 2
                tp_dist = (target - c[k]) * d
                if not tp_dist > 0 or tp_dist / dist < cfg.get("min_rr", 1.0):
                    continue
                last[d] = k
                direction = Direction.BUY if d == 1 else Direction.SELL
                orders.append(Order(
                    f"{code}:false_break@{tf}:{t:%Y%m%d%H%M}:{direction.name}", t, direction, MARKET,
                    sl_dist=float(dist), tp_dist=float(tp_dist),
                    max_hold=pd.Timedelta(minutes=TF_MINUTES[tf] * cfg["max_hold_bars"]),
                    risk_scale=cfg.get("risk_mult", 1.0),
                    reasons=(f"phá giả {'đỉnh' if d == -1 else 'đáy'} hộp {bc['bars']} nến {bc.get('tf', 'D1')} "
                             f"{bottom:.2f}–{top:.2f}", f"đóng cửa quay vào ở {tf}",
                             f"TP {'giữa hộp' if cfg.get('tp', 'mid') == 'mid' else 'biên đối diện'}, R:R {tp_dist / dist:.2f}"),
                    meta={"tf": tf, "kind": "false_break", "entry": float(c[k]), "prev_close": float(c[k - 1]),
                          "box": [float(bottom), float(top)], "group": GROUP, "keep_tp": True, "no_trail": True,
                          "no_learning": True, "breakout_time": str(df["time"].iat[brk])}))
    return sorted(orders, key=lambda x: x.time)
