import pandas as pd

from core.types import Direction
from playbook.orders import LIMIT, MARKET, Order
from playbook.portfolio import Limits, simulate
from playbook.reversal_zone import TradePlan
from playbook.simulator import Bars, OrderSimulator
from risk.sizing import SymbolSpec
from web.services.reversal_lab import _near_extreme, matches, money_run, variant_orders, wilson

T0 = pd.Timestamp("2025-01-06 00:00", tz="UTC")
SPEC = SymbolSpec(point=0.01, tick_size=0.01, tick_value=1.0, volume_min=0.01, volume_step=0.01, volume_max=100.0)


def _frame(rows):
    """rows: (high, low, close) mỗi nến H1; open = close nến trước."""
    times = pd.date_range(T0, periods=len(rows), freq="1h")
    closes = [r[2] for r in rows]
    return pd.DataFrame({"time": times, "close_time": times + pd.Timedelta(hours=1),
                         "open": [closes[0]] + closes[:-1], "high": [r[0] for r in rows], "low": [r[1] for r in rows],
                         "close": closes, "spread": 0})


def _signal(edges, line=100.0):
    return Order("x", T0 + pd.Timedelta(hours=4), Direction.SELL, MARKET, sl_dist=8.0,
                 meta={"edges": edges, "extreme": 108.0, "line": line, "entry": 99.0, "target": 92.0, "tf": "H1"})


def test_near_extreme_from_latest_anchor():
    df = _frame([(108, 100, 104), (103, 100, 101), (105, 101, 102), (102, 98, 99), (99.5, 97, 98), (100.5, 98, 99)])
    sig = _signal([[str(T0), 100.0, str(T0 + pd.Timedelta(hours=2)), 100.0]])
    assert _near_extreme(df, sig) == 105                       # đỉnh 2 (nến 2) thay vì cực trị 108


def test_variant_orders_geometry():
    df = _frame([(108, 100, 104), (103, 100, 101), (105, 101, 102), (102, 98, 99), (99.5, 97, 98), (100.5, 98, 99)])
    sig = _signal([[str(T0), 100.0, str(T0 + pd.Timedelta(hours=2)), 100.0]])
    plan = TradePlan(tp_dist=4.0, tp_source="vùng S/R", rr=0.5, sl_atr=2.0, reject=None)
    orders = variant_orders(df, sig, plan, 1.0, {"max_hold_bars": 30, "risk_mult": 0.5},
                            {"sl_buffer_atr": 0.2, "retest_bars": 10})
    brk = orders["break|extreme|r2"]
    assert brk.kind == MARKET and brk.sl == 108.2 and abs(brk.tp - (99 - 2 * 9.2)) < 1e-9 and brk.risk_scale == 0.5
    rt = orders["retest|near|plan"]
    assert rt.kind == LIMIT and rt.price == 100.0 and rt.sl == 105.2 and rt.tp == 95.0
    assert rt.expiry == sig.time + pd.Timedelta(hours=10) and rt.max_hold == pd.Timedelta(hours=30)


def test_money_run_compounds_from_capital():
    # SELL thị trường ở nến 1 (mở 100), SL 102, TP 96 → nến 2 chạm TP: +2R; rủi ro 10% của 100$ = 10$ → +20$
    df = _frame([(100.5, 99.5, 100), (100.5, 99, 100), (100, 95, 96), (97, 95, 96)])
    bars = Bars.from_frame(df, SPEC.point, 0, pd.Timedelta(hours=1))
    sim = OrderSimulator(bars, SPEC, 20, 0, [])
    order = Order("a", T0 + pd.Timedelta(hours=1), Direction.SELL, MARKET, sl=102.0, tp=96.0, sl_dist=2.0,
                  meta={"signal": "s1"})
    outcomes = simulate([order], sim, Limits(1, None, 10.0, 100.0), SPEC, {"trading_day_start": "17:00",
                                                                           "timezone": "America/New_York"})
    summary, trades = money_run(outcomes, SPEC, 100.0)
    assert summary["trades"] == 1 and abs(summary["end"] - 120.0) < 0.01 and abs(summary["return_pct"] - 20) < 0.01
    assert trades["s1"]["reason"] == "tp" and abs(trades["s1"]["pnl"] - 20) < 0.01


def test_simulate_min_lot_cap_in_percent_of_equity():
    # rủi ro 0,01% × 100$ = 0,01$ < lot tối thiểu (0,01 lot × SL 2 = 2$): bỏ, trừ khi trần ≥ 2% vốn
    df = _frame([(100.5, 99.5, 100), (100.5, 99, 100), (100, 95, 96), (97, 95, 96)])
    bars = Bars.from_frame(df, SPEC.point, 0, pd.Timedelta(hours=1))
    order = Order("a", T0 + pd.Timedelta(hours=1), Direction.SELL, MARKET, sl=102.0, tp=96.0, sl_dist=2.0)
    sessions = {"trading_day_start": "17:00", "timezone": "America/New_York"}
    run = lambda cap: simulate([order], OrderSimulator(bars, SPEC, 20, 0, []),  # noqa: E731
                               Limits(1, None, 0.01, 100.0, min_lot_risk_pct=cap), SPEC, sessions)[0]
    assert run(None).reason == "lot_too_small" and run(1.99).reason == "lot_too_small"
    filled = run(2.0)
    assert filled.status == "filled" and filled.volume == SPEC.volume_min


def test_matches_filters():
    it = {"direction": "SELL", "status": "sl_far", "kind": "double_top", "blocked": False}
    assert matches(it, None, None, None) and matches(it, "SELL", "rejected", "double_top")
    assert not matches(it, "BUY", None, None) and not matches(it, None, "ok", None)
    assert matches({**it, "status": "sideway", "blocked": True}, None, "blocked", None)
    assert not matches({**it, "status": "sideway", "blocked": True}, None, "unblocked", None)


def test_wilson_interval():
    lo, hi = wilson(5, 10)
    assert 0.2 < lo < 0.3 and 0.7 < hi < 0.8 and wilson(0, 0) is None


def test_story_pattern_points_and_tp_zone():
    import numpy as np
    from web.services.reversal_story import pattern_points, tp_zone
    df = _frame([(101, 99, 100), (108, 100, 104), (103, 100, 101), (104, 101, 102), (108.5, 102, 103), (103, 97, 98)])
    item = {"direction": "SELL", "kind": "double_top", "breakout_time": int(df["time"].iat[5].timestamp()), "entry": 98.0,
            "edges": [[int(df["time"].iat[1].timestamp()), 100.0, int(df["time"].iat[4].timestamp()), 100.0]]}
    pts = pattern_points(df, item, 1)
    assert [p["text"] for p in pts] == ["Đỉnh 1", "Đáy giữa", "Đỉnh 2", "Phá"]
    assert [p["p"] for p in pts] == [108, 100, 108.5, 98.0] and pts[1]["below"]
    zones = np.array([[90.0, 92.0], [80.0, 85.0], [110.0, 112.0]])
    assert tp_zone(zones, -1, 98.0) == [90.0, 92.0] and tp_zone(zones, 1, 98.0) == [110.0, 112.0]
