"""Các thành phần rút từ bộ "Active Trading" (docs/knowledge/active-trading.md mục 7–8)."""
import numpy as np
import pandas as pd
import pytest

from core.types import Direction
from playbook import indicators as ind
from playbook.break_quality import apply_quality
from playbook.breakout_entry import apply_new_high
from playbook.camarilla import camarilla, levels
from playbook.common import MarketData
from playbook.environment import apply_environment
from playbook.false_break import false_break
from playbook.harmonic import harmonic
from playbook import ichimoku as ichimoku_module
from playbook.ichimoku import ichimoku, ichimoku_group, overlay
from playbook import chart_svg
from playbook.orders import EXIT, LIMIT, MARKET, STOP, Event, Order, Signals
from playbook.vol_exit import apply_vol_exit

T0 = pd.Timestamp("2025-01-06 00:00", tz="UTC")  # thứ Hai


def _bars(mid, freq="1h", high=None, low=None, half=0.5):
    m = np.asarray(mid, float)
    times = pd.date_range(T0, periods=len(m), freq=freq)
    step = times[1] - times[0]
    h = m + half if high is None else np.asarray(high, float)
    lo = m - half if low is None else np.asarray(low, float)
    return pd.DataFrame({"time": times, "close_time": times + step, "open": m, "high": h, "low": lo, "close": m})


def _data(**frames):
    return MarketData(frames, "America/New_York", 0.01, "H1")


def _order(df, k, d=1, kind="flag", sl_dist=3.0, group=None):
    meta = {"tf": "H1", "kind": kind, "entry": float(df["close"].iat[k])}
    if group:
        meta["group"] = group
    return Order(f"x:{kind}@H1:{k}:{Direction(d).name}", df["close_time"].iat[k], Direction(d), MARKET,
                 sl_dist=sl_dist, meta=meta)


# ---------- Camarilla ----------
DAY = _bars([105.0, 105.0, 105.0], "1D", high=[110.0, 113.0, 106.0], low=[100.0, 104.0, 104.0])
CAM = {"tf": "H1", "breakout": True, "fade": False, "break_atr": 0.1, "sl_buffer_atr": 0.2, "min_rr": 1.0,
       "max_hold_bars": 8, "atr": 14}


def test_camarilla_levels_use_original_coefficients():
    row = levels(_data(D1=DAY)).iloc[0]
    assert row["h3"] == pytest.approx(105 + 10 * 1.1 / 4) and row["l3"] == pytest.approx(105 - 10 * 1.1 / 4)
    assert row["h4"] == pytest.approx(105 + 10 * 1.1 / 2) and row["l4"] == pytest.approx(105 - 10 * 1.1 / 2)
    assert row["pp"] == pytest.approx(105.0)


def test_camarilla_breakout_fires_once_per_day():
    h1 = _bars([105.0] * 34 + [111.0, 109.0, 112.0] + [106.0] * 11)   # phá H4 110,55 hai lần trong ngày thứ Ba
    breaks, fades = camarilla(_data(H1=h1, D1=DAY), CAM, "x")
    assert [o.time for o in breaks] == [h1["close_time"].iat[34]] and breaks[0].direction == Direction.BUY
    assert breaks[0].meta["entry"] - breaks[0].sl_dist < 105 + 10 * 1.1 / 4   # SL dưới H3
    assert fades == []


def test_camarilla_fade_at_l3_targets_previous_close():
    mid = [105.0] * 34 + [103.0] + [105.0] * 13
    low = np.asarray(mid) - 0.5
    low[34] = 101.5                                                    # chạm L3 102,25 rồi đóng cửa quay lên
    h1 = _bars(mid, low=low)
    _, fades = camarilla(_data(H1=h1, D1=DAY), {**CAM, "breakout": False, "fade": True}, "x")
    assert len(fades) == 1 and fades[0].direction == Direction.BUY
    assert fades[0].tp_dist == pytest.approx(2.0) and fades[0].meta["group"] == "fade"


# ---------- Harmonic ----------
def test_harmonic_abcd_bullish_places_buy_limit_at_d():
    mid = np.interp(np.arange(31), [0, 4, 10, 15, 20, 30], [96, 90, 120, 100, 114, 108])   # X A B C rồi hồi nhẹ
    h4 = _bars(mid, "4h")
    cfg = {"tf": "H4", "swing": 2, "tol": 0.05, "sl_atr": 0.5, "max_bars": 20, "max_hold_bars": 30, "atr": 14}
    orders = harmonic(_data(H4=h4), cfg, "x")
    assert len(orders) == 1
    o = orders[0]
    assert o.direction == Direction.BUY and o.kind == LIMIT and o.meta["kind"] == "harmonic_abcd"
    assert o.price == pytest.approx(114.5 - 21.0)                    # D = C − AB (A 120,5, B 99,5, C 114,5)
    assert o.time == h4["close_time"].iat[22]                         # C xác nhận sau 2 nến
    assert o.sl < o.price < o.tp == pytest.approx(o.price + 0.618 * (120.5 - o.price))


