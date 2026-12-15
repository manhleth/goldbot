"""Bộ máy quyết định live cho một phương pháp sổ tay (không đụng MT5) — dùng đúng code của backtest.

Mỗi chu kỳ: dữ liệu khung gốc đã đóng → tín hiệu mới (chỉ quét nến mới) → lọc hướng channel → lớp học kinh nghiệm
(kết quả nháp trên lịch sử, làm mới định kỳ) → danh sách lệnh đề xuất kèm lý do từ chối. Mức dời SL theo cấu trúc
tính từ cùng chuỗi swing như backtest.
"""
from __future__ import annotations

import dataclasses
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.types import Direction
from playbook import late_entry
from playbook.bias import apply_bias, load_bias
from playbook.late_entry import LateCheck
from playbook.common import MarketData
from playbook.ichimoku import exit_times as ichimoku_exits
from playbook.learning import Experience, gate, paper_trade
from playbook.orders import Order
from playbook.runner import METHODS, apply_variant, build_market, build_trail, trail_tfs
from playbook.simulator import Bars, OrderSimulator, Outcome
from risk.sizing import SymbolSpec


# trigger → hàm (data, cfg, code) trả {khoá lệnh: giờ thoát} cho lệnh thoát theo tín hiệu xuất hiện sau giờ vào
DEFERRED_EXITS: dict[str, Callable[[MarketData, dict, str], dict[str, pd.Timestamp]]] = {"ichimoku": ichimoku_exits}


@dataclass(frozen=True)
class Decision:
    order: Order
    reject: str | None  # None = được vào lệnh


@dataclass(frozen=True)
class Force:
    """Ép chiều bằng tay (execution/manual_bias.py): tín hiệu chiều `direction` bỏ qua các bộ lọc chiều `overrides`."""
    direction: Direction
    overrides: dict          # khoá phương pháp → giá trị ghi đè (dict gộp vào khối cũ, None = tắt khối)
    item_id: str
    note: str = ""
    skip_learning: bool = False  # tín hiệu chiều ép không cần qua lớp học (`bot_common.manual_force.skip_learning`)


FILTER_LABEL = {"trend_filter": "lọc EMA xu hướng", "macro": "lọc vĩ mô", "channel": "kênh D1",
                "channel_bias": "hướng channel Telegram"}


def force_params(p: dict, overrides: dict) -> dict:
    """Tham số phương pháp khi ép chiều: chỉ ghi đè bộ lọc đang bật (không bật thêm bộ lọc đang tắt)."""
    out = dict(p)
    for key, value in overrides.items():
        if not p.get(key):
            continue
        out[key] = {**p[key], **value} if isinstance(value, dict) and isinstance(p[key], dict) else value
    return out


def bypassed(p: dict, overrides: dict) -> list[str]:
    """Tên các bộ lọc chiều đang bật sẽ bị bỏ qua khi ép."""
    return [FILTER_LABEL.get(k, k) for k in overrides if p.get(k)]


def force_orders(normal: list[Order], forced: list[Order], force: Force, skipped: list[str]) -> list[Order]:
    """Tín hiệu thường + tín hiệu chiều ép chỉ có nhờ bỏ bộ lọc (thêm lý do + meta `manual_force`). Tín hiệu thường
    ngược chiều ép vẫn giữ để bot ghi lý do bị chặn (`manual_bias`)."""
    keys = {o.key for o in normal}
    reason = f"Ép {force.direction.name} bằng tay (#{force.item_id}): bỏ qua {', '.join(skipped) or 'không bộ lọc nào'}"
    if force.note:
        reason += f" — {force.note}"
    extra = [dataclasses.replace(o, reasons=(*o.reasons, reason), meta={**o.meta, "manual_force": force.item_id})
             for o in forced if o.direction == force.direction and o.key not in keys]
    return sorted(normal + extra, key=lambda o: o.time)


