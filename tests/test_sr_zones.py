"""Vùng S/R cứng: gom swing thành vùng, khoảng trống tới vùng cản, phá qua vùng, áp vào lệnh ONE."""
import numpy as np
import pandas as pd
import pytest

from core.types import Direction
from playbook.orders import MARKET, Order
from playbook.sr_zones import ZoneBook, _cluster, apply_sr, cleared, obstacle

T0 = pd.Timestamp("2026-03-02 12:00", tz="UTC")
CFG = {"room": {"min_r": 1.5}, "break_bonus": {"risk_mult": 1.5},
       "take_partial": {"fraction": 0.5, "buffer_atr": 0.1, "min_r": 1.0}}


def test_cluster_groups_swings_within_tolerance_and_needs_min_touches():
    prices = np.array([100.0, 100.4, 103.0, 106.0, 106.3, 106.5, 110.0])
    index = np.array([1, 9, 3, 2, 12, 5, 7])
    assert _cluster(prices, index, 0.5, 2) == [(100.0, 100.4, 9), (106.0, 106.5, 12)]


def test_obstacle_is_gap_to_nearest_zone_ahead_and_zero_inside_zone():
    zones = np.array([[95.0, 96.0], [104.0, 105.0], [110.0, 111.0]])
    assert obstacle(zones, 1, 100.0) == pytest.approx(4.0)
    assert obstacle(zones, -1, 100.0) == pytest.approx(4.0)
    assert obstacle(zones, 1, 104.5) == 0.0
    assert obstacle(zones, 1, 112.0) is None


def test_cleared_when_close_crosses_far_edge():
    zones = np.array([[104.0, 105.0]])
    assert cleared(zones, 1, 104.5, 105.5)
    assert not cleared(zones, 1, 105.2, 106.0)   # đã ở trên vùng từ trước
    assert cleared(zones, -1, 104.5, 103.5)


def _order(entry, sl_dist, prev_close):
    return Order("one:flag@H4:x:BUY", T0, Direction.BUY, MARKET, sl_dist=sl_dist, reasons=("flag",),
                 meta={"entry": entry, "prev_close": prev_close})


def test_apply_sr_filters_no_room_scales_risk_on_break_and_sets_partial():
    book = ZoneBook(np.array([np.datetime64("2026-03-01")], dtype="datetime64[ns]"),
                    [np.array([[99.0, 100.0], [106.0, 107.0]])], np.array([1.0]))
    blocked = _order(103.0, 2.5, 102.5)        # vùng cản cách 3 < 1.5 × 2.5
    broke = _order(101.0, 2.0, 99.5)           # đóng cửa vượt vùng 99–100; vùng cản cách 5 ≥ 3
    out = apply_sr([blocked, broke], book, CFG)
    assert len(out) == 1
    o = out[0]
    assert o.risk_scale == 1.5 and o.tp1_dist == pytest.approx(5.0 - 0.1) and o.tp1_fraction == 0.5
    assert "phá qua vùng S/R cứng" in o.reasons


def test_zone_expires_after_max_age_bars_since_last_touch():
    from playbook.sr_zones import _snapshots
    n = 60
    t = pd.date_range("2026-01-01", periods=n, freq="4h", tz="UTC")
    base = np.full(n, 100.0)
    high, low = base + 1, base - 1
    for i in (5, 15):            # hai đỉnh ~110 → một vùng kháng cự, chạm lần cuối ở nến 15
        high[i] = 110.0 + (i == 15) * 0.2
    df = pd.DataFrame({"time": t, "open": base, "high": high, "low": low, "close": base,
                       "close_time": t + pd.Timedelta(hours=4)})
    snaps = _snapshots(df, 2, 100, 10, 0.5, 2, 3)
    has_zone = {k: any(a >= 109 for a, _ in zones) for k, (tt, zones, _) in enumerate(snaps)}
    times = [tt for tt, _, _ in snaps]
    alive = [tt for (tt, zones, _) in snaps if any(a >= 109 for a, _ in zones)]
    assert alive and max(alive) < df["close_time"].iat[15 + 10 + 1]   # tới nến 26 vùng đã hết hạn
    assert times[-1] >= df["close_time"].iat[26] and not has_zone[len(snaps) - 1]


def test_weekly_bars_from_daily_close_with_last_daily_bar():
    from playbook.sr_zones import weekly
    days = pd.date_range("2026-03-02", periods=10, freq="D", tz="UTC")   # thứ Hai 2/3 → thứ Tư 11/3
    d = pd.DataFrame({"time": days, "open": np.arange(10.0), "high": np.arange(10.0) + 1,
                      "low": np.arange(10.0) - 1, "close": np.arange(10.0) + 0.5, "close_time": days + pd.Timedelta(days=1)})
    w = weekly(d)
    assert len(w) == 2 and w["high"].iat[0] == 6.0 and w["close"].iat[0] == 5.5   # thứ Hai 2/3 → thứ Bảy 7/3
    assert w["close_time"].iat[0] == pd.Timestamp("2026-03-08", tz="UTC") and w["close_time"].iat[1] == days[-1] + pd.Timedelta(days=1)


def _bars(rows: list[tuple[float, float, float, float]]) -> pd.DataFrame:
    """Nến từ (mở, cao, thấp, đóng)."""
    t = pd.date_range("2026-01-01", periods=len(rows), freq="h", tz="UTC")
    o, h, l, c = (np.array(x, float) for x in zip(*rows))
    return pd.DataFrame({"time": t, "open": o, "high": h, "low": l, "close": c, "close_time": t + pd.Timedelta(hours=1)})


