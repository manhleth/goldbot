"""Hợp lưu (playbook/confluence.py, docs/knowledge/confluence.md)."""
import numpy as np
import pandas as pd

from core.types import Direction
from playbook import confluence as cf
from playbook.common import MarketData
from playbook.orders import Order

T0 = pd.Timestamp("2025-01-06 00:00", tz="UTC")


def _bars(o, h, l, c, freq="1h"):
    times = pd.date_range(T0, periods=len(c), freq=freq)
    return pd.DataFrame({"time": times, "close_time": times + (times[1] - times[0]),
                         "open": np.asarray(o, float), "high": np.asarray(h, float), "low": np.asarray(l, float),
                         "close": np.asarray(c, float)})


def _ctx(n=50, ema=101.0, fib=99.0, families=("ema", "round", "fib"), atr=10.0):
    """Khung ngữ cảnh H4 dựng tay: EMA, một mức Fibo hỗ trợ, số tròn 50, tol = 0,3 × 10 = 3."""
    times = pd.date_range(T0, periods=n, freq="4h") + pd.Timedelta(hours=4)
    close = cf._utc(pd.Series(times))
    fibs = np.full((n, 3), np.nan)
    fibs[:, 0] = fib
    nan = np.full(n, np.nan)
    return cf.Context("H4", close, close[1] - close[0], np.full(n, atr), np.full(n, ema),
                      {1: fibs, -1: np.full((n, 3), np.nan)}, {1: nan, -1: nan}, {1: np.zeros(n), -1: np.zeros(n)},
                      {1: [[] for _ in range(n)], -1: [[] for _ in range(n)]}, families, 0.3, 50.0)


def test_fib_levels_known_after_swing_confirmed_and_expire_above_top():
    up = list(np.linspace(100, 130, 16))
    down = [128, 126, 124, 122, 121]
    c = up + down + [125, 132]  # nến cuối vượt đỉnh nhịp 130.5
    h = [x + 0.5 for x in c]
    l = [x - 0.5 for x in c]
    df = _bars(c, h, l, c, "4h")
    atr = np.full(len(df), 2.0)
    lv = cf._fib_levels(df, atr, {"swing": 2, "leg_bars": 30, "min_leg_atr": 3.0})[1]
    s = 15  # đỉnh swing (130.5), xác nhận khi nến s + 2 đóng
    assert np.isnan(lv[s + 1]).all()  # chưa xác nhận → chưa có mức (không nhìn trước)
    top, root = 130.5, 99.5
    assert np.allclose(lv[s + 2], [top - x * (top - root) for x in cf.FIB_LEVELS])
    assert np.isnan(lv[-1]).all()  # vượt đỉnh nhịp → hết hiệu lực


def test_families_at_counts_each_family_once_within_tolerance():
    ctx = _ctx()
    t = T0 + pd.Timedelta(hours=40)
    assert cf.families_at(ctx, t, 1, 100.0, None) == ["ema", "fib", "round"]
    assert cf.families_at(ctx, t, 1, 103.5, None) == ["ema"]  # Fibo 99 và số tròn 100 cách > 3
    assert cf.families_at(ctx, t, 1, 100.0, None, ("round",)) == ["ema", "fib"]
    assert cf.families_at(ctx, t, -1, 100.0, None) == ["ema", "round"]  # Fibo chỉ có ở chiều BUY


def _pin_frame(extra=()):
    """H1: giá trên 106 rồi hồi về, nến búa chạm 100.3 đóng 104 (+ các nến thêm)."""
    o = [108, 107, 106.5, 103.5] + [e[0] for e in extra]
    c = [107, 106.5, 106, 104] + [e[1] for e in extra]
    h = [108.5, 107.5, 107, 104.5] + [e[2] for e in extra]
    l = [106.5, 106, 105.5, 100.3] + [e[3] for e in extra]
    return _bars(o, h, l, c)


