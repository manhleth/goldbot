import dataclasses

import numpy as np
import pandas as pd

from core.types import Direction
from playbook import reversal_zone as rz
from playbook.orders import MARKET, Order
from playbook.sr_zones import ZoneBook

ZONES = np.array([[2000.0, 2010.0], [1900.0, 1905.0]])
T = pd.Timestamp("2025-01-06 08:00", tz="UTC")


def test_zone_at_requires_extreme_inside_padded_zone_behind_entry():
    # SELL: đỉnh mô hình 2012 nằm trong vùng kháng cự 2000–2010 nới 0.5 × ATR 6 = 3
    assert rz._zone_at(ZONES, 6.0, -1, 1980.0, 2012.0, 0.5).tolist() == [2000.0, 2010.0]
    assert rz._zone_at(ZONES, 6.0, -1, 1980.0, 2014.0, 0.5) is None      # vượt quá phần nới
    assert rz._zone_at(ZONES, 6.0, -1, 2005.0, 2008.0, 0.5) is None      # giá vào nằm trong vùng: vùng không ở phía sau
    # BUY: đáy mô hình 1899 tại vùng hỗ trợ 1900–1905
    assert rz._zone_at(ZONES, 6.0, 1, 1950.0, 1899.0, 0.5).tolist() == [1900.0, 1905.0]
    assert rz._zone_at(np.empty((0, 2)), 6.0, 1, 1950.0, 1899.0, 0.5) is None


def _order(d: Direction, entry: float, extreme: float) -> Order:
    return Order(f"x:double_top@H4:{T:%Y%m%d%H%M}:{d.name}:{entry:g}", T, d, MARKET, sl_dist=abs(entry - extreme) + 1,
                 reasons=("double_top H4",), meta={"kind": "double_top", "entry": entry, "extreme": extreme})


def _run(monkeypatch, zone: dict, orders: list[Order]) -> list[Order]:
    book = ZoneBook(np.array([np.datetime64("2024-01-01")], dtype="datetime64[ns]"), [ZONES], np.array([6.0]))
    monkeypatch.setattr(rz, "build_book", lambda data, cfg: book)
    monkeypatch.setattr(rz, "_scan", lambda data, cfg, code, since: orders)
    return rz.reversal_zone(None, {"zones": {}, "zone": zone}, "x")


def test_require_mode_keeps_only_patterns_at_zone(monkeypatch):
    at_zone, away = _order(Direction.SELL, 1980.0, 2012.0), _order(Direction.SELL, 1950.0, 1970.0)
    out = _run(monkeypatch, {"mode": "require", "near_atr": 0.5}, [at_zone, away])
    assert len(out) == 1 and out[0].meta["reversal_zone"] == [2000.0, 2010.0]


def test_bonus_mode_scales_risk_outside_zone(monkeypatch):
    at_zone, away = _order(Direction.SELL, 1980.0, 2012.0), _order(Direction.SELL, 1950.0, 1970.0)
    out = _run(monkeypatch, {"mode": "bonus", "near_atr": 0.5, "in_mult": 1.0, "out_mult": 0.5}, [at_zone, away])
    assert [o.risk_scale for o in out] == [1.0, 0.5]
    assert out[1].meta["reversal_zone"] is None


def _structure(trend, max_bars=3):
    times = pd.date_range("2025-01-01", periods=len(trend), freq="4h", tz="UTC")
    flip, last = [], -1
    for k, v in enumerate(trend):
        if k and v and v == -trend[k - 1]:
            last = k
        flip.append(last)
    return rz.Structure("H4", times.tz_localize(None).to_numpy(), np.array(trend), np.array(flip), max_bars), times


def test_choch_requires_recent_flip_in_order_direction():
    s, times = _structure([1, 1, 1, -1, -1, -1, -1, -1])
    assert rz.choch_at(s, times[4], -1) == times[3]          # CHoCH giảm ở nến 3, cách 1 nến
    assert rz.choch_at(s, times[4], 1) is None                # cấu trúc đang giảm → không BUY
    assert rz.choch_at(s, times[7], -1) is None               # quá 3 nến từ lúc đổi chiều
    assert rz.choch_at(s, times[2], -1) is None               # chưa đổi chiều


def test_tp_is_nearer_of_pattern_height_and_sr_zone():
    o = dataclasses.replace(_order(Direction.SELL, 1980.0, 2012.0), meta={"entry": 1980.0, "target": 1940.0})
    zones = np.array([[1950.0, 1955.0]])                      # vùng hỗ trợ cách 25 → gần hơn chiều cao 40
    assert rz._tp_dist(o, zones, 6.0, 0.1) == (25.0 - 0.6, "vùng S/R")
    assert rz._tp_dist(o, np.empty((0, 2)), 6.0, 0.1) == (40.0, "chiều cao mô hình")


TC = {"max_sl_atr": 3.0, "zone_buffer_atr": 0.1, "min_rr": 1.5, "max_hold_bars": 30, "risk_mult": 0.5}


def _signal(entry, sl_dist, target):
    return Order("x:double_top@H4:1:SELL", T, Direction.SELL, MARKET, sl_dist=sl_dist,
                 meta={"kind": "double_top", "tf": "H4", "entry": entry, "target": target, "extreme": entry + sl_dist})


def test_trade_orders_fixed_tp_no_trail_half_risk_and_rr_filter():
    book = ZoneBook(np.array([np.datetime64("2024-01-01")], dtype="datetime64[ns]"), [np.empty((0, 2))], np.array([6.0]))
    good, poor, wide = _signal(1980.0, 10.0, 1950.0), _signal(1980.0, 10.0, 1968.0), _signal(1980.0, 20.0, 1900.0)
    out = rz.trade_orders([good, poor, wide], TC, book, lambda o: 6.0)  # poor: R:R 1.2; wide: SL > 3 ATR
    assert len(out) == 1
    o = out[0]
    assert o.tp_dist == 30.0 and o.tp is None and o.risk_scale == 0.5 and o.max_hold == pd.Timedelta(hours=120)
    assert o.meta["keep_tp"] and o.meta["no_trail"] and o.meta["no_learning"] and o.meta["group"] == "reversal"


def test_regime_lets_new_direction_through_and_blocks_old():
    r = rz.Regime(T, T + pd.Timedelta(days=5), -1, 2012.2, "x")
    sell = Order("a", T + pd.Timedelta(hours=8), Direction.SELL, MARKET, sl_dist=5.0)
    buy = Order("b", T + pd.Timedelta(hours=8), Direction.BUY, MARKET, sl_dist=5.0)
    later = Order("c", T + pd.Timedelta(days=6), Direction.BUY, MARKET, sl_dist=5.0)
    kept, blocked = rz.apply_regime([sell, buy, later], [r])
    assert [o.key for o in kept] == ["a", "c"] and [o.key for o in blocked] == ["b"]
    assert kept[0].meta["regime"]["invalid"] == 2012.2 and "regime" not in kept[1].meta


def test_obstacle_min_gap_skips_near_zones():
    import numpy as np
    from playbook.sr_zones import obstacle
    zones = np.array([[99.0, 101.0], [103.0, 104.0], [110.0, 111.0]])
    assert obstacle(zones, 1, 100.0) == 0.0                 # đang trong vùng
    assert obstacle(zones, 1, 100.0, 2.0) == 3.0            # bỏ vùng chứa giá + vùng không đủ xa → 103
    assert obstacle(zones, 1, 100.0, 5.0) == 10.0
    assert obstacle(zones, -1, 100.0, 0.5) is None
