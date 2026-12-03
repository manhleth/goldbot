import numpy as np
import pandas as pd

from playbook import tl_zone as tz
from playbook.sr_zones import ZoneBook
from playbook.trendlines import Line, LineBreak
from core.types import Direction

CFG = {"lines": {"atr": 3}, "touch_bars": 6, "min_line_bars": 5, "invalid_atr": 0.5, "sl_buffer_atr": 0.3,
       "max_sl_atr": 5.0}


def _df(prices, low_at=None):
    t = pd.date_range("2026-01-01", periods=len(prices), freq="1D", tz="UTC")
    p = np.asarray(prices, float)
    df = pd.DataFrame({"time": t, "close_time": t + pd.Timedelta(days=1), "open": p, "high": p + 1, "low": p - 1,
                       "close": p, "tick_volume": 1.0})
    if low_at is not None:
        df.loc[low_at[0], "low"] = low_at[1]
    return df


def _book(df, zone):
    return ZoneBook(np.array([df["time"].iat[0].tz_localize(None).to_datetime64()]), [np.array([zone])], np.array([2.0]))


def _run(df, book, brk, monkeypatch):
    monkeypatch.setattr(tz, "_breaks", lambda frame, p: [brk])
    return tz._scan(df, "D1", book, CFG, "x")


def test_buy_when_resistance_line_breaks_after_support_touch(monkeypatch):
    df = _df(np.r_[np.linspace(120, 101, 20), [102, 103, 106]], low_at=(19, 99.0))   # chạm vùng 98–100 ở nến 19
    brk = LineBreak(22, Line(5, 116.0, 15, 106.0, 3), Direction.SELL)                 # đường nối đỉnh bị phá lên
    orders = _run(df, _book(df, [98.0, 100.0]), brk, monkeypatch)
    assert len(orders) == 1 and orders[0].direction == Direction.BUY
    assert orders[0].time == df["close_time"].iat[22] and orders[0].meta["zone"] == [98.0, 100.0]
    assert orders[0].sl_dist > 106.0 - 99.0                                           # SL dưới đáy chạm vùng + đệm


def test_no_signal_without_zone_touch_or_after_close_through_zone(monkeypatch):
    brk = LineBreak(22, Line(5, 116.0, 15, 106.0, 3), Direction.SELL)
    df = _df(np.r_[np.linspace(120, 104, 20), [105, 105, 107]])                       # không chạm vùng
    assert _run(df, _book(df, [98.0, 100.0]), brk, monkeypatch) == []
    df = _df(np.r_[np.linspace(120, 101, 20), [95, 103, 106]])                        # đóng cửa xuyên cạnh xa 98
    assert _run(df, _book(df, [98.0, 100.0]), brk, monkeypatch) == []