def test_pivot_prices_by_close_ignore_wick_spikes():
    from playbook.sr_zones import pivot_prices
    # nến 2 có râu trên cao nhất nhưng giá đóng cửa cao nhất ở nến 3
    df = _bars([(10, 11, 9, 10), (10, 12, 9, 11), (11, 20, 10, 11.5), (11.5, 13, 11, 12.5),
                (12.5, 13, 10, 11), (11, 12, 9, 10), (10, 11, 8, 9)])
    hi_w, _, p_w = pivot_prices(df, 2, "wick")
    hi_c, _, p_c = pivot_prices(df, 2, "close")
    assert hi_w[2] and p_w[2] == 20
    assert hi_c[3] and not hi_c[2] and p_c[3] == 12.5
    with pytest.raises(ValueError):
        pivot_prices(df, 2, "body")


def test_zone_tests_count_one_rejection_per_visit_and_flip_after_break():
    from playbook.sr_zones import zone_tests
    df = _bars([
        (95, 96, 94, 95),        # 0 dưới vùng xa → sẵn sàng đếm
        (95, 104, 95, 101),      # 1 râu xuyên trên vùng [100, 102], đóng trong vùng → thử 1
        (101, 104, 100, 101.5),  # 2 vẫn lượt cũ (chưa rời vùng) → không đếm
        (101, 101, 94, 95),      # 3 rời vùng xa → lượt mới
        (95, 103.5, 95, 99),     # 4 râu xuyên rồi đóng dưới vùng → thử 2
        (99, 106, 99, 106),      # 5 đóng cửa qua mép trên = phá → giá ở phía trên
        (106, 106, 99, 103),     # 6 râu xuyên mép dưới, đóng trên vùng → thử 3 (vùng đổi vai)
        (103, 103, 100.5, 102.5),  # 7 râu chưa qua mép dưới → không phải thử
    ])
    atr = np.full(len(df), 4.0)
    tests = zone_tests(df, 100.0, 102.0, 0, atr, 0.1, 0.5)
    assert [i for i, _ in tests] == [1, 4, 6]
    assert [p for _, p in tests] == [104, 103.5, 99]
    assert [i for i, _ in zone_tests(df, 100.0, 102.0, 4, atr, 0.1, 0.5)] == [6]  # chỉ đếm sau lần chạm đầu
    assert zone_tests(df, 100.0, 102.0, 0, atr, 1.5, 0.5) == []                   # râu xuyên chưa đủ sâu


def test_zone_departure_takes_strongest_move_away_after_each_touch():
    from playbook.sr_zones import zone_departure
    df = _bars([(101, 102, 100, 101), (101, 102, 100, 101.5), (101, 101, 95, 96), (96, 101, 96, 101),
                (101, 110, 101, 109), (109, 109, 105, 106)])
    atr = np.full(len(df), 4.0)
    is_high = np.array([False, True, False, False, False, False])
    assert zone_departure(df, 100.0, 102.0, [1], is_high, atr, 20) == pytest.approx((100 - 95) / 4)
    assert zone_departure(df, 100.0, 102.0, [1, 3], is_high, atr, 20) == pytest.approx((110 - 102) / 4)
    assert zone_departure(df, 100.0, 102.0, [1], is_high, atr, 0) == 0.0


def test_zone_absence_counts_bars_away_before_current_or_next_visit():
    from playbook.sr_zones import zone_absence

    def absent(rows):  # vùng [100, 102], ATR 4, rời xa = đóng cửa cách ≥ 0,5 ATR
        return zone_absence(_bars(rows), 100.0, 102.0, np.full(len(rows), 4.0), 0.5)

    rows = [(101, 101.5, 100.5, 101),  # 0 trong vùng [100, 102]
            (99, 99.5, 95, 95), (95, 96, 93, 94), (94, 95, 92, 93)]  # 1–3 rời xa (≥ 0,5 × 4)
    assert absent(rows) == 3        # đang ở xa: vắng 3 nến tới nay
    rows.append((93, 100.5, 93, 99))                                       # 4 quay lại chạm vùng, chưa rời xa
    assert absent(rows) == 4        # đang trong lượt: vắng 4 nến trước lượt
    rows.append((99, 99, 90, 90))                                          # 5 rời xa lần nữa
    assert absent(rows) == 1
    assert absent(rows[:1]) == 0     # chưa từng rời xa


def test_snapshots_important_only_drops_zones_and_keeps_reference_atr():
    from bisect import bisect_right

    from playbook.sr_zones import _snapshots
    rng = np.random.default_rng(3)
    close = 100 + np.cumsum(rng.normal(0, 1.0, 600))
    open_ = np.r_[close[0], close[:-1]]
    rows = [(o, max(o, c) + w, min(o, c) - v, c)
            for o, c, w, v in zip(open_, close, rng.exponential(0.5, 600), rng.exponential(0.5, 600))]
    df = _bars(rows)
    base = _snapshots(df, 2, 100, None, 0.5, 2, 14)
    assert _snapshots(df, 2, 100, None, 0.5, 2, 14, {"depart_atr": 0.0, "away_bars": 0, "horizon": 20}) == base
    strict = _snapshots(df, 2, 100, None, 0.5, 2, 14, {"depart_atr": 2.0, "away_bars": 30, "horizon": 20})
    times = [t for t, _, _ in base]
    fewer = 0
    for t, zones, atr in strict:
        _, ref_zones, ref_atr = base[bisect_right(times, t) - 1]
        assert set(zones) <= set(ref_zones) and atr == ref_atr
        fewer += len(zones) < len(ref_zones)
    assert fewer > 0