def exempt_learning(orders: list[Order], experience: Experience, lc: dict, force: Force) -> list[Order]:
    """Tín hiệu chiều ép mà lớp học sẽ chặn → miễn (`no_learning`), ghi lý do + meta `manual_force` (chỉ có nhờ ép)."""
    _, gated = gate([o for o in orders if o.direction == force.direction], experience, lc)
    why = {x.order.key: x.reason for x in gated}
    head = f"Ép {force.direction.name} bằng tay (#{force.item_id}): bỏ qua lớp học"
    return [dataclasses.replace(o, reasons=(*o.reasons, f"{head} ({why[o.key]})"),
                                meta={**o.meta, "no_learning": True, "manual_force": force.item_id})
            if o.key in why else o for o in orders]


class OneEngine:
    def __init__(self, cfg: dict, pb: dict, method: str, variant: str, spec: SymbolSpec) -> None:
        self._cfg = cfg
        self.p = {**pb["common"], **pb["methods"][method], "code": method}
        self.variant_name = variant
        self.variant = pb["variants"][variant]
        self._fn = METHODS[self.p.get("fn", method)]
        self._spec = spec
        self._experience: Experience | None = None
        self.experience_at: pd.Timestamp | None = None
        self._learning_window = (self.p.get("learning") or {}).get("window")  # trung bình công bố = cửa sổ của `gate`

    # ---------- dữ liệu ----------
    def market(self, base: pd.DataFrame, base_tf: str, now: pd.Timestamp) -> tuple[MarketData, Bars]:
        return build_market(base, base_tf, self._cfg, self._spec, now)

    def _signals(self, data: MarketData, since: pd.Timestamp | None, params: dict | None = None) -> list[Order]:
        p = dict(params or self.p)
        if since is not None:
            p["scan_since"] = since
            if "patterns" in p:
                p["patterns"] = {**p["patterns"], "scan_since": since}
        orders = self._fn(data, p).orders
        return apply_variant(orders, self.variant, self.variant_name)

    # ---------- kinh nghiệm ----------
    def simulator(self, data: MarketData, bars: Bars) -> OrderSimulator:
        """Bộ mô phỏng lệnh như backtest (cùng chuỗi dời SL) trên dữ liệu đang có."""
        trails = {f"{self.variant_name}@{tf}": build_trail(data, bars, {**self.variant["trail"], "tf": tf})
                  for tf in trail_tfs(self.variant, data)} or None
        return OrderSimulator(bars, self._spec, self.p["risk_per_trade_money"],
                              self._cfg["backtest"]["slippage_points"], [], trails)

    def refresh_experience(self, data: MarketData, bars: Bars, now: pd.Timestamp) -> dict[str, tuple[int, float]]:
        """Trade nháp mọi tín hiệu trong lịch sử đang có (cùng bộ mô phỏng với backtest)."""
        self._experience = paper_trade(self._signals(data, None), self.simulator(data, bars))
        self.experience_at = now
        return self._experience.summary(self._learning_window)

    def needs_refresh(self, now: pd.Timestamp, hours: float) -> bool:
        return self.experience_at is None or now - self.experience_at >= pd.Timedelta(hours=hours)

    # ---------- quyết định ----------
    def decide(self, data: MarketData, since: pd.Timestamp, force: Force | None = None) -> list[Decision]:
        """Tín hiệu hình thành sau `since`, kèm lý do bị lọc (nếu có). `force`: thêm tín hiệu chiều ép mà các bộ lọc
        chiều đã bỏ (vẫn qua mọi bộ lọc khác; lớp học được miễn nếu `force.skip_learning`)."""
        orders = [o for o in self._signals(data, since) if o.time > since]
        if force is not None:
            params = force_params(self.p, force.overrides)
            forced = [o for o in self._signals(data, since, params) if o.time > since]
            orders = force_orders(orders, forced, force, bypassed(self.p, force.overrides))
        dropped: list[Outcome] = []
        if self.p.get("channel_bias"):
            fb = self._cfg["feeds"]["bias"]
            series = load_bias(self._cfg["feeds"]["db"], fb["channel"], fb["symbol"])
            exempt = force is not None and "channel_bias" in force.overrides
            kept = [o for o in orders if exempt and o.meta.get("manual_force")]
            orders, against = apply_bias([o for o in orders if not (exempt and o.meta.get("manual_force"))], series,
                                         self.p["channel_bias"]["valid_days"], self.p["channel_bias"]["mode"])
            orders = sorted(orders + kept, key=lambda o: o.time)
            dropped += against
        if self.p.get("learning"):
            if self._experience is None:
                raise RuntimeError("chưa có kinh nghiệm: gọi refresh_experience trước")
            if force is not None and force.skip_learning:
                orders = exempt_learning(orders, self._experience, self.p["learning"], force)
            orders, gated = gate(orders, self._experience, self.p["learning"])
            dropped += gated
        return [Decision(o, None) for o in orders] + [Decision(o.order, o.reason) for o in dropped]

    def late_checks(self, data: MarketData, bars: Bars, now: pd.Timestamp, before: pd.Timestamp, taken: set[str],
                    price: Callable[[Direction], float], lc: dict, force: Force | None = None) -> list[LateCheck]:
        """Tín hiệu qua bộ lọc, hình thành trong `max_age_hours` gần nhất nhưng trước `before` (bot không tự vào),
        chưa có lệnh (`taken`) → kiểm tra còn vào trễ được không."""
        since = now - pd.Timedelta(hours=lc["max_age_hours"])
        orders = [x.order for x in self.decide(data, since, force)
                  if x.reject is None and x.order.time < before and x.order.key not in taken]
        if not orders:
            return []
        sim = self.simulator(data, bars)
        # kết quả R không phụ thuộc khối lượng: mô phỏng với rủi ro lớn để không bị loại vì lot nhỏ hơn tối thiểu
        risk = self.p["risk_per_trade_money"] * lc.get("paper_risk_multiplier", 1000)
        return [late_entry.check(o, sim.run(o, risk), price(o.direction), now, lc) for o in orders]

    def experience_summary(self) -> dict[str, tuple[int, float]]:
        return self._experience.summary(self._learning_window) if self._experience is not None else {}

    # ---------- dời SL ----------
    def trail_level(self, data: MarketData, bars: Bars, tf: str, direction: Direction,
                    entry_time: pd.Timestamp) -> float | None:
        """Mức SL theo swing khung `tf` xác nhận SAU lúc vào lệnh, tại nến gốc mới nhất (như backtest)."""
        if not self.variant.get("trail"):
            return None
        series = build_trail(data, bars, {**self.variant["trail"], "tf": tf})
        fill = bars.index_at(entry_time)
        last = len(bars) - 1
        if last < 0 or series.confirmed_at[direction][last] <= fill:
            return None
        level = float(series.level[direction][last])
        return level if np.isfinite(level) else None

    # ---------- thoát theo tín hiệu sau giờ vào ----------
    def deferred_exits(self, data: MarketData) -> dict[str, pd.Timestamp]:
        """Giờ thoát chỉ biết sau khi vào lệnh (vd Ichimoku: lần Tenkan cắt ngược Kijun đầu tiên), tính lại trên nến đã
        đóng mỗi chu kỳ → khoá lệnh: giờ thoát — như `exit_at` của backtest."""
        out: dict[str, pd.Timestamp] = {}
        for trigger, exits in DEFERRED_EXITS.items():
            if trigger in self.p.get("triggers", ()):
                out.update(exits(data, self.p[trigger], self.p["code"]))
        return out

    def stop_distance(self, order: Order, price: float) -> float | None:
        """Khoảng SL khi vào lệnh ở `price` (market): SL tuyệt đối nếu có, nếu không dùng sl_dist."""
        if order.sl is not None:
            dist = (price - order.sl) * int(order.direction)
        else:
            dist = order.sl_dist
        return float(dist) if dist is not None and dist > 0 else None
