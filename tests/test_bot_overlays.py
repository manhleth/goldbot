"""Lớp vẽ của bot trên chart chính: trendline đa tỉ lệ (đang hiệu lực / vừa phá) và cạnh mẫu hình của setup."""
import json

import numpy as np
import pandas as pd

from data.candles import normalize
from journal.db import Journal
from playbook.common import MarketData
from web.services.bot_overlays import (chart_market, chart_structure, ichimoku_lines, key_channels, key_trendlines,
                                       key_zones, setups)
from tests.test_tl_scales import P, Data, _frame


def test_key_trendlines_keep_strongest_per_side_and_broken_line_being_retested():
    ov = {"extend_bars": 10, "lines_each_side": 1, "broken_near_atr": 50}
    lines = key_trendlines(Data(_frame()), {**P, "swings": [3, 8]}, ov)
    broken = [x for x in lines if x["state"] == "broken" and x["side"] == 1]
    assert len(broken) == 1, lines                        # tối đa 1 đường mỗi phía mỗi trạng thái
    line = broken[0]
    assert line["touches"] >= 3 and line["points"][0][0] < line["points"][1][0] < line["extend_to"]
    assert len(line["marks"]) >= 3                        # đánh dấu các đáy chạm đường
    far = key_trendlines(Data(_frame()), {**P, "swings": [3, 8]}, {**ov, "broken_near_atr": 0.01})
    assert not [x for x in far if x["state"] == "broken"]  # giá không còn ở gần đường đã phá → không vẽ


def test_setups_return_pattern_edges_of_run_since(tmp_path):
    edge = ["2026-11-01 00:00+00:00", 3500.0, "2026-11-03 00:00+00:00", 3520.0]
    with Journal(tmp_path / "j.db") as j:
        j.insert("signals", [
            {"run_id": "r1", "time": "2026-11-04T08:00:00+00:00", "setup": "flag", "setup_key": "one:flag@H4:x:BUY",
             "direction": "BUY", "accepted": 1, "meta": json.dumps({"tf": "H4", "edges": [edge],
                                                                    "breakout_time": "2026-11-04 04:00+00:00"})},
            {"run_id": "r2", "time": "2026-11-05T08:00:00+00:00", "setup": "flag", "setup_key": None, "direction": "SELL", "accepted": 0,
             "meta": json.dumps({"tf": "H4", "edges": [edge]})},
        ])
        out = setups(j, "r1", pd.Timestamp("2026-11-01", tz="UTC"), 10)
    assert len(out) == 1 and out[0]["accepted"] and out[0]["tf"] == "H4"
    assert out[0]["edges"][0][1] == 3500.0 and out[0]["breakout"] == int(pd.Timestamp("2026-11-04 04:00Z").timestamp())


def test_ichimoku_lines_use_own_trigger_or_swing_config():
    data = Data(_frame())
    ichi = {"tf": "H4", "periods": [9, 26, 52]}
    own = ichimoku_lines(data, {"triggers": ["patterns", "ichimoku"], "ichimoku": ichi}, {}, 50)
    assert own["own"] and own["tf"] == "H4" and len(own["tenkan"]) == 50
    other = ichimoku_lines(data, {"triggers": ["patterns"]}, {"ichimoku": ichi}, 50)  # bot day: vẽ Ichimoku bot swing
    assert not other["own"] and other["kijun"] == own["kijun"]
    assert ichimoku_lines(data, {"triggers": ["patterns"]}, {}, 50) is None


def _market(frames: dict) -> MarketData:
    return MarketData(frames, "America/New_York", 0.01, "M15")


def test_chart_structure_draws_zones_and_lines_of_chart_timeframe_only():
    h4 = _frame()
    data = _market({"M15": h4, "H4": h4})
    params = {"swing": 3, "lookback": 300, "max_age": None}
    sr = {"timeframes": {"D1": params}, "atr": 14, "tol_atr": 0.5, "min_touches": 2}
    oc = {"extend_bars": 10, "lines_each_side": 1, "broken_near_atr": 50, "zones_each_side": 2, "chart_max_bars": 500,
          "chart_sr": {"H4": params}}
    out = chart_structure(data, sr, {**P, "timeframes": ["D1"]}, None, oc, "H4")
    assert out["tf"] == "H4" and out["trendlines"] and {x["tf"] for x in out["trendlines"]} == {"H4"}
    assert out["sr"] and {z["tf"] for z in out["sr"]} == {"H4"}
    assert chart_structure(data, sr, P, None, {**oc, "chart_sr": {}}, "H4")["sr"] == []  # khung không có tham số vùng


