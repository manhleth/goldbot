import numpy as np

from core.types import Direction
from playbook import reversals
from playbook.patterns import Bars

P = {"window_bars": 80, "max_pivots": 8, "max_break_bars": 30, "dt_min_gap": 5, "dt_tol_atr": 0.5,
     "hs_head_atr": 0.5, "hs_shoulder_atr": 1.0, "min_height_atr": 1.5, "max_height_atr": 12, "break_atr": 0.2}


def _bars(n, highs, lows, closes):
    h, l, c = np.full(n, 106.0), np.full(n, 104.0), np.full(n, 105.0)
    for i, v in highs.items():
        h[i] = v
    for i, v in lows.items():
        l[i] = v
    for i, v in closes.items():
        c[i] = v
        l[i] = min(l[i], v - 1)
    return Bars(c.copy(), h, l, c, np.full(n, 2.0), sorted(highs), sorted(lows), 3)


def test_double_top_breaks_neckline_with_sl_above_higher_top():
    bars = _bars(30, {10: 110.0, 20: 110.2}, {15: 100.0}, {26: 99.0})
    sigs = reversals.scan(bars, {**P, "reversals": ["double_top", "double_bottom"]})
    assert len(sigs) == 1
    s = sigs[0]
    assert s.kind == "double_top" and s.direction == Direction.SELL and s.k == 26
    assert s.line == 100.0 and s.extreme == 110.2 and abs(s.target - 89.8) < 1e-9


def test_no_double_top_when_higher_peak_between_or_already_broken():
    bars = _bars(30, {10: 110.0, 15: 113.0, 20: 110.2}, {13: 100.0, 17: 100.0}, {26: 99.0})
    assert reversals.scan(bars, {**P, "reversals": ["double_top"]}) == []
    # đỉnh 20 chỉ xác nhận sau 3 nến (từ nến 24); phá ở nến 24 rồi đóng dưới neckline tiếp ở 27: chỉ báo một lần
    bars = _bars(30, {10: 110.0, 20: 110.2}, {15: 100.0}, {24: 99.0, 27: 99.0})
    assert [s.k for s in reversals.scan(bars, {**P, "reversals": ["double_top"]})] == [24]


def test_head_and_shoulders_sell_on_neckline_break():
    bars = _bars(40, {10: 108.0, 20: 112.0, 30: 108.3}, {15: 100.0, 25: 100.5}, {36: 99.5})
    sigs = reversals.scan(bars, {**P, "reversals": ["head_shoulders"]})
    assert len(sigs) == 1 and sigs[0].kind == "head_shoulders" and sigs[0].direction == Direction.SELL
    assert sigs[0].extreme == 112.0 and abs(sigs[0].line - 101.05) < 1e-9
