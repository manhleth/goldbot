"""Khi nào phải tính lại: mọi lớp phân tích của web chỉ dùng nến ĐÃ ĐÓNG, nên kết quả chỉ đổi khi có nến mới đóng.

`BarClock.stamp(tf)` = dấu thời điểm dữ liệu của khung `tf`; dấu không đổi → dùng lại kết quả đã tính, dù bao lâu."""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypeVar

import pandas as pd

from core.mt5_client import broker_symbol
from core.timeframes import tf_delta
from data.mt5_source import MT5Source
from web.services.mt5_gateway import MT5Gateway
from web.services.signal_chart import BASE_TF

T = TypeVar("T")


@dataclass(frozen=True)
class _Probe:
    at: float                        # time.monotonic() lúc hỏi
    now: pd.Timestamp                # giờ hiện tại theo server
    last_close: pd.Timestamp | None  # giờ đóng của nến gốc mới nhất đã đóng (None = không có MT5)


class BarClock:
    """Giờ đóng của nến gốc (M15) mới nhất, hỏi MT5 tối đa mỗi `probe_seconds`. Kèm mốc giờ hiện tại làm tròn theo khung:
    nến khung lớn có thể đóng khi không có nến M15 mới (cuối tuần), và khi không có MT5 thì vẫn làm mới đều.
    Giờ lấy theo tick server như bot (MT5Source.server_now): đồng hồ máy lệch không làm giữ nhầm nến đang chạy."""

    def __init__(self, cfg: dict, gateway: MT5Gateway, probe_seconds: float) -> None:
        self._cfg = cfg
        self._gateway = gateway
        self._probe_seconds = probe_seconds
        self._lock = threading.Lock()
        self._last: _Probe | None = None

    def _probe(self) -> _Probe:
        with self._lock:
            if self._last is None or time.monotonic() - self._last.at >= self._probe_seconds:
                self._last = self._ask(pd.Timestamp.now(tz="UTC"))
            return self._last

    def _ask(self, local: pd.Timestamp) -> _Probe:
        cfg = self._cfg
        skew = pd.Timedelta(seconds=cfg["bot_common"]["clock"]["max_skew_seconds"])

        def read(mt5) -> tuple[pd.Timestamp, pd.Timestamp | None]:
            source = MT5Source(mt5, broker_symbol(cfg), cfg["data"]["server_time"])
            now = source.server_now(local, skew)
            bars = source.fetch_last(BASE_TF, 1, now)
            return now, bars["close_time"].iat[-1] if len(bars) else None
        now, last_close = self._gateway.call(read) or (local, None)
        return _Probe(time.monotonic(), now, last_close)

    def now(self) -> pd.Timestamp:
        """Giờ tham chiếu để lấy nến đã đóng (cùng giờ với `stamp`)."""
        return self._probe().now

    def stamp(self, tf: str = BASE_TF) -> tuple:
        probe, step = self._probe(), tf_delta(tf)
        return (probe.last_close.floor(step) if probe.last_close is not None else None), probe.now.floor(step)


class StampedCache:
    """Nhớ kết quả theo khoá, tính lại khi dấu (`stamp`) đổi. Bên gọi tự khoá luồng."""

    def __init__(self) -> None:
        self._items: dict[Any, tuple[Any, Any]] = {}

    def get(self, key: Any, stamp: Any, compute: Callable[[], T | None]) -> T | None:
        """`compute` trả None (thiếu dữ liệu) thì không nhớ, lần sau thử lại."""
        hit = self._items.get(key)
        if hit is not None and hit[0] == stamp:
            return hit[1]
        value = compute()
        if value is not None:
            self._items[key] = (stamp, value)
        return value
