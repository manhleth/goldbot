"""Ép chiều bằng tay: điều chỉnh (execution/manual_bias.py) + tín hiệu bỏ qua bộ lọc chiều (playbook/live_engine.py)."""
import pandas as pd
import pytest

from core.types import Direction
from execution import manual_bias as mb
from playbook.live_engine import Force, OneEngine, bypassed, force_orders, force_params
from playbook.orders import Order, Signals

T0 = pd.Timestamp("2026-12-14 08:00", tz="UTC")
OVERRIDES = {"trend_filter": {"mode": "off"}, "macro": {"mode": "off"}, "channel": None}


def _order(direction: Direction, hour: int, kind: str = "flag@H2") -> Order:
    t = T0 + pd.Timedelta(hours=hour)
    return Order(f"m:{kind}:{t:%Y%m%d%H%M}:{direction.name}", t, direction, "market", sl_dist=10.0)


def test_force_item_blocks_opposite_and_needs_risk_ack():
    with pytest.raises(ValueError):
        mb.new_item(None, T0, release_above=4100.0, force="BUY")                 # chưa xác nhận rủi ro
    with pytest.raises(ValueError):
        mb.new_item(None, T0, hours=4, force="BOTH", risk_ack=True)
    item = mb.new_item(None, T0, release_above=4100.0, force="BUY", risk_ack=True, against=["H4", "D1"])
    assert item["block"] == "SELL" and item["force"] == "BUY" and item["against"] == ["H4", "D1"]
    now = T0 + pd.Timedelta(hours=1)
    assert mb.block_reason([item], "SELL", now, None) == "manual_bias"
    assert mb.block_reason([item], "BUY", now, None) is None
    assert mb.active_force([item], now, None)["id"] == item["id"]
    assert mb.active_force([{**item, "ended_by": "manual"}], now, None) is None


def test_conflict_between_force_and_block_of_same_direction():
    block_buy = mb.new_item("BUY", T0, hours=24)
    force_buy = mb.new_item(None, T0, hours=24, force="BUY", risk_ack=True)
    force_sell = mb.new_item(None, T0, hours=24, force="SELL", risk_ack=True)
    now = T0 + pd.Timedelta(hours=1)
    assert mb.conflict([block_buy], force_buy, now)["id"] == block_buy["id"]
    assert mb.conflict([force_buy], block_buy, now)["id"] == force_buy["id"]
    assert mb.conflict([force_buy], force_sell, now)["id"] == force_buy["id"]    # ép ngược nhau = chặn cả hai
    assert mb.conflict([mb.new_item("SELL", T0, hours=24)], force_buy, now) is None
    assert mb.conflict([{**block_buy, "ended_by": "manual"}], force_buy, now) is None


def test_force_params_only_override_enabled_filters():
    p = {"trend_filter": {"tf": "H4", "fast": 50, "slow": 200}, "macro": None, "channel": {"tf": "D1"}}
    out = force_params(p, OVERRIDES)
    assert out["trend_filter"] == {"tf": "H4", "fast": 50, "slow": 200, "mode": "off"}
    assert out["macro"] is None and out["channel"] is None                       # macro đang tắt: không bật thêm
    assert p["trend_filter"].get("mode") is None                                 # không sửa tham số gốc
    assert bypassed(p, OVERRIDES) == ["lọc EMA xu hướng", "kênh D1"]


def test_force_orders_add_only_forced_direction_signals_filters_dropped():
    normal = [_order(Direction.SELL, 1), _order(Direction.BUY, 2)]
    forced = [*normal, _order(Direction.BUY, 3), _order(Direction.SELL, 4, "tl_bounce@H2")]
    force = Force(Direction.BUY, OVERRIDES, "abc12345", "chờ 4100")
    out = force_orders(normal, forced, force, ["lọc EMA xu hướng"])
    assert [o.key for o in out] == [o.key for o in forced[:3]]                  # SELL thêm vào không có
    extra = out[2]
    assert extra.meta["manual_force"] == "abc12345"
    assert "Ép BUY bằng tay (#abc12345): bỏ qua lọc EMA xu hướng — chờ 4100" in extra.reasons
    assert all("manual_force" not in o.meta for o in out[:2])                    # tín hiệu thường giữ nguyên


def test_engine_decide_with_force_passes_bot_signals_that_trend_filter_dropped():
    def fn(data, p):  # giả lập phương pháp: lọc EMA (mode with) chỉ cho SELL, mode off cho cả hai chiều
        orders = [_order(Direction.SELL, 1), _order(Direction.BUY, 2)]
        if (p["trend_filter"] or {}).get("mode", "with") == "with":
            orders = [o for o in orders if o.direction == Direction.SELL]
        return Signals(orders, [])

    engine = OneEngine.__new__(OneEngine)
    engine.p, engine.variant, engine.variant_name, engine._fn = {"trend_filter": {"tf": "H4"}}, {}, "hold_tf", fn
    engine._cfg, engine._experience = {}, None
    assert [d.order.direction for d in engine.decide(None, T0)] == [Direction.SELL]
    decisions = engine.decide(None, T0, Force(Direction.BUY, OVERRIDES, "id1"))
    assert [(d.order.direction, d.reject) for d in decisions] == [(Direction.SELL, None), (Direction.BUY, None)]
    assert decisions[1].order.meta["manual_force"] == "id1"


def test_force_skip_learning_exempts_only_forced_direction_that_learning_would_block():
    from playbook.learning import Experience
    good = T0 - pd.Timedelta(days=1)
    exp = Experience({"good@H4": [good] * 5}, {"good@H4": [1.0] * 5})               # flag@H2 chưa có kết quả nháp
    orders = [_order(Direction.SELL, 1), _order(Direction.BUY, 2), _order(Direction.BUY, 3, "good@H4")]

    def fn(data, p):
        return Signals(orders, [])

    engine = OneEngine.__new__(OneEngine)
    engine.p = {"trend_filter": None, "learning": {"min_trades": 5, "window": 20, "min_expectancy": 0.0}}
    engine.variant, engine.variant_name, engine._fn, engine._cfg, engine._experience = {}, "hold_tf", fn, {}, exp
    rejects = {d.order.key: d.reject for d in engine.decide(None, T0, Force(Direction.BUY, OVERRIDES, "id1"))}
    assert list(rejects.values()).count("learning_insufficient") == 2               # mặc định: ép không miễn lớp học
    decisions = engine.decide(None, T0, Force(Direction.BUY, OVERRIDES, "id1", skip_learning=True))
    by_key = {d.order.key: d for d in decisions}
    sell, buy, good_buy = (by_key[o.key] for o in orders)
    assert sell.reject == "learning_insufficient"                                     # chiều ngược ép vẫn qua lớp học
    assert buy.reject is None and buy.order.meta["manual_force"] == "id1"
    assert "Ép BUY bằng tay (#id1): bỏ qua lớp học (learning_insufficient)" in buy.order.reasons
    assert good_buy.reject is None and "manual_force" not in good_buy.order.meta     # tự qua lớp học: giữ nguyên
