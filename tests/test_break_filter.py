import numpy as np
import pandas as pd

from core.types import Direction
from playbook.break_filter import filter_breaks, lookback
from playbook.common import MarketData
from playbook.orders import MARKET, Order

T0 = pd.Timestamp("2025-01-06 00:00", tz="UTC")
ZONE = [109.0, 111.0]


def _frame(closes, freq="1h"):
    c = np.asarray(closes, float)
    times = pd.date_range(T0, periods=len(c), freq=freq)
    step = times[1] - times[0]
    return pd.DataFrame({"time": times, "close_time": times + step, "open": c, "high": c + 0.5, "low": c - 0.5,
                         "close": c})


def _data(h1, d1=None):
    return MarketData({"H1": h1, "D1": d1 if d1 is not None else _frame(np.linspace(50, 150, 300), "1D")},
                      "America/New_York", 0.01, "H1")


def _order(df, k, kind="squeeze_break", d=1):
    close = float(df["close"].iat[k])
    return Order(f"x:{kind}@H1:{k}:BUY", df["close_time"].iat[k], Direction(d), MARKET, sl_dist=close - 105.0,
                 meta={"tf": "H1", "kind": kind, "entry": close, "line": 111.0, "extreme": 105.0,
                       "reversal_zone": ZONE})


BASE = [104, 106, 108, 107, 105, 104, 106, 108, 107, 105]


def test_confirm_moves_entry_to_confirming_bar_and_keeps_sl_price():
    df = _frame([*BASE, 113, 114])
    o = filter_breaks(_data(df), [_order(df, 10)], {"confirm_closes": 2})[0]
    assert o.time == df["close_time"].iat[11] and o.meta["entry"] == 114.0
    assert o.meta["entry"] - o.sl_dist == 105.0          # SL giữ nguyên mức giá
    assert not o.meta.get("blocked")


def test_confirm_fails_when_next_close_back_inside_and_waits_without_next_bar():
    df = _frame([*BASE, 113, 110])
    assert filter_breaks(_data(df), [_order(df, 10)], {"confirm_closes": 2})[0].meta["blocked"] == "unconfirmed"
    df = _frame([*BASE, 113])
    assert filter_breaks(_data(df), [_order(df, 10)], {"confirm_closes": 2}) == []   # chưa có nến xác nhận


def test_sideway_inside_zone_is_blocked():
    df = _frame([104, 110, 110.5, 109.5, 110, 106, 110, 108, 110, 109.8, 113])
    cfg = {"sideway": {"bars": 10, "max_frac": 0.2}}
    assert filter_breaks(_data(df), [_order(df, 10)], cfg)[0].meta["blocked"] == "sideway"
    df = _frame([*BASE, 113])
    assert not filter_breaks(_data(df), [_order(df, 10)], cfg)[0].meta.get("blocked")


def test_trend_filter_blocks_against_d1_ema():
    df = _frame([*BASE, 113])
    cfg = {"trend": {"tf": "D1", "fast": 5, "slow": 20}}
    up = _frame(np.linspace(50, 150, 300), "1D")
    down = _frame(np.linspace(150, 50, 300), "1D")
    up["time"] = down["time"] = up["time"] - pd.Timedelta(days=299)
    up["close_time"] = down["close_time"] = up["time"] + pd.Timedelta(days=1)
    assert not filter_breaks(_data(df, up), [_order(df, 10)], cfg)[0].meta.get("blocked")
    assert filter_breaks(_data(df, down), [_order(df, 10)], cfg)[0].meta["blocked"] == "against_trend"


def test_other_kinds_untouched_and_lookback():
    df = _frame([*BASE, 113])
    o = _order(df, 10, kind="double_bottom")
    assert filter_breaks(_data(df), [o], {"confirm_closes": 2, "trend": {"tf": "D1", "fast": 5, "slow": 20}}) == [o]
    assert lookback({"confirm_closes": 2}, ["H4", "D1"]) == pd.Timedelta(days=3)
    assert lookback(None, ["D1"]) == pd.Timedelta(0)
