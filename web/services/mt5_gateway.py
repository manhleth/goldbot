"""Kết nối MT5 riêng của giao diện web (bot chạy tiến trình khác). Mọi lệnh gọi MT5 đi qua một lock."""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any, TypeVar

from core.mt5_client import broker_symbol, connect

log = logging.getLogger(__name__)
T = TypeVar("T")

_RETRY_SECONDS = 15.0


class MT5Gateway:
    def __init__(self, cfg: dict) -> None:
        self._cfg = cfg
        self._lock = threading.RLock()
        self._mt5: Any = None
        self._last_attempt = 0.0
        self.error: str | None = None

    def _ensure(self) -> Any:
        if self._mt5 is not None:
            info = self._mt5.terminal_info()
            if info is not None and info.connected:
                return self._mt5
            self._mt5 = None
        if time.monotonic() - self._last_attempt < _RETRY_SECONDS:
            return None
        self._last_attempt = time.monotonic()
        try:
            self._mt5 = connect(self._cfg)
            self.error = None
        except Exception as exc:  # noqa: BLE001 — MT5 chưa mở / chưa đăng nhập: giao diện vẫn chạy bằng cache
            self.error = str(exc)
            self._mt5 = None
        return self._mt5

    def call(self, fn: Callable[[Any], T]) -> T | None:
        with self._lock:
            mt5 = self._ensure()
            if mt5 is None:
                return None
            try:
                return fn(mt5)
            except Exception as exc:  # noqa: BLE001
                log.exception("Lỗi gọi MT5")
                self.error = str(exc)
                self._mt5 = None
                return None

    @property
    def connected(self) -> bool:
        return self._mt5 is not None

    def account(self) -> dict | None:
        def read(mt5) -> dict | None:
            info = mt5.account_info()
            if info is None:
                return None
            return {"login": info.login, "server": info.server, "name": info.name, "currency": info.currency,
                    "balance": info.balance, "equity": info.equity, "margin_free": info.margin_free,
                    "margin": info.margin, "margin_level": info.margin_level, "profit": info.profit,
                    "leverage": info.leverage,
                    "demo": info.trade_mode == mt5.ACCOUNT_TRADE_MODE_DEMO,
                    "hedging": info.margin_mode == mt5.ACCOUNT_MARGIN_MODE_RETAIL_HEDGING}
        return self.call(read)

    def owners(self) -> dict[int, str]:
        """magic → chủ lệnh: bot cũ ("live") và từng bot ONE (tên trong `bots`)."""
        owners = {self._cfg["mt5"]["magic"]: "live"}
        owners.update({bot["magic"]: name for name, bot in self._cfg.get("bots", {}).items()})
        return owners

    def positions(self) -> dict[int, dict]:
        """Lệnh đang mở của mọi bot (theo magic), kèm tên bot sở hữu."""
        symbol, owners = broker_symbol(self._cfg), self.owners()

        def read(mt5) -> dict[int, dict]:
            found = mt5.positions_get(symbol=symbol) or ()
            return {p.ticket: {"ticket": p.ticket, "volume": p.volume, "price_open": p.price_open,
                               "price_current": p.price_current, "sl": p.sl, "tp": p.tp, "profit": p.profit,
                               "swap": p.swap, "buy": p.type == mt5.POSITION_TYPE_BUY, "comment": p.comment,
                               "time": int(p.time), "magic": p.magic, "bot": owners[p.magic]}
                    for p in found if p.magic in owners}
        return self.call(read) or {}

    def price_value(self) -> float | None:
        """Tiền lời/lỗ khi giá chạy 1 đơn vị với 1 lot (tick_value / tick_size của symbol)."""
        symbol = broker_symbol(self._cfg)

        def read(mt5) -> float | None:
            info = mt5.symbol_info(symbol)
            return info.trade_tick_value / info.trade_tick_size if info and info.trade_tick_size else None
        return self.call(read)

    def quote(self) -> dict | None:
        symbol = broker_symbol(self._cfg)

        def read(mt5) -> dict | None:
            tick = mt5.symbol_info_tick(symbol)
            info = mt5.symbol_info(symbol)
            if tick is None or info is None:
                return None
            return {"bid": tick.bid, "ask": tick.ask, "spread_points": round((tick.ask - tick.bid) / info.point)}
        return self.call(read)
