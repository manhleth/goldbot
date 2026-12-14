"""Điểm neo trendline / cạnh kênh: bỏ nến râu dài, thân quá bé (playbook.indicators.anchor_candles)."""
import numpy as np
import pandas as pd

from core.types import Direction
from playbook import indicators as ind
from playbook import patterns
from playbook.trendlines import LineRules, _candidate

CFG = {"max_wick": 0.5, "min_body": 0.25}


def _df(rows):
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"])


def test_anchor_candles_reject_doji_and_long_wick_on_anchor_side():
    df = _df([(100, 104, 99, 103.5),    # thân lớn, râu ngắn → tốt cả hai phía
              (100, 102, 98, 100.2),    # doji: thân 0.2 / biên 4 → xấu
              (99, 101, 94, 100.8),     # pin đáy: râu dưới 5 / 7 → đáy xấu, đỉnh tốt
              (100, 100, 100, 100)])    # biên 0 → xấu
    good_high, good_low = ind.anchor_candles(df, CFG)
    assert good_high.tolist() == [True, False, True, False]
    assert good_low.tolist() == [True, False, False, False]
    assert ind.anchor_candles(df, None) is None


def test_trendline_skips_bad_anchor_and_its_wick_does_not_break_line():
    lows = np.array([100.0, 0, 95.0, 0, 102.0, 0, 103.0])   # đáy 2 là râu dài quét thủng đường 100 → 103
    good = np.array([True, True, False, True, True, True, True])
    closes = np.full(7, 110.0)
    rules = LineRules(min_touches=2, touch_tol_atr=0.3, channel_min_touches=99, max_pivots=8)
    pivots = [0, 2, 4, 6]
    plain = _candidate(pivots, lows, [], np.array([]), closes, 6, Direction.BUY, 0.3, rules, 1.0)
    assert (plain.i1, plain.i2, plain.touches) == (4, 6, 2)                 # râu đáy 2 làm gãy đường dài
    line = _candidate(pivots, lows, [], np.array([]), closes, 6, Direction.BUY, 0.3, rules, 1.0, good)
    assert (line.i1, line.i2, line.touches) == (0, 6, 3)                    # bỏ qua râu, đường 3 chạm


def test_pattern_edge_anchors_only_on_good_candles():
    n = 30
    h = np.full(n, 105.0)
    l = np.full(n, 95.0)
    o, c = np.full(n, 96.0), np.full(n, 104.0)
    for i, top in ((5, 110.0), (15, 109.0), (25, 108.0)):
        h[i] = top
    o[25], c[25] = 100.0, 100.1                                              # đỉnh 25 là doji
    bars = patterns.Bars(o, h, l, c, np.full(n, 1.0), [5, 15, 25], [], 2,
                         *ind.anchor_candles(pd.DataFrame({"open": o, "high": h, "low": l, "close": c}), CFG))
    p = {"window_bars": 100, "max_pivots": 8, "zone_atr": 0.3}
    edge = patterns._edge(bars, patterns.UPPER, n - 1, p, 0.3, 0.2, 2)
    assert (edge.i1, edge.i2) == (5, 15)
    plain = patterns._edge(patterns.Bars(o, h, l, c, np.full(n, 1.0), [5, 15, 25], [], 2), patterns.UPPER, n - 1, p,
                           0.3, 0.2, 2)
    assert plain.i2 == 25


def test_neck_anchor_filters_only_neckline_bars():
    df = pd.DataFrame({"open": [100.0, 100, 96], "high": [104.0, 102, 101], "low": [99.0, 98, 94],
                       "close": [103.5, 100.2, 100.5], "time": pd.date_range("2026-01-01", periods=3, freq="h")})
    bars = patterns._bars(df, 1, 2)
    assert patterns._neck_bars(df, bars, {}) is bars
    neck = patterns._neck_bars(df, bars, {"neck_anchor": CFG})
    assert bars.good_high is None and neck.good_high.tolist() == [True, False, True]
