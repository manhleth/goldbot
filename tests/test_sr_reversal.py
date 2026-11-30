import numpy as np
import pandas as pd

from playbook.retest import Frame
from playbook.sr_reversal import _confirmed, _scan, _touch
from playbook.sr_zones import ZoneBook

TRIGGER = {"pin_wick_body_ratio": 2.0, "pin_min_wick_range": 0.5}


def _frame(rows):
    o, h, l, c = (np.array(x, float) for x in zip(*rows))
    return Frame(o, h, l, c, np.ones(len(o)))


def test_touch_needs_previous_close_outside_zone():
    f = _frame([(105, 106, 104, 105), (105, 105, 99, 101)])
    zones = np.array([[98.0, 100.0], [90.0, 92.0]])
    assert _touch(f, 1, 1, zones) == 0
    assert _touch(_frame([(99, 99.5, 98.5, 99), (99, 99, 97, 98)]), 1, 1, zones) is None  # nến trước nằm trong vùng


def test_confirm_modes():
    f = _frame([(101, 101, 97, 98), (98, 103, 98, 102.5)])   # nến 1 nuốt trọn nến giảm trước
    assert _confirmed("rejection", f, 1, 1, 100.0, 98.0, 97.0, None, TRIGGER) == "engulfing"
    assert _confirmed("sweep", f, 1, 1, 100.0, 98.0, 97.0, None, TRIGGER) == "sweep"      # đã đâm qua 98 rồi đóng trên
    assert _confirmed("sweep", f, 1, 1, 100.0, 98.0, 98.5, None, TRIGGER) is None        # chưa quét cạnh xa
    assert _confirmed("choch", f, 1, 1, 100.0, 98.0, 97.0, 102.0, TRIGGER) == "choch"
    assert _confirmed("choch", f, 1, 1, 100.0, 98.0, 97.0, 103.0, TRIGGER) is None


def test_scan_buys_sweep_at_support_with_sl_below_extreme():
    t = pd.date_range("2026-01-01", periods=30, freq="4h", tz="UTC")
    price = np.r_[np.linspace(120, 104, 25), [101, 97, 99.5, 103, 104]]
    df = pd.DataFrame({"time": t, "close_time": t + pd.Timedelta(hours=4), "open": price + 0.5, "high": price + 1,
                       "low": price - 1, "close": price, "tick_volume": 1.0})
    df.loc[26, ["open", "close", "low"]] = [100.0, 99.0, 96.0]   # đâm qua cạnh xa 98
    df.loc[27, ["open", "close"]] = [98.5, 100.5]                # đóng trở lại trên 98, nến tăng
    book = ZoneBook(np.array([t[0].tz_localize(None).to_datetime64()]), [np.array([[98.0, 100.0]])], np.array([2.0]))
    cfg = {"atr": 3, "swing": 2, "confirm": "sweep", "window": 6, "invalid_atr": 0.5, "sl_buffer_atr": 0.3,
           "max_sl_atr": 5.0, "cooldown_bars": 3, "trigger": TRIGGER}
    orders = [o for o in _scan(df, "H4", book, cfg, "x", None) if o.direction.name == "BUY"]
    assert orders and orders[0].time == df["close_time"].iat[27]
    assert orders[0].meta["zone"] == [98.0, 100.0]
    assert orders[0].sl_dist > df["close"].iat[27] - 96.0     # SL dưới đáy quét 96 thêm đệm ATR