# ---------- phá vỡ sai ----------
CYCLE = [105, 107, 109.5, 107, 105, 103, 100.5, 103]                 # hộp 100–110 (mid ± 0,5)
FB = {"timeframes": ["D1"], "box": {"tf": "D1", "bars": 20, "min_atr": None, "max_atr": None}, "pierce_atr": 0.1,
      "two_bar": True, "approach": {"bars": 5, "max_atr": 10.0}, "max_body_atr": 1.5, "sl_buffer_atr": 0.2,
      "tp": "mid", "min_rr": 1.0, "max_hold_bars": 10, "regime": None, "trend": None, "atr": 14}


def _box_days(extra_mid, extra_high):
    mid = (CYCLE * 4)[:30] + extra_mid
    high = list(np.asarray(mid[:30]) + 0.5) + extra_high
    return _bars(mid, "1D", high=high)


def test_false_break_one_bar_sells_back_inside_box():
    d1 = _box_days([109.0, 105.0], [110.6, 105.5])                    # râu vượt đỉnh hộp 110, đóng cửa 109
    orders = false_break(_data(D1=d1), FB, "x")
    assert len(orders) == 1
    o = orders[0]
    assert o.direction == Direction.SELL and o.time == d1["close_time"].iat[30]
    assert o.tp_dist == pytest.approx(109.0 - 105.0) and o.meta["box"] == [100.0, 110.0]


def test_false_break_two_bar_uses_box_before_breakout_bar():
    d1 = _box_days([110.8, 109.0, 105.0], [111.0, 110.9, 105.5])      # nến 30 đóng ngoài hộp, nến 31 đóng quay vào
    orders = false_break(_data(D1=d1), FB, "x")
    assert [o.time for o in orders] == [d1["close_time"].iat[31]]
    assert orders[0].direction == Direction.SELL and orders[0].meta["box"] == [100.0, 110.0]


# ---------- môi trường D1 ----------
def test_environment_scales_or_blocks_main_orders_only():
    frame = pd.DataFrame({"close_time": [T0, T0 + pd.Timedelta(days=1)], "adx": [30.0, 15.0],
                          "state": ["trend", "range"], "fan": [1, 0], "dbb": [0, -1]})
    h1 = _bars([100.0] * 30)
    trend_o, range_o, fade_o = _order(h1, 0), _order(h1, 25), _order(h1, 26, group="fade")
    out = apply_environment([trend_o, range_o, fade_o], _data(H1=h1), {"risk": {"range": 0.5}}, frame)
    assert [o.risk_scale for o in out] == [1.0, 0.5, 1.0]
    assert [o.meta["env"]["state"] for o in out] == ["trend", "range", "range"]
    blocked = apply_environment([trend_o, range_o, fade_o], _data(H1=h1), {"block": ["range"]}, frame)
    assert [o.key for o in blocked] == [trend_o.key, fade_o.key]


# ---------- chất lượng cú phá ----------
def test_quality_q1_keeps_fast_break_and_drops_slow_one():
    h1 = _bars([100.0] * 60 + [100.2, 100.4, 100.6] + [100.6] * 30 + [101.6, 102.6, 103.6])
    slow, fast = _order(h1, 62), _order(h1, 95)
    out = apply_quality([slow, fast], _data(H1=h1), {"checks": ["q1"], "when": "always"})
    assert [o.key for o in out] == [fast.key] and out[0].meta["q"]["q1"] is True


# ---------- vào khi vượt đỉnh sau nhịp hồi ----------
def test_new_high_entry_places_stop_above_post_break_peak():
    mid = [100.0] * 30 + [102.0, 103.0, 102.5] + [102.5] * 12
    h1 = _bars(mid)
    o = apply_new_high([_order(h1, 30, sl_dist=3.0)], _data(H1=h1),
                       {"max_bars": 10, "pullback_atr": 0.3, "buffer_atr": 0.05, "atr": 14})[0]
    a = float(ind.atr(h1, 14).iat[30])
    assert o.kind == STOP and o.price == pytest.approx(103.5 + 0.05 * a)
    assert o.time == h1["close_time"].iat[32] and o.expiry == h1["close_time"].iat[40]
    assert o.sl == pytest.approx(99.0) and o.sl_dist is None


# ---------- thoát khi biến động lắng ----------
def test_vol_exit_closes_after_bollinger_width_contracts():
    mid = [100 + 0.2 * (-1) ** i for i in range(40)] + [100 + i for i in range(1, 11)] + [110.0] * 30
    h1 = _bars(mid)
    o = apply_vol_exit([_order(h1, 40)], _data(H1=h1), {"period": 20, "width": 2.0, "ratio": 0.8, "min_bars": 3})[0]
    assert o.exit_at is not None and h1["close_time"].iat[50] <= o.exit_at <= h1["close_time"].iat[79]


