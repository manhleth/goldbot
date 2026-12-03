import numpy as np
import pandas as pd

from playbook.trend_strength import passes

CFG = {"adx": {"period": 14, "min": 20}, "ema_slope": {"period": 50, "bars": 20, "min_atr": 2.0}}


def test_passes_needs_strong_adx_and_slope_with_order_direction():
    row = pd.Series({"adx": 25.0, "slope": 2.5})
    assert passes(row, 1, CFG)
    assert not passes(row, -1, CFG)                                  # EMA dốc lên → không SELL
    assert not passes(pd.Series({"adx": 15.0, "slope": 2.5}), 1, CFG)
    assert not passes(pd.Series({"adx": np.nan, "slope": 2.5}), 1, CFG)  # chưa đủ dữ liệu → bỏ (bảo thủ)
    assert passes(pd.Series({"adx": 15.0}), 1, {"adx": None, "ema_slope": None})
