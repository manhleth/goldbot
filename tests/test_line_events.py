"""Kênh / trendline theo thời gian: GIỮ / PHÁ ở lần giá chạm cạnh (playbook.line_events)."""
import numpy as np

from playbook import line_events as LE
from stats.review_report import lines_section

RULES = LE.Rules(horizon=5, bounce_atr=1.0, fwd=10, clean_atr=0.3)


def _px(h, l, c):
    return LE.Prices(np.array(h, float), np.array(l, float), np.array(c, float), [], [], 1)


def test_touch_then_bounce_is_hold_and_close_beyond_is_break():
    upper = LE.Edge(LE.UPPER, 0, 110.0, 1, 110.0, 2)          # kháng cự ngang 110
    # nến 1: chạm 110; nến 2-3: giảm ≥ 1 ATR → GIỮ; nến 5: chạm lại; nến 6: đóng cửa 111 > 110 + 0.2 → PHÁ, hết theo dõi
    h = [105, 110.1, 108, 107, 108, 110.0, 111.5, 112]
    l = [104, 107.0, 106, 105, 106, 108.0, 109.0, 110]
    c = [105, 108.0, 107, 106, 107, 109.9, 111.0, 111]     # nến 5 đóng sát cạnh → nến 6 không tính lần chạm mới
    touches, end, broken = LE.forward(_px(h, l, c), (upper,), 1, 0.3, 0.2, 1.0, RULES)
    assert [(t.index, t.hold) for t in touches] == [(1, True), (5, False)]
    assert (end, broken) == (6, True)


def test_quality_flags_long_wick_through_edge_and_weak_reaction():
    lower = LE.Edge(LE.LOWER, 0, 100.0, 4, 100.0, 2)          # hỗ trợ ngang 100
    h = [100.8, 100.7, 100.6, 100.5, 100.9]
    l = [100, 100.2, 99.0, 100.0, 100.3]                       # nến 2 râu xuyên 1.0 > 0.3 ATR
    px = LE.Prices(np.array(h, float), np.array(l, float), np.array(h, float) - 1, [], [0, 3], 1)
    clean, reacted = LE.quality(px, (lower,), 5, 0.3, 1.0, RULES)
    assert not clean
    assert not reacted                                         # đáy 0 bật chưa tới 1 ATR trong cửa sổ trước lúc vẽ


def test_lines_section_uses_page_labels():
    cfg = {"verdicts": [{"key": "good", "label": "Vẽ đúng"}], "error_tags": [{"key": "noisy", "label": "Giá nhiễu"}]}
    row = {"scope": "line:x", "verdict": "good", "errors": ["noisy"], "note": "ok", "shapes": [],
           "snapshot": {"line_kind": "channel", "shape": "wedge", "tf": "H1", "time": 1735689600, "holds": 1, "fails": 2}}
    text = lines_section([row], cfg, [])
    assert "Vẽ đúng" in text and "Giá nhiễu" in text and "1 GIỮ / 2 PHÁ" in text
    assert lines_section([], cfg, []) == ""
