import pandas as pd

from core.types import Direction
from playbook.late_entry import check
from playbook.orders import Order
from playbook.simulator import Leg, Outcome

T = pd.Timestamp("2026-11-30T00:00:00Z")
LC = {"max_age_hours": 48, "max_chase_r": 0.5}


def _order(direction=Direction.SELL, sl=110.0, exit_at=None) -> Order:
    return Order("one:flag@H1:x:SELL", T, direction, "market", sl=sl, exit_at=exit_at)


def _paper(order: Order, entry=100.0, sl=110.0, exit_reason="end_of_data", status="filled") -> Outcome:
    return Outcome(order, status, entry=entry, sl=sl, legs=[Leg(1.0, None, "single", 99.0, exit_reason)])


def test_valid_when_paper_trade_still_open():
    o = _order()
    c = check(o, _paper(o), price=102.0, now=T + pd.Timedelta(hours=3), lc=LC)
    assert c.reason is None
    assert c.chase_r == -0.2  # SELL vào ở giá cao hơn = tốt hơn 0.2R
    assert c.as_dict()["key"] == o.key
    assert c.as_dict()["tp"] == o.tp and c.as_dict()["meta"] == ({**o.meta, "sl_dist": o.sl_dist} if o.meta else None)


def test_invalid_cases():
    o = _order()
    now = T + pd.Timedelta(hours=3)
    assert check(o, _paper(o, exit_reason="sl"), 102.0, now, LC).reason == "late_closed"
    assert check(o, _paper(o, status="skipped"), 102.0, now, LC).reason == "late_not_filled"
    assert check(o, _paper(o), 111.0, now, LC).reason == "late_sl_hit"
    assert check(o, _paper(o), 94.0, now, LC).reason == "late_chased"  # đã chạy thuận 0.6R
    assert check(o, _paper(o), 102.0, T + pd.Timedelta(hours=49), LC).reason == "late_too_old"


def test_sl_from_paper_fill_when_order_uses_distance():
    o = Order("one:flag@H1:x:BUY", T, Direction.BUY, "market", sl_dist=10.0)
    c = check(o, _paper(o, entry=100.0, sl=90.0), 101.0, T + pd.Timedelta(hours=1), LC)
    assert (c.reason, c.sl, c.chase_r) == (None, 90.0, 0.1)


def test_expiry_respects_exit_at():
    o = _order(exit_at=T + pd.Timedelta(hours=5))
    c = check(o, _paper(o), 102.0, T + pd.Timedelta(hours=6), LC)
    assert c.reason == "late_too_old"
    assert c.expires == T + pd.Timedelta(hours=5)


def test_trend_modes_reclaim_allows_counter_trend_only_above_fast_ema():
    from playbook.methods_unified import _aligned

    trend = pd.DataFrame({"close_time": [T], "trend": [-1], "fast_side": [1]})   # xu hướng giảm, giá trên EMA50
    buy = Order("x:flag@H1:1:BUY", T + pd.Timedelta(hours=1), Direction.BUY, "market", sl_dist=1.0)
    sell = Order("x:flag@H1:1:SELL", T + pd.Timedelta(hours=1), Direction.SELL, "market", sl_dist=1.0)
    assert _aligned([buy, sell], trend, "with") == [sell]
    assert _aligned([buy, sell], trend, "with_reclaim") == [buy, sell]
    assert _aligned([buy, sell], trend.assign(fast_side=-1), "with_reclaim") == [sell]
