"""Đồng bộ channel Telegram công khai chạy nền trong web (mỗi `feeds.poll_minutes`): bài mới + ảnh của bài mới.

Chỉ đọc t.me/s/<channel> (bản xem trước công khai) — channel riêng tư/VIP không đọc được theo cách này.
Bài chỉ để người dùng đọc plan/cách trade; bot KHÔNG tự vào lệnh theo bài. Muốn áp dụng thì người dùng tạo
"điều chỉnh xu hướng" (execution/manual_bias.py) từ bài đó.
"""
from __future__ import annotations

import logging
import re
import threading
from collections.abc import Callable
from pathlib import Path

from feeds.store import FeedStore
from feeds.sync import download_media, poll_latest
from feeds.telegram_public import new_client

log = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)  # không ghi từng request ảnh vào web.log
NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{3,31}$")  # tên channel Telegram hợp lệ


def normalize(name: str) -> str:
    """Nhận "Lucytraining", "@Lucytraining" hoặc "https://t.me/Lucytraining" → "Lucytraining"."""
    name = name.strip().rstrip("/")
    name = re.sub(r"^(https?://)?(t\.me|telegram\.me)/(s/)?", "", name).lstrip("@")
    if not NAME.match(name):
        raise ValueError("tên channel không hợp lệ")
    return name


def all_channels(fc: dict, store: FeedStore) -> list[str]:
    return list(dict.fromkeys([*fc["channels"], *(c["name"] for c in store.channels())]))


def sync_channel(fc: dict, store: FeedStore, client, channel: str) -> int:
    """Bài mới nhất + ảnh của các bài đó; ghi trạng thái đồng bộ (lỗi không làm dừng channel khác)."""
    try:
        new = poll_latest(client, store, channel)
        recent = {int(p) for p in store.posts(channel)["post_id"].tail(fc.get("media_recent_posts", 40))}
        download_media(client, store, channel, Path(fc["media_dir"]), fc["request_delay_seconds"], only_ids=recent)
        store.mark_sync(channel, None)
        return new
    except Exception as exc:  # noqa: BLE001 — mạng/Telegram lỗi: ghi lại, thử lần sau
        log.warning("Đồng bộ channel %s lỗi: %s", channel, exc)
        store.mark_sync(channel, str(exc)[:300])
        return 0


def sync_all(fc: dict) -> dict[str, int]:
    with FeedStore(fc["db"]) as store, new_client(fc["timeout_seconds"]) as client:
        return {ch: sync_channel(fc, store, client, ch) for ch in all_channels(fc, store)}


class FeedSyncer:
    """Luồng nền: đồng bộ ngay khi web khởi động rồi lặp mỗi `poll_minutes`; `trigger()` để đồng bộ ngay."""

    def __init__(self, get_cfg: Callable[[], dict]) -> None:
        self._get_cfg = get_cfg  # đọc lại mỗi vòng để nhận thay đổi config (state.reload)
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._loop, name="feed-sync", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def trigger(self) -> None:
        self._wake.set()

    def run_once(self) -> dict[str, int]:
        with self._lock:
            return sync_all(self._get_cfg())

    def _loop(self) -> None:
        while True:
            try:
                result = self.run_once()
                log.info("Đồng bộ Telegram: %s", result)
            except Exception:  # noqa: BLE001
                log.exception("Đồng bộ Telegram lỗi")
            self._wake.wait(self._get_cfg()["poll_minutes"] * 60)
            self._wake.clear()
