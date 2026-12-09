"""Chặn mở lệnh quanh tin mạnh rồi đợi thị trường ổn định — quy tắc xác định (cấu hình `bot_common.news_guard`).

Một tin trong lịch (`news`: tiền tệ + mức impact đã lọc, cộng `manual_events`) chặn mở lệnh mới khi:
1. từ `before_minutes` trước tới `after_minutes` sau giờ tin → `news_window`;
2. sau đó, tới khi lần đầu có `calm_bars` nến khung gốc liên tiếp (mở từ giờ tin trở đi, đã đóng) có biên độ
   high − low ≤ `calm_range_atr` × ATR(`atr_period`) của nến khung gốc cuối cùng đóng trước cửa sổ tin
   → `news_unsettled`; quá `max_wait_minutes` sau giờ tin thì thôi chặn theo tin đó.
Mọi lúc: spread lúc vào > `max_spread_points` → `spread_wide`.
Chỉ dùng nến đã đóng tới `now` (không nhìn trước).
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import pandas as pd

from news.models import NewsEvent
from structure.indicators import atr

GUARD_REASONS = ("news_window", "news_unsettled", "spread_wide")


@dataclass(frozen=True, slots=True)
class GuardBlock:
    reason: str                      # một trong GUARD_REASONS
    detail: str                      # mô tả cho log
    event: NewsEvent | None = None
    until: pd.Timestamp | None = None  # chặn chắc chắn tới (cửa sổ tin) / tối đa tới (chờ ổn định)

    def as_dict(self) -> dict:
        e = self.event
        return {"reason": self.reason, "detail": self.detail, "title": e.title if e else None,
                "time": e.time.isoformat() if e else None, "until": self.until.isoformat() if self.until else None}


def spread_block(spread_points: float, cfg: dict) -> GuardBlock | None:
    limit = cfg.get("max_spread_points")
    if limit is None or spread_points <= limit:
        return None
    return GuardBlock("spread_wide", f"spread {spread_points:.0f} point > {limit}")


def _minutes(cfg: dict, key: str) -> pd.Timedelta:
    return pd.Timedelta(minutes=cfg[key])


def baseline_atr(base: pd.DataFrame, until: pd.Timestamp, period: int) -> float | None:
    """ATR của nến khung gốc cuối cùng đóng trước `until` (chỉ tính trên đoạn đuôi đủ dài cho Wilder ổn định)."""
    pre = base[base["close_time"] <= until].tail(period * 10)
    if len(pre) <= period:
        return None
    value = float(atr(pre, period).iat[-1])
    return value if value > 0 else None


def settled(event: NewsEvent, base: pd.DataFrame, now: pd.Timestamp, cfg: dict) -> bool:
    """Đã ổn định: tại một lần đóng nến nào đó từ lúc hết cửa sổ tin tới `now`, `calm_bars` nến gần nhất (mở từ giờ
    tin) đều có biên độ ≤ ngưỡng × ATR trước tin. Ổn định một lần là thôi chặn theo tin đó (không bật/tắt theo
    từng nến giật sau đó)."""
    ref = baseline_atr(base, event.time - _minutes(cfg, "before_minutes"), cfg["atr_period"])
    if ref is None:
        return False  # không đo được → bảo thủ: coi như chưa ổn định (tối đa tới max_wait_minutes)
    post = base[(base["time"] >= event.time) & (base["close_time"] <= now)]
    calm = ((post["high"] - post["low"]) <= cfg["calm_range_atr"] * ref).astype(int)
    streak = calm.rolling(cfg["calm_bars"]).sum() == cfg["calm_bars"]
    return bool((streak & (post["close_time"] >= event.time + _minutes(cfg, "after_minutes"))).any())


def news_block(now: pd.Timestamp, events: Sequence[NewsEvent], base: pd.DataFrame, cfg: dict) -> GuardBlock | None:
    """`events` = các tin đã lọc của lịch (sắp xếp tuỳ ý); trả lý do chặn đầu tiên hoặc None."""
    before, after, wait = (_minutes(cfg, k) for k in ("before_minutes", "after_minutes", "max_wait_minutes"))
    relevant = sorted((e for e in events if e.time - before <= now <= e.time + wait), key=lambda e: e.time)
    for e in relevant:
        if now <= e.time + after:
            return GuardBlock("news_window", f"{e.title} {e.time:%d/%m %H:%M} UTC (−{cfg['before_minutes']}/"
                                             f"+{cfg['after_minutes']} phút)", e, e.time + after)
    for e in relevant:
        if not settled(e, base, now, cfg):
            return GuardBlock("news_unsettled", f"sau {e.title} {e.time:%d/%m %H:%M} UTC chưa có {cfg['calm_bars']} "
                                                f"nến ≤ {cfg['calm_range_atr']} ATR (chặn tối đa tới "
                                                f"{e.time + wait:%H:%M} UTC)", e, e.time + wait)
    return None


def upcoming(now: pd.Timestamp, events: Sequence[NewsEvent]) -> dict | None:
    """Tin kế tiếp (gộp các tin cùng giờ) để hiển thị."""
    times = sorted({e.time for e in events if e.time > now})
    if not times:
        return None
    return {"time": times[0].isoformat(), "titles": [e.title for e in events if e.time == times[0]]}
