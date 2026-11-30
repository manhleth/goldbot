"""Tải lịch sử theo đoạn với MT5 giả lập."""
from datetime import datetime
from types import SimpleNamespace

import numpy as np
import pandas as pd

from data.mt5_source import MT5Source


class FakeMT5:
    TIMEFRAME_H1 = 16385
    MAX_SPAN_HOURS = 500  # giả lập MT5 từ chối yêu cầu quá lớn

    def __init__(self):
        self.calls = []

    def copy_rates_range(self, symbol, tf, lo: datetime, hi: datetime):
        self.calls.append((lo, hi))
        if (hi - lo).total_seconds() / 3600 > self.MAX_SPAN_HOURS:
            return None
        times = pd.date_range(pd.Timestamp(lo).ceil("h"), pd.Timestamp(hi), freq="h", inclusive="left")
        out = np.zeros(len(times), dtype=[("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"),
                                          ("close", "f8"), ("tick_volume", "i8"), ("spread", "i4")])
        out["time"] = (times - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1)
        out["open"] = out["close"] = 2000.0
        out["high"], out["low"] = 2001.0, 1999.0
        return out

    def last_error(self):
        return (-2, "Invalid params")


def test_fetch_range_in_chunks_without_gaps_or_duplicates():
    mt5 = FakeMT5()
    source = MT5Source(mt5, "XAUUSD", 0)
    start, end = pd.Timestamp("2024-01-01", tz="UTC"), pd.Timestamp("2024-03-01", tz="UTC")
    df = source.fetch_range("H1", start, end, chunk_bars=300)
    assert len(mt5.calls) > 1
    assert df["time"].iat[0] == start and df["close_time"].iat[-1] == end
    assert df["time"].is_unique and (df["time"].diff().dropna() == pd.Timedelta(hours=1)).all()


class TickMT5:
    TIMEFRAME_M15 = 15

    def __init__(self, tick_server: str | None):
        self.tick_server = tick_server

    def symbol_info_tick(self, symbol):
        if self.tick_server is None:
            return None
        ms = (pd.Timestamp(self.tick_server) - pd.Timestamp("1970-01-01")) // pd.Timedelta(milliseconds=1)
        return SimpleNamespace(time_msc=int(ms))

    def copy_rates_from_pos(self, symbol, tf, start, count):
        times = pd.date_range("2026-11-30 07:00", periods=4, freq="15min")   # giờ server (UTC+2), nến cuối đang chạy
        out = np.zeros(len(times), dtype=[("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"),
                                          ("close", "f8"), ("tick_volume", "i8"), ("spread", "i4")])
        out["time"] = (times - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1)
        out["open"] = out["close"] = 2000.0
        out["high"], out["low"] = 2001.0, 1999.0
        return out


SKEW = pd.Timedelta(seconds=300)


def test_server_now_uses_tick_time_when_local_clock_runs_ahead():
    local = pd.Timestamp("2026-11-30 06:00:14", tz="UTC")              # máy nhanh 90 giây
    source = MT5Source(TickMT5("2026-11-30 07:58:44"), "XAUUSD", 2)
    now = source.server_now(local, SKEW)
    assert now == pd.Timestamp("2026-11-30 05:58:44", tz="UTC")
    # nến 05:45 UTC chưa đóng theo server → không được trả về dù đồng hồ máy đã qua 06:00
    assert source.fetch_last("M15", 10, now)["close_time"].iat[-1] == pd.Timestamp("2026-11-30 05:45", tz="UTC")
    assert source.fetch_last("M15", 10, local)["close_time"].iat[-1] == pd.Timestamp("2026-11-30 06:00", tz="UTC")


def test_server_now_falls_back_to_local_clock_without_fresh_tick():
    local = pd.Timestamp("2026-11-30 06:00:14", tz="UTC")
    assert MT5Source(TickMT5(None), "XAUUSD", 2).server_now(local, SKEW) == local
    assert MT5Source(TickMT5("2026-11-28 23:59:00"), "XAUUSD", 2).server_now(local, SKEW) == local   # cuối tuần
