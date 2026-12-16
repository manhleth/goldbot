"""Tính sẵn ở nền các lớp phân tích nặng của giao diện (lúc web khởi động và mỗi khi có nến mới đóng) để người dùng mở
trang là có ngay. Chỉ làm nóng cache của các service web; không đụng tới bot."""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterable

log = logging.getLogger(__name__)
Job = tuple[str, Callable[[], object]]


class Warmer:
    """Luồng nền: hỏi `stamp()` mỗi `poll_seconds`; dấu đổi → chạy lần lượt `jobs()` (việc chưa cũ thì cache trả ngay)."""

    def __init__(self, stamp: Callable[[], object], jobs: Callable[[], Iterable[Job]], poll_seconds: float) -> None:
        self._stamp = stamp
        self._jobs = jobs
        self._poll_seconds = poll_seconds
        self._done: object = None
        self._wake = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="web-warmup", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def reset(self) -> None:
        """Cấu hình vừa nạp lại (service mới, cache trống) → tính sẵn lại ngay."""
        self._done = None
        self._wake.set()

    def run_once(self) -> bool:
        """Chạy các việc nếu dấu đã đổi; trả về có chạy không. Một việc lỗi không làm hỏng việc khác."""
        stamp = self._stamp()
        if stamp == self._done:
            return False
        self._done = stamp
        started = time.monotonic()
        for name, job in self._jobs():
            try:
                job()
            except Exception:  # noqa: BLE001 — thiếu dữ liệu / MT5 lỗi: giao diện vẫn tự tính khi mở
                log.exception("Tính sẵn %s lỗi", name)
        log.debug("Tính sẵn xong sau %.1fs", time.monotonic() - started)
        return True

    def _loop(self) -> None:
        while True:
            try:
                self.run_once()
            except Exception:  # noqa: BLE001
                log.exception("Tính sẵn lỗi")
            self._wake.wait(self._poll_seconds)
            self._wake.clear()
