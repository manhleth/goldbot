"""Kết nối terminal MT5."""
from __future__ import annotations

import os
import re
from collections.abc import Iterable
from typing import Any

SUFFIX = r"[a-z0-9.#_+\-]{0,8}"  # hậu tố chữ thường theo loại tài khoản (XAUUSDm, GOLD#, GOLD.r, GOLDmicro ở XM)


def broker_symbol(cfg: dict) -> str:
    """Tên symbol ở broker (`mt5.symbol`, vd GOLD ở XM); trống = `symbol`. Cache/journal luôn theo `symbol`."""
    return cfg["mt5"].get("symbol") or cfg["symbol"]


def find_symbol(names: Iterable[str], aliases: list[str]) -> str | None:
    """Tên vàng ở broker: khớp đúng một alias trước, rồi alias + hậu tố ngắn, theo thứ tự alias."""
    names = sorted(set(names))
    exact = [alias for alias in aliases if alias in names]
    if exact:
        return exact[0]
    for alias in aliases:
        pattern = re.compile(re.escape(alias) + SUFFIX)
        hits = [name for name in names if pattern.fullmatch(name)]
        if hits:
            return hits[0]
    return None


def tradable_symbols(mt5: Any) -> list[str]:
    return [s.name for s in mt5.symbols_get() or () if s.trade_mode == mt5.SYMBOL_TRADE_MODE_FULL]


def initialize(cfg: dict) -> Any:
    """Khởi tạo MT5 (terminal đang mở hoặc theo `mt5.path/login/server`). Trả về module MetaTrader5."""
    import MetaTrader5 as mt5

    conn = cfg["mt5"]
    kwargs: dict[str, Any] = {}
    if conn.get("path"):
        kwargs["path"] = conn["path"]
    if conn.get("login"):
        kwargs["login"] = int(conn["login"])
        kwargs["server"] = conn.get("server")
        password = os.environ.get(conn.get("password_env") or "")
        if password:
            kwargs["password"] = password
    if not mt5.initialize(**kwargs):
        raise ConnectionError(f"MT5 initialize lỗi: {mt5.last_error()}")
    return mt5


def connect(cfg: dict) -> Any:
    """Khởi tạo MT5 và chọn symbol. Trả về module MetaTrader5 đã kết nối."""
    mt5 = initialize(cfg)
    symbol = broker_symbol(cfg)
    if not mt5.symbol_select(symbol, True):
        error = mt5.last_error()
        found = find_symbol(tradable_symbols(mt5), cfg["mt5"].get("symbol_aliases") or [])
        mt5.shutdown()
        hint = f" — broker có {found}: chạy setup.bat (hoặc `python main.py doctor --fix`) để dùng tên này" if found else ""
        raise ConnectionError(f"Không chọn được symbol {symbol}: {error}{hint}")
    return mt5