CFG = {"factors": {"atr": 2}, "trigger_tf": "H1", "min_families": 3, "touch_atr": 0.2, "sl_buffer_atr": 0.2,
       "max_sl_atr": 2.0, "cooldown_bars": 10,
       "trigger": {"pin_wick_body_ratio": 2.0, "pin_min_wick_range": 0.5, "doji_body_ratio": 0.1}}


def test_entry_at_cluster_of_three_families_with_sl_below_cluster(monkeypatch):
    monkeypatch.setattr(cf, "context", lambda data, cfg: _ctx())
    df = _pin_frame()
    orders = cf.confluence_entries(MarketData({"H1": df}, "America/New_York", 0.01, "H1"), CFG, "x")
    assert len(orders) == 1
    o = orders[0]
    assert o.direction == Direction.BUY and o.key.startswith("x:confluence@H1:")
    assert o.meta["conf"]["families"] == ["ema", "fib", "round"]
    atr = cf.ind.atr(df, 2).to_numpy(float)[3]
    assert np.isclose(o.sl_dist, 104 - (99.0 - 0.2 * atr))  # dưới mức thấp nhất của cụm (Fibo 99)


def test_entry_needs_min_families_and_cooldown(monkeypatch):
    monkeypatch.setattr(cf, "context", lambda data, cfg: _ctx(ema=120.0))  # EMA xa → còn 2 loại
    data = MarketData({"H1": _pin_frame()}, "America/New_York", 0.01, "H1")
    assert cf.confluence_entries(data, CFG, "x") == []
    assert len(cf.confluence_entries(data, {**CFG, "min_families": 2}, "x")) == 1
    monkeypatch.setattr(cf, "context", lambda data, cfg: _ctx())
    again = [(105, 106, 106.5, 104.5), (104.5, 104, 104.8, 100.4)]  # búa thứ hai cùng cụm, vài nến sau
    data = MarketData({"H1": _pin_frame(again)}, "America/New_York", 0.01, "H1")
    assert len(cf.confluence_entries(data, CFG, "x")) == 1


def _tl_order(t, level, d=Direction.BUY):
    return Order(f"x:tl_bounce@H4:{t:%Y%m%d%H%M}:{d.name}", t, d, "market", sl_dist=3.0,
                 meta={"tf": "H4", "tl_level": level, "entry": level + 1})


def test_apply_confluence_requires_families_and_mtf(monkeypatch):
    ctx = _ctx()
    t = T0 + pd.Timedelta(hours=40)
    orders = [_tl_order(t, 100.0), _tl_order(t + pd.Timedelta(hours=1), 110.0)]
    rise = _bars(*(np.arange(60, dtype=float) + 50,) * 4)
    data = MarketData({"H1": rise}, "America/New_York", 0.01, "H1")
    kept = cf.apply_confluence(orders, data, {"require": {"tl_bounce": 1}}, ctx, None)
    assert [o.meta["conf"]["n"] for o in kept] == [3]
    mtf = {"tfs": ["H1"], "fast": 2, "slow": 3}
    sells = [_tl_order(t, 100.0, Direction.SELL)]
    assert cf.apply_confluence(sells, data, {"mtf": {**mtf, "mode": "block"}}, ctx, None) == []
    scaled = cf.apply_confluence(sells, data, {"mtf": {**mtf, "mode": "risk", "risk": 0.5}}, ctx, None)
    assert scaled[0].risk_scale == 0.5 and scaled[0].meta["conf"]["frames"] == {"H1": 1}
    buys = cf.apply_confluence(orders[:1], data, {"mtf": {**mtf, "mode": "block"}}, ctx, None)
    assert buys[0].meta["conf"]["mtf"] is True
    own = Order("x:confluence@H1:1:BUY", t, Direction.BUY, "market", sl_dist=3.0,
                meta={"conf": {"group": "confluence", "families": ["ema"], "n": 1}})
    assert cf.apply_confluence([own], data, {"require": {"tl_bounce": 1}, "mtf": {**mtf, "mode": "block"}},
                               ctx, None) == [own]  # lệnh C2 giữ nguyên
