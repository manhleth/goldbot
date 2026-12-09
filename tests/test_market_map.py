"""Bản đồ thị trường (trang Tổng quan): mẫu hình đang hình thành khớp với tín hiệu bot sẽ quét, trạng thái điểm vào."""
import numpy as np
import pandas as pd
import pytest

from core.types import Direction
from playbook.patterns import pending, scan
from tests.test_playbook import PATTERN_P, _zigzag
from web.services.market_map import (
    EntryContext, _drawn, allowed, ema_trend, entry_status, gate_reasons, learning_reason, pattern_reasons, room_reason,
)

P = {**PATTERN_P, "sl_break_atr": 0.5}
CHANNEL = [(0, 100), (3, 106), (6, 101), (9, 107), (12, 102), (15, 108), (18, 103), (21, 109), (24, 104), (27, 118),
           (30, 119)]


def test_pending_breakout_is_what_scan_fires_on_next_close():
    """Kênh dựng tới nến 25: mức phá BUY dự báo = cạnh tại nến 26 + break_atr × ATR; nến 26 đóng vượt → scan báo đúng loại."""
    df = _zigzag(CHANNEL, 31)
    fired = next(s for s in scan(df, P, swing=2) if s.direction == Direction.BUY and not s.kind.endswith("_bounce"))
    assert fired.k == 26
    ahead = {(x.direction, x.kind): x for x in pending(df.iloc[:26].reset_index(drop=True), P, swing=2)}
    buy = ahead[(Direction.BUY, fired.kind)]
    assert buy.line == pytest.approx(fired.line)
    assert buy.trigger == pytest.approx(buy.line + P["break_atr"] * buy.atr)
    assert df["close"].iat[26] > buy.trigger and buy.sl < buy.line < buy.target
    assert any(x.direction == Direction.SELL for x in ahead.values())        # cạnh dưới: mức phá SELL


def test_pending_needs_enough_bars():
    assert pending(_zigzag(CHANNEL, 31).iloc[:1], P, swing=2) == []


LEARN = {"min_trades": 5, "window": 20, "min_expectancy": 0.0}


def _ctx(gates=(), exp=None, learning=LEARN, zones=None, room=None) -> EntryContext:
    return EntryContext(list(gates), exp or {}, learning, zones, room, 6)


def test_status_is_first_blocking_reason():
    ctx = _ctx([{"name": "EMA50/200 H4", "allow": [1], "detail": ""}], {"flag@H4": [12, 0.8], "triangle_break@H4": [3, 1.0]})

    def status(d, key, first=()):
        reasons = [*first, *gate_reasons(d, ctx.gates), learning_reason(key, ctx)]
        return entry_status({"reasons": [r for r in reasons if r]})

    assert status(1, "flag@H4") == "ready"
    assert status(-1, "flag@H4") == "against_filter"
    assert status(1, "triangle_break@H4") == "learning"                     # mới 3 lệnh nháp
    used = {"ok": False, "text": "", "block": "line_used"}
    assert status(-1, "triangle_break@H4", [used]) == "line_used"            # lý do chặn đầu tiên
    assert learning_reason("triangle_break@H4", _ctx(learning=None)) is None  # bot không học


def test_room_reason_uses_bot_rule():
    ctx = _ctx(zones=np.array([[110.0, 112.0]]), room={"min_r": 0.5})
    assert room_reason(1, 100.0, 10.0, ctx)["ok"] is True                    # cản cách 10 ≥ 0.5 × 10
    blocked = room_reason(1, 100.0, 30.0, ctx)                                # 10 < 0.5 × 30
    assert blocked["ok"] is False and blocked["block"] == "sr_room"
    assert room_reason(-1, 100.0, 10.0, ctx)["ok"] is True                   # SELL: không vùng nào phía dưới
    assert room_reason(1, 100.0, None, ctx)["ok"] is None                    # chưa biết SL thật: chỉ thông tin
    assert room_reason(1, 100.0, 10.0, _ctx()) is None                       # bot không lọc S/R


def test_pattern_reasons_and_drawn_edges():
    df = _zigzag(CHANNEL, 26)
    x = next(x for x in pending(df, P, swing=2) if x.direction == Direction.BUY)
    risk = x.trigger - x.sl
    texts = [r["text"] for r in pattern_reasons(x, "H4", P, risk, False)]
    assert any(f"{x.trigger:.2f}" in t for t in texts) and any(f"SL {x.sl:.2f}" in t for t in texts)
    far = pattern_reasons(x, "H4", {**P, "max_sl_atr": 0.1}, risk, True)
    assert entry_status({"reasons": far}) == "sl_too_far"
    upper, lower = x.edges
    drawn = _drawn(df, "H4", upper, -1, 2, P["zone_atr"] * x.atr, 6, "Cạnh trên", True)
    assert len(drawn["marks"]) == upper.touches                              # đánh dấu đúng các đỉnh chạm cạnh
    assert drawn["extend_to"] > drawn["points"][1][0]


def test_allowed_is_intersection_of_gates():
    gates = [{"allow": [1, -1]}, {"allow": [-1]}]
    assert allowed(gates) == [-1] and allowed([{"allow": []}]) == [] and allowed([]) == [1, -1]


def test_ema_trend_matches_bot_rule():
    rising = pd.DataFrame({"close": [100.0 + i for i in range(300)]})
    assert ema_trend(rising, 50, 200)["state"] == 1
    mixed = pd.DataFrame({"close": [100.0 + i for i in range(299)] + [300.0]})   # giá rơi dưới EMA200 nhưng EMA50 còn trên
    assert ema_trend(mixed, 50, 200)["state"] == 0


def test_experience_summary_mean_is_gate_window():
    """Trung bình công bố (kv experience → bản đồ, thẻ bot) phải là trung bình `window` kết quả gần nhất như `gate`."""
    from playbook.learning import Experience
    exp = Experience({"flag@H4": [pd.Timestamp(2026, 1, d) for d in range(1, 6)]}, {"flag@H4": [5.0, 5.0, -1.0, -1.0, -1.0]})
    assert exp.summary() == {"flag@H4": (5, pytest.approx(1.4))}
    assert exp.summary(3) == {"flag@H4": (5, pytest.approx(-1.0))}
