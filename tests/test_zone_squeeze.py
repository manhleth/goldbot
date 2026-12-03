import numpy as np
import pandas as pd

from playbook.orders import MARKET, Order
from core.types import Direction
from playbook.sr_zones import ZoneBook
from playbook.zone_squeeze import Scanner, blocking, squeeze_signals

T0 = pd.Timestamp("2025-01-06 00:00", tz="UTC")
CFG = {"line": {"min_touches": 2, "touch_tol_atr": 0.3, "max_pivots": 8, "break_atr": 0.2},
       "near_atr": 3.0, "touch_atr": 0.3, "break_atr": 0.2, "sl_buffer_atr": 0.2}
ZONE = np.array([[109.0, 111.0]])


def _frame(closes):
    """Nến H1 biên ±0.5 quanh giá đóng."""
    c = np.asarray(closes, float)
    times = pd.date_range(T0, periods=len(c), freq="1h")
    return pd.DataFrame({"time": times, "close_time": times + pd.Timedelta(hours=1), "open": c,
                         "high": c + 0.5, "low": c - 0.5, "close": c})


# đáy cao dần 100 → 103 → 106, mỗi nhịp lên chạm kháng cự 109–111, rồi nến cuối đóng 113 phá lên
WAVES = [104, 102, 100, 102, 105, 108, 110.2, 108, 105, 103, 105, 108, 110.4, 108, 106, 108, 110.3, 109, 113]


def _book():
    return ZoneBook(np.array([np.datetime64("2024-01-01")], dtype="datetime64[ns]"), [ZONE], np.array([5.0]))


def test_squeeze_state_and_break_signal():
    df = _frame(WAVES)
    scan = Scanner(df, CFG, 1, 3)
    j = len(df) - 2
    sq = scan.state(j, 1, ZONE)
    assert sq is not None and sq.zone == (109.0, 111.0) and sq.line.p2 > sq.line.p1   # đường nối các đáy cao dần
    assert scan.state(j, -1, ZONE) is None
    sigs = squeeze_signals({"H1": scan}, _book(), "x")
    assert len(sigs) == 1
    o = sigs[0]
    assert o.direction == Direction.BUY and o.meta["kind"] == "squeeze_break" and o.meta["entry"] == 113
    assert o.meta["line"] == 111.0 and o.meta["reversal_zone"] == [109.0, 111.0]


def test_blocking_reversal_sell_at_same_zone():
    df = _frame(WAVES[:-1] + [107])   # nến cuối giảm (giả làm nến phá mẫu hình SELL) thay vì phá lên
    scan = Scanner(df, CFG, 1, 3)
    sell = Order("r", df["close_time"].iat[-1], Direction.SELL, MARKET, sl_dist=5.0,
                 meta={"tf": "H1", "reversal_zone": [109.0, 111.0]})
    assert blocking(sell, {"H1": scan}, _book()) is not None
    other = Order("r", sell.time, Direction.SELL, MARKET, sl_dist=5.0, meta={"tf": "H1", "reversal_zone": [130.0, 131.0]})
    assert blocking(other, {"H1": scan}, _book()) is None