# ---------- Ichimoku ----------
def test_ichimoku_bullish_cross_emits_exit_for_shorts():
    mid = np.concatenate([np.linspace(200, 140, 70), np.linspace(140, 200, 70)])
    signals = ichimoku(_data(H4=_bars(mid, "4h")), {"tf": "H4", "code": "x", "sl_buffer_atr": 0.2, "min_sl_atr": 1.0,
                                                    "max_sl_atr": 3.0, "atr": 14})
    assert signals.events and all(e.direction == Direction.SELL for e in signals.events)
    assert all(o.direction == Direction.BUY for o in signals.orders)



def test_ichimoku_group_exits_at_next_opposite_cross_only(monkeypatch):
    t = [T0 + pd.Timedelta(hours=4 * i) for i in range(6)]
    fake = Signals(
        [Order("x:ichimoku@H4:1:BUY", t[1], Direction.BUY, MARKET, sl_dist=2.0, meta={"tf": "H4"}),
         Order("x:ichimoku@H4:4:SELL", t[4], Direction.SELL, MARKET, sl_dist=2.0, meta={"tf": "H4"})],
        [Event(t[1], Direction.SELL, (EXIT,)), Event(t[3], Direction.BUY, (EXIT,)),   # cắt xuống ở t3 → thoát BUY
         Event(t[4], Direction.BUY, (EXIT,)), Event(t[5], Direction.BUY, (EXIT,))])
    monkeypatch.setattr(ichimoku_module, "ichimoku", lambda data, p: fake)
    buy, sell = ichimoku_group(None, {}, "x")
    assert buy.exit_at == t[3] and sell.exit_at is None                     # SELL không có cắt lên sau t4
    assert buy.meta["group"] == "ichimoku" and buy.meta["no_learning"] is True
    # live: chỉ lệnh đã có lần cắt ngược mới có giờ thoát
    assert ichimoku_module.exit_times(None, {}, "x") == {"x:ichimoku@H4:1:BUY": t[3]}


def _ichimoku_frame():
    """Xu hướng tăng → hồi (Tenkan xuống dưới Kijun) → tăng tiếp trên mây: một lệnh BUY."""
    mid = np.concatenate([np.linspace(100, 200, 100), np.linspace(200, 176, 12), np.linspace(176, 260, 40)])
    return _bars(mid, "4h", half=1.5)


def test_ichimoku_order_describes_lines_and_sl_with_numbers():
    signals = ichimoku(_data(H4=_ichimoku_frame()), {"tf": "H4", "code": "x", "sl_buffer_atr": 0.2, "min_sl_atr": 1.0,
                                                     "max_sl_atr": 3.0, "atr": 14})
    o = signals.orders[0]
    assert o.reasons[0].startswith("Ichimoku H4: Tenkan") and "cắt lên Kijun" in o.reasons[0]
    assert any(r.startswith("SL dưới") and "ATR H4" in r for r in o.reasons)
    assert o.meta["periods"] == [9, 26, 52] and o.meta["kijun"] < o.meta["tenkan"]
    assert o.meta["cloud_bottom"] <= o.meta["cloud_top"] < o.meta["entry"]


def test_ichimoku_overlay_projects_cloud_forward_and_chikou_back():
    df = _ichimoku_frame()
    out = overlay(df, (9, 26, 52), bars=60)
    last = int(df["close_time"].iat[-1].timestamp())
    assert out["tenkan"][-1][0] == last and len(out["tenkan"]) == 60
    assert out["span_a"][-1][0] == last + 26 * 4 * 3600  # mây vẽ tới trước 26 nến
    assert out["chikou"][-1] == [int(df["close_time"].iat[-27].timestamp()), round(float(df["close"].iat[-1]), 3)]


def test_trade_chart_draws_ichimoku_and_one_reason_per_line():
    df = _ichimoku_frame()
    o = ichimoku(_data(H4=df), {"tf": "H4", "code": "x", "sl_buffer_atr": 0.2, "min_sl_atr": 1.0, "max_sl_atr": 3.0,
                                "atr": 14}).orders[0]
    view = chart_svg.TradeView(1, o.time, o.meta["entry"], o.meta["entry"] - o.sl_dist, df["time"].iat[-1],
                               float(df["close"].iat[-1]), 1.0, "test", o.reasons, o.meta)
    svg = chart_svg.render(df, view)
    assert svg.count("<polyline") == 2 and "Kijun</tspan>" in svg and "<polygon" in svg
    assert all(r.replace("→", "&#8594;")[:20] in svg or r[:20] in svg for r in o.reasons)
    assert f'height="{chart_svg.H + chart_svg.LINE_H * (len(o.reasons) - 1)}"' in svg
