"""Phương án từ nét vẽ tay: vai trò đường/vùng, mức vào/SL/TP, theo dõi kết quả không nhìn trước, lưu + thống kê học."""
import numpy as np
import pandas as pd
import pytest

from core.types import Direction
from journal.drawing_plans import PlanStore
from playbook.drawing_plan import Outcome, line_plans, levels_plan, track, zone_plans
from tests.conftest import make_bars

DC = {"swing": 3, "atr": 14, "touch_atr": 0.3, "break_atr": 0.2, "line_sl_atr": 1.0, "zone_sl_atr": 0.3,
      "tp_buffer_atr": 0.2, "fallback_rr": 2.0, "expire_bars": 48, "max_hold_bars": 120, "default_tf": "H1"}
BASE = (100.5, 101.0, 99.0, 100.0)   # nến giảm, biên 2 → ATR = 2, không tự kích hoạt kịch bản bật
NONE = np.empty((0, 2))


def _sec(df, i):
    return int(df["time"].iat[i].timestamp())


def _line(df):   # trendline nối (nến 5, 95) → (nến 25, 97): dốc 0.1 / nến, nằm dưới giá
    return {"id": "a", "kind": "trend", "role": "note", "tf": "H1",
            "points": [{"t": _sec(df, 5), "p": 95.0}, {"t": _sec(df, 25), "p": 97.0}]}


def test_line_role_and_levels():
    df = make_bars([BASE] * 40)
    bounce, brk = line_plans(_line(df), df, "H1", NONE, DC)
    assert (bounce.kind, bounce.direction, brk.kind, brk.direction) == ("tl_bounce", Direction.BUY, "tl_break", Direction.SELL)
    assert bounce.level == pytest.approx(98.5) and bounce.sl == pytest.approx(96.5)        # đường ± 1 ATR
    assert bounce.tp == pytest.approx(102.5) and bounce.rr == pytest.approx(2.0)           # không vùng cản → 2R
    assert brk.level == pytest.approx(98.1) and brk.sl == pytest.approx(100.5)
    walls = np.array([[101.5, 102.0]])
    near = line_plans(_line(df), df, "H1", walls, DC)[0]
    assert near.tp == pytest.approx(101.5 - 0.2 * 2) and near.facts["tp"]["basis"] == "zone"


def _after(extra):
    df = make_bars([BASE] * 40 + extra)
    return df, df["time"].iat[40]


def test_bounce_tracks_entry_then_tp():
    df, created = _after([BASE, (99.0, 99.6, 98.4, 99.5), (99.5, 103.0, 99.4, 102.8)])
    o = track("tl_bounce", 1, [_line(df)], 102.5, df, "H1", created, DC)
    assert o.status == "win" and o.entry == pytest.approx(99.5) and o.entry_time == df["time"].iat[41]
    assert o.r > 0


def test_bounce_invalidated_by_close_through_line():
    df, created = _after([(99.0, 99.2, 96.5, 97.0)])
    assert track("tl_bounce", 1, [_line(df)], 102.5, df, "H1", created, DC).status == "invalidated"


def test_no_look_ahead_before_created():
    """Nến kích hoạt nằm trước lúc lập phương án không được tính."""
    df = make_bars([BASE] * 38 + [(99.0, 99.6, 98.2, 99.5)] + [BASE] * 3)
    assert track("tl_bounce", 1, [_line(df)], 102.5, df, "H1", df["time"].iat[40], DC).status == "pending"


def test_levels_conservative_and_expiry():
    lv = lambda tag, p: {"id": tag, "kind": "level", "role": "note", "tag": tag, "tf": "H1", "points": [{"t": 0, "p": p}]}  # noqa: E731
    shapes = [lv("entry", 98.0), lv("sl", 97.0), lv("tp", 101.0)]   # mức vào dưới biên nến thường (99–101)
    df, created = _after([(100.0, 100.2, 96.9, 98.5)])                  # chạm mức vào và SL cùng nến → thua
    assert track("levels", 1, shapes, 101.0, df, "H1", created, DC).status == "loss"
    df, created = _after([BASE, BASE, BASE])
    assert track("levels", 1, shapes, 101.0, df, "H1", created, {**DC, "expire_bars": 2}).status == "expired"
    plan = levels_plan(shapes, make_bars([BASE] * 40), "H1", NONE, DC)
    assert plan.direction == Direction.BUY and plan.facts["mode"] == "limit" and plan.tp == 101.0


def test_zone_roles():
    df = make_bars([BASE] * 40)
    sup = {"id": "z", "kind": "zone", "role": "note", "tf": "H1",
           "points": [{"t": _sec(df, 10), "p": 96.0}, {"t": _sec(df, 30), "p": 97.0}]}
    bounce, brk = zone_plans(sup, df, "H1", NONE, DC)
    assert (bounce.direction, bounce.level, bounce.sl) == (Direction.BUY, 97.0, pytest.approx(96.0 - 0.6))
    assert (brk.direction, brk.level, brk.sl) == (Direction.SELL, pytest.approx(96.0 - 0.4), pytest.approx(97.0 + 0.6))
    inside = {**sup, "points": [{"t": _sec(df, 10), "p": 99.5}, {"t": _sec(df, 30), "p": 100.5}]}
    assert {p.kind for p in zone_plans(inside, df, "H1", NONE, DC)} == {"zone_break"}


def test_store_sync_withdraws_and_learns(tmp_path):
    df = make_bars([BASE] * 40)
    a, b = line_plans(_line(df), df, "H1", NONE, DC)
    now = pd.Timestamp("2026-12-09", tz="UTC")
    with PlanStore(tmp_path / "p.db") as store:
        store.sync([a, b], now)
        store.sync([a], now)                                             # nét vẽ đổi: b không còn
        rows = {r["kind"]: r for r in store.rows()}
        assert len(store.rows()) == 2 and rows["tl_break"]["status"] == "withdrawn"
        store.set_outcome(rows["tl_bounce"]["id"], Outcome("win", r=2.0), now)
        store.review(rows["tl_bounce"]["id"], "agree", "đúng hỗ trợ", now)
        s = store.stats()["tl_bounce"]
        assert (s["done"], s["wins"], s["avg_r"], s["agree"]) == (1, 1, 2.0, {"n": 1, "avg_r": 2.0})
        with pytest.raises(ValueError):
            store.review(rows["tl_bounce"]["id"], "maybe", None, now)
