import numpy as np
import pandas as pd

from core.types import Direction
from playbook import methods_trendline as mt

B, S = Direction.BUY, Direction.SELL
P = {"code": "x", "touch_atr": 0.2, "sl_buffer_atr": 0.2, "tp_r": 2.0, "max_entries_per_line": 1,
     "require_channel": False, "line_tf": "H1", "tf": "H1"}


def _projected(open_, close, low, channel=np.nan):
    n = len(close)
    t = pd.date_range("2026-01-01", periods=n, freq="1h", tz="UTC")
    df = pd.DataFrame({"time": t, "close_time": t + pd.Timedelta(hours=1), "open": open_, "high": np.maximum(open_, close) + 1,
                       "low": low, "close": close})
    nan = np.full(n, np.nan)
    return mt.Projected(df, None, df["time"], np.arange(n, dtype=float), {B: np.full(n, 100.0), S: nan},
                        {B: np.full(n, channel), S: nan}, {B: np.zeros(n, int), S: np.full(n, -1)}, np.full(n, 10.0), None)


def _orders(monkeypatch, pr, **extra):
    monkeypatch.setattr(mt, "_project", lambda data, p: pr)
    return mt.tl_bounce(None, {**P, **extra}).orders


def test_bounce_requires_strong_reaction_body(monkeypatch):
    weak = _projected(np.array([101.0]), np.array([102.0]), np.array([99.5]))      # thân 1 = 0.1 ATR
    strong = _projected(np.array([101.0]), np.array([106.0]), np.array([99.5]))    # thân 5 = 0.5 ATR
    assert len(_orders(monkeypatch, weak)) == 1
    assert _orders(monkeypatch, weak, min_body_atr=0.3) == []
    orders = _orders(monkeypatch, strong, min_body_atr=0.3)
    assert len(orders) == 1 and orders[0].direction == B
    assert orders[0].sl_dist == 106.0 - (99.5 - 2.0)                                # dưới đáy nến − 0.2 ATR


def test_exclude_channel_keeps_single_trendline_only(monkeypatch):
    pr = _projected(np.array([101.0]), np.array([106.0]), np.array([99.5]), channel=130.0)
    assert len(_orders(monkeypatch, pr)) == 1
    assert _orders(monkeypatch, pr, exclude_channel=True) == []


def test_bounce_order_keeps_trendline_coordinates_for_chart(monkeypatch):
    from types import SimpleNamespace
    from playbook.trendlines import Line
    pr = _projected(np.array([101.0, 100.5, 101.0]), np.array([100.6, 105.0, 101.5]), np.array([99.0, 99.5, 100.0]))
    line = Line(0, 95.0, 1, 100.0, 3)
    pr = mt.Projected(pr.df, SimpleNamespace(history={B: [line] * 3, S: [None] * 3}), pr.line_times, pr.position,
                      pr.value, pr.channel, pr.line_id, pr.atr, None)
    orders = _orders(monkeypatch, pr)
    assert orders and orders[0].meta["draw_tf"] == P["line_tf"]
    assert orders[0].meta["edges"] == [[str(pr.df["time"].iat[0]), 95.0, str(pr.df["time"].iat[1]), 100.0]]
    assert "tf" not in orders[0].meta  # không đụng bộ lọc theo khung mẫu hình
