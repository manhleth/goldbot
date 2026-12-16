"""Cache theo nến đóng (web/services/freshness.py), tính sẵn ở nền (warmup.py), cache playbook và file build."""
import os
from types import SimpleNamespace

import numpy as np
import pandas as pd

from playbook.runner import load_playbook
from web.services import freshness
from web.services.freshness import BarClock, StampedCache
from web.services.warmup import Warmer

CFG = {"symbol": "XAUUSD", "mt5": {}, "data": {"server_time": 0}, "bot_common": {"clock": {"max_skew_seconds": 300}}}


class FakeMT5:
    """Nến M15 liên tục; giờ server = `tick` (nến cuối trả về là nến đang chạy)."""
    TIMEFRAME_M15 = 15

    def __init__(self, tick: pd.Timestamp):
        self.tick = tick

    def symbol_info_tick(self, _symbol):
        return SimpleNamespace(time_msc=int(self.tick.timestamp() * 1000))

    def copy_rates_from_pos(self, _symbol, _tf, _pos, count):
        times = pd.date_range(end=self.tick.floor("15min"), periods=count, freq="15min")
        out = np.zeros(count, dtype=[("time", "i8"), *((c, "f8") for c in ("open", "high", "low", "close"))])
        out["time"] = [int(t.timestamp()) for t in times]
        return out


def _clock(mt5) -> BarClock:
    return BarClock(CFG, SimpleNamespace(call=lambda fn: fn(mt5) if mt5 else None), probe_seconds=0)


def test_stamp_changes_only_when_server_closes_a_bar(monkeypatch):
    local = pd.Timestamp("2026-12-16 10:00:20", tz="UTC")  # đồng hồ máy nhanh 40 giây
    monkeypatch.setattr(freshness.pd.Timestamp, "now", lambda tz=None: local, raising=False)
    mt5 = FakeMT5(pd.Timestamp("2026-12-16 09:59:40", tz="UTC"))
    clock = _clock(mt5)
    before = clock.stamp()
    assert before[0] == pd.Timestamp("2026-12-16 09:45", tz="UTC")  # nến 09:45 chưa đóng theo server
    assert clock.now() == mt5.tick
    mt5.tick = pd.Timestamp("2026-12-16 10:00:01", tz="UTC")
    after, h4 = clock.stamp(), clock.stamp("H4")
    assert after != before and after[0] == pd.Timestamp("2026-12-16 10:00", tz="UTC")
    mt5.tick = pd.Timestamp("2026-12-16 10:14:59", tz="UTC")
    local = pd.Timestamp("2026-12-16 10:14:59", tz="UTC")
    assert clock.stamp() == after
    mt5.tick = local = pd.Timestamp("2026-12-16 10:16", tz="UTC")
    assert clock.stamp() != after and clock.stamp("H4") == h4  # có nến M15 mới nhưng nến H4 chưa đóng


def test_stamp_without_mt5_still_moves_with_time():
    last, now = _clock(None).stamp()
    assert last is None and now == now.floor("15min")


def test_stamped_cache_recomputes_on_new_stamp_and_skips_none():
    cache, calls = StampedCache(), []
    compute = lambda value: lambda: calls.append(value) or value  # noqa: E731
    assert [cache.get("k", 1, compute("a")), cache.get("k", 1, compute("b")), cache.get("k", 2, compute("c"))] == ["a", "a", "c"]
    assert cache.get("x", 1, compute(None)) is None and cache.get("x", 1, compute("d")) == "d"
    assert calls == ["a", "c", None, "d"]


def test_warmer_runs_once_per_stamp_and_survives_errors():
    stamp, ran = [1], []

    def broken():
        raise RuntimeError("thiếu dữ liệu")
    warmer = Warmer(lambda: stamp[0], lambda: [("hỏng", broken), ("ok", lambda: ran.append(stamp[0]))], 1)
    assert warmer.run_once() and not warmer.run_once()
    stamp[0] = 2
    assert warmer.run_once()
    warmer.reset()
    assert warmer.run_once() and ran == [1, 2, 2]


def test_playbook_is_reread_only_when_file_changes(tmp_path):
    path = tmp_path / "playbook.yaml"
    path.write_text("methods: {unified: {title: a}}", encoding="utf-8")
    first = load_playbook(path)
    first["methods"]["unified"]["title"] = "bị sửa"
    assert load_playbook(path)["methods"]["unified"]["title"] == "a"  # bản sao, không lẫn thay đổi của bên gọi
    path.write_text("methods: {unified: {title: b}}", encoding="utf-8")
    os.utime(path, ns=(1, 1))
    assert load_playbook(path)["methods"]["unified"]["title"] == "b"
