"""Chặn mở lệnh quanh tin mạnh + đợi ổn định (news/guard.py)."""
import pandas as pd

from news.guard import news_block, spread_block, upcoming
from news.models import NewsEvent

CFG = {"before_minutes": 30, "after_minutes": 30, "calm_bars": 2, "calm_range_atr": 2.0, "atr_period": 14,
       "max_wait_minutes": 240, "max_spread_points": 40}
NEWS = pd.Timestamp("2026-12-04 13:30", tz="UTC")
EVENT = NewsEvent(NEWS, "Non-Farm Employment Change", "USD", "High")


def _m15(ranges_after: list[float]) -> pd.DataFrame:
    """Nến M15: trước tin biên độ 1.0 (ATR ≈ 1), từ giờ tin biên độ theo `ranges_after`, rồi 1.0."""
    times = pd.date_range(NEWS - pd.Timedelta(hours=10), NEWS + pd.Timedelta(hours=6), freq="15min")
    after = (times - NEWS) // pd.Timedelta(minutes=15)
    rng = [ranges_after[k] if 0 <= k < len(ranges_after) else 1.0 for k in after]
    close = [3600.0] * len(times)
    return pd.DataFrame({"time": times, "close_time": times + pd.Timedelta(minutes=15), "open": close, "close": close,
                         "high": [c + r / 2 for c, r in zip(close, rng)], "low": [c - r / 2 for c, r in zip(close, rng)]})


def test_spread_block_only_above_limit():
    assert spread_block(41, CFG).reason == "spread_wide"
    assert spread_block(40, CFG) is None
    assert spread_block(500, {**CFG, "max_spread_points": None}) is None


def test_window_before_and_after_news():
    base = _m15([10.5])
    assert news_block(NEWS - pd.Timedelta(minutes=31), [EVENT], base, CFG) is None
    block = news_block(NEWS - pd.Timedelta(minutes=30), [EVENT], base, CFG)
    assert block.reason == "news_window" and block.until == NEWS + pd.Timedelta(minutes=30)
    assert news_block(NEWS + pd.Timedelta(minutes=30), [EVENT], base, CFG).reason == "news_window"


def test_waits_for_calm_bars_after_window():
    # nến tin 10.5 ATR, rồi 3.0, 1.5, 1.0 …: cần 2 nến liên tiếp ≤ 2 ATR
    base = _m15([10.5, 3.0, 1.5, 1.0])
    block = news_block(NEWS + pd.Timedelta(minutes=45), [EVENT], base, CFG)       # nến 13:45 = 3.0, 14:00 = 1.5
    assert block.reason == "news_unsettled" and block.until == NEWS + pd.Timedelta(minutes=240)
    assert news_block(NEWS + pd.Timedelta(minutes=60), [EVENT], base, CFG) is None   # 14:00 = 1.5, 14:15 = 1.0


def test_unclosed_bars_are_ignored():
    """Chỉ nến đã đóng tới `now`: lúc 14:20 nến 14:15 (biên độ 1.0) chưa đóng → còn 13:45 = 3.0 → vẫn chờ."""
    base = _m15([10.5, 3.0, 1.5, 1.0])
    assert news_block(NEWS + pd.Timedelta(minutes=50), [EVENT], base, CFG).reason == "news_unsettled"


def test_stops_waiting_after_max_wait():
    base = _m15([10.0] * 40)   # biến động cao kéo dài
    assert news_block(NEWS + pd.Timedelta(minutes=240), [EVENT], base, CFG).reason == "news_unsettled"
    assert news_block(NEWS + pd.Timedelta(minutes=241), [EVENT], base, CFG) is None


def test_upcoming_groups_events_at_same_time():
    fomc = pd.Timestamp("2026-12-09 19:00", tz="UTC")
    events = [EVENT, NewsEvent(fomc, "Federal Funds Rate", "USD", "High"),
              NewsEvent(fomc, "FOMC Statement", "USD", "High"),
              NewsEvent(fomc + pd.Timedelta(minutes=30), "FOMC Press Conference", "USD", "High")]
    assert upcoming(fomc - pd.Timedelta(hours=1), events) == {"time": fomc.isoformat(),
                                                             "titles": ["Federal Funds Rate", "FOMC Statement"]}
    assert upcoming(fomc + pd.Timedelta(hours=1), events) is None


def test_settled_once_stays_released():
    """Ổn định lúc 14:30 (2 nến ≤ 2 ATR) → nến giật 14:30 sau đó không chặn lại (không bật/tắt)."""
    base = _m15([10.5, 3.0, 1.5, 1.0, 5.0, 5.0])
    assert news_block(NEWS + pd.Timedelta(minutes=60), [EVENT], base, CFG) is None
    assert news_block(NEWS + pd.Timedelta(minutes=90), [EVENT], base, CFG) is None
