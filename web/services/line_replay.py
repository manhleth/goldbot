"""Trang "Kênh & trendline": mọi kênh giá / trendline bot vẽ trên H1/H4 từ `web.line_replay.since`, mỗi đường như lúc
bot vẽ (nhân quả) + nến sau đó, nhãn GIỮ / PHÁ ở mỗi lần giá chạm cạnh (`playbook/line_events.py`) — để người dùng
kiểm chứng độ chính xác. Chỉ hiển thị; bot không dùng."""
from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from core.timeframes import tf_delta
from data.history import load_spec, spec_path
from playbook import line_events as LE
from playbook.common import MarketData
from playbook.runner import build_market, file_stamp, load_playbook
from web.services.bot_overlays import channel_params, line_rules
from web.services.freshness import BarClock, StampedCache
from web.services.mt5_gateway import MT5Gateway
from web.services.signal_chart import BASE_TF, base_frame


def _ts(t: pd.Timestamp) -> int:
    return int(pd.Timestamp(t).timestamp())


def _item(ev: LE.LineEvent, df: pd.DataFrame, tf: str) -> dict:
    t = df["time"]
    when = t.iat[ev.found] if ev.found < len(df) else t.iat[-1] + tf_delta(tf)
    edges = [[_ts(t.iat[e.i1]), e.p1, _ts(t.iat[e.i2]), e.p2] for e in ev.edges]
    key = ":".join(f"{e.side}-{_ts(t.iat[e.i1])}-{_ts(t.iat[e.i2])}" for e in ev.edges)
    holds = sum(x.hold for x in ev.touches)
    open_end = not ev.broken and ev.end >= len(df) - 1
    return {"id": f"{ev.kind}:{tf}:{_ts(when)}:{key}", "kind": ev.kind, "shape": ev.shape, "tf": tf, "time": _ts(when),
            "edges": edges, "anchor_touches": [e.touches for e in ev.edges], "clean": ev.clean, "reacted": ev.reacted,
            "end": _ts(t.iat[max(ev.end, ev.found if ev.found < len(df) else len(df) - 1)]),
            "state": "broken" if ev.broken else "running" if open_end else "expired",
            "touches": [{"t": _ts(t.iat[x.index]), "p": x.price, "side": x.side, "hold": x.hold} for x in ev.touches],
            "holds": holds, "fails": len(ev.touches) - holds}


def summary(items: list[dict]) -> dict:
    touches = sum(len(it["touches"]) for it in items)
    holds = sum(it["holds"] for it in items)
    return {"lines": len(items), "touches": touches, "holds": holds, "hold_rate": holds / touches if touches else None}


@dataclass
class _Snapshot:
    data: MarketData
    items: list[dict]


class LineReplay:
    """Tính theo khung, tính lại khi khung đó có nến mới đóng hoặc playbook.yaml đổi; nến M15 từ MT5 (thiếu thì cache dài), khung lớn gộp như bot."""

    def __init__(self, cfg: dict, gateway: MT5Gateway, root: Path, clock: BarClock) -> None:
        self._cfg = cfg
        self._clock = clock
        self._lc = cfg["web"]["line_replay"]
        self._oc = cfg["web"]["bot_overlays"]
        self._gateway = gateway
        self._root = root
        self._lock = threading.Lock()
        self._cache = StampedCache()

    def options(self) -> dict:
        lc = self._lc
        return {"timeframes": lc["timeframes"], "since": lc["since"], "rules": lc["rules"],
                "verdicts": lc["verdicts"], "error_tags": lc["error_tags"]}

    def _market(self) -> MarketData:
        now = self._clock.now()
        start = pd.Timestamp(self._lc["since"], tz="UTC") - pd.Timedelta(days=self._lc["warmup_days"])
        base = base_frame(self._cfg, self._gateway, start, now)
        if base is None or base.empty:
            raise LookupError("Không lấy được nến (MT5 chưa kết nối và cache không có khoảng này)")
        spec = load_spec(spec_path(Path(self._cfg["data"]["cache_dir"]), self._cfg["symbol"]), self._cfg)
        return build_market(base, BASE_TF, self._cfg, spec, now)[0]

    def _compute(self, tf: str) -> _Snapshot:
        pb = load_playbook(self._root / self._cfg["bot_common"]["playbook"])
        p = pb["methods"][self._lc["method"]]
        fallback = pb["methods"][self._oc["trendlines_from"]]
        tls = p.get("tl_scales") or fallback["tl_scales"]
        pc = p.get("patterns") or fallback["patterns"]
        data = self._market()
        df = data.frame(tf)
        first = int(df["time"].searchsorted(pd.Timestamp(self._lc["since"], tz="UTC")))
        rules = LE.Rules.of(self._lc["rules"])
        cc = self._oc["channels"]
        cp, swing = channel_params(pc, cc, tf)
        _, chans = LE.channels(df, cp, swing, set(cc["shapes"]), first, rules)
        lines = LE.trendlines(df, tls["swings"], line_rules(tls, self._oc), tls["break_atr"], tls["atr"], first, rules)
        items = sorted((_item(ev, df, tf) for ev in chans + lines), key=lambda it: it["time"], reverse=True)
        return _Snapshot(data, items)

    def _snapshot(self, tf: str) -> _Snapshot:
        if tf not in self._lc["timeframes"]:
            raise ValueError(f"Khung {tf} không hỗ trợ")
        with self._lock:
            stamp = (self._clock.stamp(tf), file_stamp(self._root / self._cfg["bot_common"]["playbook"]))
            return self._cache.get(tf, stamp, lambda: self._compute(tf))

    def items(self, tf: str) -> dict:
        snap = self._snapshot(tf)
        by_kind = {k: summary([it for it in snap.items if it["kind"] == k]) for k in ("channel", "trendline")}
        return {"tf": tf, "since": self._lc["since"], "items": snap.items, "summary": by_kind,
                "data_end": _ts(snap.data.frame(tf)["time"].iat[-1])}

    def chart(self, tf: str, item_id: str) -> dict:
        """Nến quanh đường (từ trước điểm neo đầu tới sau lúc kết thúc theo dõi) — dạng dữ liệu chart nhận xét."""
        snap = self._snapshot(tf)
        item = next((it for it in snap.items if it["id"] == item_id), None)
        if item is None:
            raise KeyError(item_id)
        frame = snap.data.frame(tf)
        step = tf_delta(tf)
        first = pd.Timestamp(min(e[0] for e in item["edges"]), unit="s", tz="UTC")
        last = pd.Timestamp(item["end"], unit="s", tz="UTC")
        view = frame[(frame["time"] >= first - step * self._lc["pad_before"])
                     & (frame["time"] <= last + step * self._lc["pad_after"])].tail(self._lc["max_bars"])
        candles = [{"time": _ts(t), "open": o, "high": h, "low": lo, "close": c}
                   for t, o, h, lo, c in view[["time", "open", "high", "low", "close"]].itertuples(index=False)]
        return {"tf": tf, "candles": candles, "direction": 0, "open": False, "entry_time": item["time"], "entry": None,
                "sl": None, "sl_now": None, "tp": None, "target": None, "exit_time": None, "exit_price": None, "r": None,
                "edges": item["edges"], "breakout_time": item["end"]}
