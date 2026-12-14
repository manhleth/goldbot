"""Điều chỉnh xu hướng bằng tay: người dùng chặn một chiều lệnh khi giá tới vùng đỉnh/đáy quan trọng mà chart chưa đủ
dữ liệu để bot tự nhận ra (vd: chặn BUY ở kháng cự lớn tới khi giá đóng cửa vượt hẳn lên).

Mỗi điều chỉnh (lưu JSON trong kv `manual_bias` của journal từng bot, web ghi, bot đọc mỗi lệnh mới):
- `block`: "BUY" | "SELL" | "BOTH" — chiều bị chặn;
- `release_above` / `release_below`: hết hiệu lực khi một nến khung gốc ĐÃ ĐÓNG cửa trên / dưới mức này (sau lúc tạo);
- `expires`: hết hạn theo thời gian (ISO UTC) hoặc null;
- `note`: lý do (vd "đỉnh D1 cũ 4.380, chờ phá rồi mới BUY").
Quy tắc vẫn xác định: chỉ CHẶN lệnh, không bao giờ tự mở lệnh. Lệnh bị chặn ghi lý do `manual_bias` để đo hiệu quả sau.

Ép chiều (`force`: "BUY" | "SELL"): chặn chiều ngược lại (`block`) VÀ cho tín hiệu của chính bot theo chiều ép bỏ qua
các bộ lọc chiều (`bot_common.manual_force.overrides`: EMA H4, vĩ mô…). Bot vẫn chỉ vào khi có tín hiệu (phá mẫu hình,
bật trendline) và vẫn qua mọi bộ lọc khác (vùng S/R, lớp học, số lệnh, tin). Bắt buộc xác nhận rủi ro (`risk_ack_at`);
`against` = các khung đang ngược chiều ép lúc tạo (để đối chiếu sau). Lệnh chỉ có nhờ ép mang meta `manual_force`.
"""
from __future__ import annotations

import json
import uuid

import pandas as pd

KEY = "manual_bias"
BLOCKS = ("BUY", "SELL", "BOTH")
FORCES = ("BUY", "SELL")
OPPOSITE = {"BUY": "SELL", "SELL": "BUY"}


def load(journal) -> list[dict]:
    raw = journal.get_kv(KEY)
    return json.loads(raw) if raw else []


def save(journal, items: list[dict]) -> None:
    journal.set_kv(KEY, json.dumps(items, ensure_ascii=False))


def new_item(block: str | None, now: pd.Timestamp, release_above: float | None = None,
             release_below: float | None = None, hours: float | None = None, note: str = "", source: str | None = None,
             force: str | None = None, risk_ack: bool = False, against: list[str] | None = None) -> dict:
    """Điều chỉnh mới. `force` (ép chiều) thay cho `block`: chặn chiều ngược lại, cần `risk_ack`."""
    if force is not None:
        if force not in FORCES:
            raise ValueError(f"force phải là {', '.join(FORCES)}")
        if not risk_ack:
            raise ValueError("ép chiều cần xác nhận rủi ro")
        block = OPPOSITE[force]
    if block not in BLOCKS:
        raise ValueError(f"block phải là {', '.join(BLOCKS)}")
    if release_above is None and release_below is None and not hours:
        raise ValueError("cần ít nhất một điều kiện kết thúc: mức giá phá hoặc số giờ hiệu lực")
    item = {"id": uuid.uuid4().hex[:8], "block": block, "created_at": now.isoformat(),
            "release_above": release_above, "release_below": release_below,
            "expires": (now + pd.Timedelta(hours=hours)).isoformat() if hours else None,
            "note": note, "source": source, "ended_at": None, "ended_by": None}
    if force is not None:
        item.update(force=force, risk_ack_at=now.isoformat(), against=list(against or []))
    return item


def _covers(block: str, direction: str) -> bool:
    return block in (direction, "BOTH")


def conflict(items: list[dict], new: dict, now: pd.Timestamp) -> dict | None:
    """Điều chỉnh còn hiệu lực mâu thuẫn với `new`: ép một chiều trong khi chiều đó đang bị chặn (hoặc ngược lại)."""
    for item in items:
        if end_reason(item, now, None) is not None:
            continue
        if (new.get("force") and _covers(item["block"], new["force"])) or (
                item.get("force") and _covers(new["block"], item["force"])):
            return item
    return None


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


def active_force(items: list[dict], now: pd.Timestamp, bars: pd.DataFrame | None) -> dict | None:
    """Điều chỉnh ép chiều mới nhất còn hiệu lực, None = không ép."""
    live = [i for i in items if i.get("force") and end_reason(i, now, bars) is None]
    return max(live, key=lambda i: i["created_at"]) if live else None


def block_reason(items: list[dict], direction_name: str, now: pd.Timestamp, bars: pd.DataFrame | None) -> str | None:
    """"manual_bias" nếu có điều chỉnh còn hiệu lực chặn chiều này."""
    for item in items:
        if item["block"] in (direction_name, "BOTH") and end_reason(item, now, bars) is None:
            return "manual_bias"
    return None