def test_chart_market_falls_back_to_base_and_keeps_recent_bars():
    h4 = _frame()
    data = _market({"M15": h4, "H4": h4})
    assert chart_market(data, {}, "M5", 500)[0] == "M15"  # khung nhỏ hơn khung gốc → khung gốc
    tf, view = chart_market(data, {}, "H4", 40)
    assert tf == "H4" and len(view.frame("H4")) == 40 and view.frame("H4")["time"].iat[-1] == h4["time"].iat[-1]


def test_long_daily_history_joins_before_first_recent_bar_without_mixing_hours():
    def daily(start, n, hour):
        t = pd.date_range(start, periods=n, freq="D", tz="UTC") + pd.Timedelta(hours=hour)
        return pd.DataFrame({"time": t, "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5, "close_time": t + pd.Timedelta(days=1)})
    recent, long = daily("2026-01-10", 5, 0), daily("2026-01-01", 12, 22)  # D1_long theo giờ broker trùng 3 ngày
    data = _market({"M15": recent, "D1": recent, "D1_long": long})
    _, view = chart_market(data, {"frames": {"D1": "D1_long"}}, "D1", 1000)
    df = view.frame("D1")
    assert df["time"].is_monotonic_increasing and len(df) == 9 + 5 and (df["time"].tail(5).dt.hour == 0).all()


PAT = {"swing": {"H4": 3}, "atr": 14, "window_bars": 80, "max_pivots": 8, "min_touches": 2, "neck_touches": 3,
       "zone_atr": 0.3, "break_atr": 0.2, "min_bars": 12, "min_height_atr": 1.5, "max_height_atr": 12,
       "parallel_tol": 0.3, "pole_bars": 20, "pole_atr": 4.0, "pole_height_ratio": 1.0, "sl_break_atr": 1.0}
CH = {"count": 1, "swing": 3, "shapes": ["channel", "wedge", "triangle"], "timeframes": ["H4"]}
RETEST = {"span_frac": 0.5, "min_bars": 3}


def _channel(tail: list[float] = ()) -> pd.DataFrame:
    """60 nến dao động đều trong kênh tăng song song (giữa 200 + 0.3·i, biên ±8), thêm các giá đóng cửa `tail`."""
    i = np.arange(60, dtype=float)
    close = np.concatenate([200 + 0.3 * i + 8 * np.sin(2 * np.pi * i / 12), tail])
    prev = np.concatenate([[close[0]], close[:-1]])
    opens = prev + 0.3 * (close - prev)
    t = pd.date_range("2026-01-01", periods=len(close), freq="4h", tz="UTC")
    return normalize(pd.DataFrame({"time": t, "open": opens, "high": np.maximum(opens, close) + 1,
                                   "low": np.minimum(opens, close) - 1, "close": close, "tick_volume": 100}), "H4")


def test_key_channels_draw_channel_containing_price_then_broken_one_while_retesting():
    df = _channel()
    [ch] = key_channels(df, "H4", PAT, CH, RETEST, 10)
    assert ch["shape"] == "channel" and ch["state"] == "active" and [e["side"] for e in ch["edges"]] == [-1, 1]
    assert all(e["touches"] >= 2 and len(e["marks"]) >= 2 for e in ch["edges"])
    lo, hi = ch["range"]
    assert lo < df["low"].iat[-1] and df["high"].iat[-1] < hi + 1  # khoảng giá của kênh chứa giá hiện tại
    broke = _channel([205, 196, 190])  # đóng cửa thủng cạnh dưới
    [after] = key_channels(broke, "H4", PAT, CH, RETEST, 10)
    assert after["state"] == "broken" and after["range"][0] > 190  # khoảng giá dừng trước nến phá
    assert key_channels(broke, "H4", PAT, {**CH, "shapes": ["triangle"]}, RETEST, 10) == []


def test_key_zones_skip_zones_inside_excluded_price_ranges():
    data = _market({"M15": _frame(), "H4": _frame()})
    sr = {"timeframes": {"H4": {"swing": 3, "lookback": 300, "max_age": None}}, "atr": 14, "tol_atr": 0.5, "min_touches": 2}
    zones = key_zones(data, sr, 5, 10)
    assert zones
    lo, hi = zones[0]["low"], zones[0]["high"]
    kept = key_zones(data, sr, 5, 10, [(lo, hi)])
    assert all(z["high"] < lo or z["low"] > hi for z in kept)
