"""Giới hạn danh mục khi mô phỏng: số lệnh cùng lúc, số lệnh mỗi ngày giao dịch, khối lượng theo % equity (lãi kép)."""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from playbook.orders import Order
from playbook.simulator import OrderSimulator, Outcome
from risk.management import trading_date
from risk.sizing import SymbolSpec, capped_risk


@dataclass(frozen=True)
class Limits:
    max_positions: int
    max_per_day: int | None = None     # số lệnh KHỚP tối đa mỗi ngày giao dịch (None = không giới hạn)
    risk_pct: float | None = None      # % equity rủi ro mỗi lệnh; None = số tiền cố định của simulator
    initial_equity: float = 1000.0
    risk_caps: tuple = ()              # chặn % rủi ro theo mốc vốn: ((vốn ≥ X$, % tối đa), ...)
    stacking: str | None = None        # lệnh cùng chiều: None/"all" = vào thêm tự do | "protected" | "none" (stack_reason)
    group_limits: tuple = ()           # ((nhóm meta["group"], số lệnh mở tối đa của nhóm), ...)
    separate: tuple = ()               # nhóm có suất riêng: không tính vào / không bị chặn bởi max_positions (chỉ group_limits)
    min_lot_risk_pct: float | None = None  # lot tính ra < tối thiểu: vẫn vào lot tối thiểu nếu lỗ tại SL ≤ % equity này

    @classmethod
    def from_params(cls, p: Mapping) -> "Limits":
        caps = tuple(tuple(c) for c in (p.get("risk_caps") or []))
        groups = tuple((g, int(n)) for g, n in (p.get("group_limits") or {}).items())
        return cls(p["max_positions"], p.get("max_per_day"), p.get("risk_pct"), p["initial_equity"], caps,
                   p.get("stacking"), groups, tuple(p.get("separate_groups") or ()), p.get("min_lot_max_risk_pct"))

    def group_cap(self, group: str | None) -> int | None:
        return dict(self.group_limits).get(group) if group else None


def stack_reason(policy: str | None, same_dir_protected: list[bool]) -> str | None:
    """Chống nhồi lệnh cùng chiều (một cú phá sinh nhiều lệnh → thắng/thua cả chùm).
    `same_dir_protected`: với mỗi lệnh cùng chiều đang mở, SL đã ở hòa vốn hoặc tốt hơn chưa.
    "none" = không mở thêm khi còn lệnh cùng chiều; "protected" = chỉ thêm khi mọi lệnh cùng chiều đã hết rủi ro."""
    if not same_dir_protected or policy in (None, "all"):
        return None
    if policy == "none":
        return "same_direction_open"
    if policy == "protected":
        return None if all(same_dir_protected) else "same_direction_at_risk"
    raise ValueError(f"stacking không hợp lệ: {policy}")


def _money(outcome: Outcome, spec: SymbolSpec) -> float:
    return spec.money(outcome.price_pnl(), 1.0)


def simulate(orders: list[Order], sim: OrderSimulator, limits: Limits, spec: SymbolSpec,
             sessions_cfg: Mapping) -> list[Outcome]:
    """Theo thứ tự thời gian: bỏ lệnh khi đã đủ lệnh chờ + vị thế, hoặc đủ số lệnh trong ngày giao dịch."""
    busy: list[Outcome] = []
    filled: list[Outcome] = []
    per_day: Counter = Counter()
    outcomes: list[Outcome] = []
    for order in sorted(orders, key=lambda o: o.time):
        start = sim.start_time(order)
        if start is None:
            continue
        busy = [o for o in busy if o.end is not None and o.end > start]
        day = trading_date(start, sessions_cfg)
        group = order.meta.get("group")
        own = group in limits.separate  # suất riêng: chỉ giới hạn theo nhóm
        shared = [o for o in busy if o.order.meta.get("group") not in limits.separate]
        if not own and len(shared) >= limits.max_positions:
            outcomes.append(Outcome(order, "skipped", "max_open_trades"))
            continue
        cap = limits.group_cap(group)
        if cap is not None and sum(o.order.meta.get("group") == group for o in busy) >= cap:
            outcomes.append(Outcome(order, "skipped", f"max_open_{group}"))
            continue
        if limits.max_per_day is not None and per_day[day] >= limits.max_per_day:
            outcomes.append(Outcome(order, "skipped", "max_trades_per_day"))
            continue
        same = [o.protected_at is not None and o.protected_at <= start for o in busy
                if o.status == "filled" and o.order.direction == order.direction]
        stacked = stack_reason(limits.stacking, same)
        if stacked:
            outcomes.append(Outcome(order, "skipped", stacked))
            continue
        risk_money = max_loss = None
        if limits.risk_pct is not None:
            equity = max(limits.initial_equity + sum(_money(o, spec) for o in filled if o.end <= start), 0.0)
            risk_money = equity * capped_risk(limits.risk_pct, limits.risk_caps, equity) / 100
            max_loss = equity * limits.min_lot_risk_pct / 100 if limits.min_lot_risk_pct else None
        outcome = sim.run(order, risk_money, max_loss)
        outcomes.append(outcome)
        if outcome.status == "filled":
            per_day[day] += 1
            filled.append(outcome)
        if outcome.start is not None and outcome.end is not None and outcome.end > outcome.start:
            busy.append(outcome)
    return outcomes
