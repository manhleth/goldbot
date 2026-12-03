"""Điều chỉnh xu hướng bằng tay: người dùng chặn một chiều lệnh khi giá tới vùng đỉnh/đáy quan trọng mà chart chưa đủ
dữ liệu để bot tự nhận ra (vd: chặn BUY ở kháng cự lớn tới khi giá đóng cửa vượt hẳn lên).

Mỗi điều chỉnh (lưu JSON trong kv `manual_bias` của journal từng bot, web ghi, bot đọc mỗi lệnh mới):
- `block`: "BUY" | "SELL" | "BOTH" — chiều bị chặn;
- `release_above` / `release_below`: hết hiệu lực khi một nến khung gốc ĐÃ ĐÓNG cửa trên / dưới mức này (sau lúc tạo);
- `expires`: hết hạn theo thời gian (ISO UTC) hoặc null;
- `note`: lý do (vd "đỉnh D1 cũ 4.380, chờ phá rồi mới BUY").
Quy tắc vẫn xác định: chỉ CHẶN lệnh, không bao giờ tự mở lệnh. Lệnh bị chặn ghi lý do `manual_bias` để đo hiệu quả sau.
"""
from __future__ import annotations

import json
import uuid

import pandas as pd

KEY = "manual_bias"
BLOCKS = ("BUY", "SELL", "BOTH")


def load(journal) -> list[dict]:
    raw = journal.get_kv(KEY)
    return json.loads(raw) if raw else []


def save(journal, items: list[dict]) -> None:
    journal.set_kv(KEY, json.dumps(items, ensure_ascii=False))


def new_item(block: str, now: pd.Timestamp, release_above: float | None = None, release_below: float | None = None,
             hours: float | None = None, note: str = "", source: str | None = None) -> dict:
    if block not in BLOCKS:
        raise ValueError(f"block phải là {', '.join(BLOCKS)}")
    if release_above is None and release_below is None and not hours:
        raise ValueError("cần ít nhất một điều kiện kết thúc: mức giá phá hoặc số giờ hiệu lực")
    return {"id": uuid.uuid4().hex[:8], "block": block, "created_at": now.isoformat(),
            "release_above": release_above, "release_below": release_below,
            "expires": (now + pd.Timedelta(hours=hours)).isoformat() if hours else None,
            "note": note, "source": source, "ended_at": None, "ended_by": None}


def end_reason(item: dict, now: pd.Timestamp, bars: pd.DataFrame | None) -> str | None:
    """Lý do điều chỉnh đã hết hiệu lực ("expired" | "price_above" | "price_below"), None = còn hiệu lực.
    `bars`: nến khung gốc có cột close_time, close (chỉ xét nến đã đóng sau lúc tạo)."""
    if item.get("ended_by"):
        return item["ended_by"]
    if item.get("expires") and now >= pd.Timestamp(item["expires"]):
        return "expired"
    if bars is not None and len(bars):
        after = bars[(bars["close_time"] > pd.Timestamp(item["created_at"])) & (bars["close_time"] <= now)]["close"]
        if item.get("release_above") is not None and (after > item["release_above"]).any():
            return "price_above"
        if item.get("release_below") is not None and (after < item["release_below"]).any():
            return "price_below"
    return None


def refresh(items: list[dict], now: pd.Timestamp, bars: pd.DataFrame | None) -> tuple[list[dict], bool]:
    """Đánh dấu điều chỉnh đã hết hiệu lực; trả (danh sách mới, có thay đổi)."""
    changed = False
    out = []
    for item in items:
        reason = end_reason(item, now, bars)
        if reason and not item.get("ended_by"):
            item = {**item, "ended_by": reason, "ended_at": now.isoformat()}
            changed = True
        out.append(item)
    return out, changed


def block_reason(items: list[dict], direction_name: str, now: pd.Timestamp, bars: pd.DataFrame | None) -> str | None:
    """"manual_bias" nếu có điều chỉnh còn hiệu lực chặn chiều này."""
    for item in items:
        if item["block"] in (direction_name, "BOTH") and end_reason(item, now, bars) is None:
            return "manual_bias"
    return None
