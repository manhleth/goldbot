"""Vào lệnh trễ: tín hiệu bị lỡ (bot/máy tắt, đang đủ lệnh…) có còn vào được không — quy tắc xác định, không đoán.

Tín hiệu còn hiệu lực khi đồng thời:
1. lệnh nháp (cùng bộ mô phỏng backtest, từ lúc tín hiệu tới nến mới nhất) đã khớp và VẪN ĐANG MỞ
   (chưa chạm SL / TP, chưa bị dời SL quét, chưa tới giờ đóng);
2. tín hiệu chưa quá `max_age_hours`;
3. giá hiện tại vẫn ở phía có lãi của SL gốc (khoảng SL > 0);
4. giá chưa chạy thuận quá `max_chase_r` lần rủi ro ban đầu so với giá khớp của lệnh nháp (không đuổi giá).
Vào trễ dùng mức SL gốc (SL tuyệt đối của tín hiệu, hoặc giá khớp nháp ∓ sl_dist), khối lượng tính lại theo
khoảng SL từ giá hiện tại (rủi ro tiền không đổi).
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from playbook.orders import Order
from playbook.simulator import Outcome


@dataclass(frozen=True)
class LateCheck:
    order: Order
    reason: str | None           # None = còn vào được; ngược lại mã lý do (late_*)
    ref_entry: float | None      # giá khớp của lệnh nháp lúc tín hiệu
    sl: float | None             # mức SL gốc dùng khi vào trễ
    price: float                 # giá vào nếu vào ngay (ask cho BUY, bid cho SELL)
    chase_r: float | None        # giá đã chạy thuận bao nhiêu R so với ref_entry (âm = giá tốt hơn)
    expires: pd.Timestamp

    def as_dict(self) -> dict:
        o = self.order
        return {"key": o.key, "direction": o.direction.name, "time": o.time.isoformat(), "sl": self.sl,
                "ref_entry": self.ref_entry, "price": self.price, "chase_r": self.chase_r,
                "expires": self.expires.isoformat(), "reasons": list(o.reasons), "tp": o.tp,
                "meta": {**o.meta, "sl_dist": o.sl_dist} if o.meta else None}  # hình học mẫu hình → chart trên web


def expiry(order: Order, lc: dict) -> pd.Timestamp:
    end = order.time + pd.Timedelta(hours=lc["max_age_hours"])
    return min(end, order.exit_at) if order.exit_at is not None else end


def check(order: Order, paper: Outcome, price: float, now: pd.Timestamp, lc: dict) -> LateCheck:
    """`paper` = kết quả mô phỏng lệnh tới dữ liệu mới nhất; `price` = giá vào nếu vào ngay."""
    d = int(order.direction)
    expires = expiry(order, lc)
    entry = paper.entry if paper.status == "filled" else None
    sl = paper.sl if entry is not None else order.sl

    def result(reason: str | None, chase: float | None = None) -> LateCheck:
        return LateCheck(order, reason, entry, sl, price, chase, expires)

    if entry is None:
        return result("late_not_filled")
    if any(leg.exit_reason != "end_of_data" for leg in paper.legs):
        return result("late_closed")
    if now >= expires:
        return result("late_too_old")
    if sl is None or (price - sl) * d <= 0:
        return result("late_sl_hit")
    risk = abs(entry - sl)
    chase = (price - entry) * d / risk if risk > 0 else None
    if chase is None or chase > lc["max_chase_r"]:
        return result("late_chased", chase)
    return result(None, chase)
