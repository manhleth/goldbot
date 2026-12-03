import numpy as np

from core.types import Direction
from playbook.patterns import Edge, Signal, _confirm


def test_confirm_needs_second_close_beyond_extended_line():
    up = Edge(0, 100.0, 10, 110.0, 2)                       # cạnh trên dốc lên 1/nến
    sig = Signal(12, Direction.BUY, "triangle_break", 112.0, 130.0, "", (up,))
    ok = _confirm(sig, np.r_[np.full(13, 105.0), 113.5])   # nến 13: đường = 113 → đóng 113.5 vẫn ngoài
    assert ok is not None and ok.k == 13 and ok.line == 113.0
    assert _confirm(sig, np.r_[np.full(13, 105.0), 112.5]) is None   # quay lại dưới đường kéo dài
    assert _confirm(sig, np.full(13, 105.0)) is None                 # chưa có nến kế
