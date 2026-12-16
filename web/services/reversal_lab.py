"""Trang "Đảo chiều": tín hiệu đảo chiều đúng code bot (playbook/reversal_zone.py) để người dùng xem, vẽ và nhận xét.

Mỗi tín hiệu (mẫu hình + vùng S/R W1/D1 + CHoCH H4/D1) kèm hình học, SL/TP theo docs/methods/REVERSAL.md và bot có vào
không (lý do bỏ). Backtest các cách trade tính bằng TIỀN (vốn đầu → vốn cuối), không theo R: mỗi cách trade là một tài
khoản riêng chạy qua bộ mô phỏng lệnh của backtest chính. Thời gian trả về là Unix giây UTC.
"""
from __future__ import annotations

import dataclasses
import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from core.timeframes import tf_delta
from data.history import load_spec, spec_path
from playbook.break_filter import BLOCKS as BREAK_BLOCKS
from playbook.common import MarketData
from playbook.orders import LIMIT, MARKET, Order
from playbook.portfolio import Limits, simulate
from playbook.reversal_zone import (REJECT_LABELS, atr_lookup, hold_delta, plan_atr, plan_trade, reversal_signals,
                                    with_sl)
from playbook.runner import build_market, file_stamp, load_playbook
from playbook.simulator import Bars, OrderSimulator
from playbook.simulator import Outcome as SimOutcome
from playbook.sr_zones import ZoneBook, build_book
from risk.sizing import SymbolSpec, capped, cent_account
from web.services.freshness import BarClock, StampedCache
from web.services.mt5_gateway import MT5Gateway
from web.services.reversal_story import build_story
from web.services.signal_chart import BASE_TF, base_frame


def _ts(t) -> int:
    return int(pd.Timestamp(t).timestamp())


# Các cách trade để so sánh trên cùng bộ tín hiệu (không áp lọc SL xa / R:R của bot).
ENTRY_MODES = {"break": "Vào ở nến phá", "retest": "Chờ retest neckline"}
SL_MODES = {"extreme": "SL ngoài cực trị mô hình", "near": "SL ngoài đỉnh/đáy gần nhất",
            "broken": "SL sau mức S/R vừa phá"}
TP_MODES = {"plan": "TP gần hơn: chiều cao / S/R", "height": "TP chiều cao mô hình", "r2": "TP 2R"}


def plan_key(tc: dict) -> str:
    """Tổ hợp vào / SL / TP đúng quy tắc lệnh của phương pháp (SL theo `sl_mode`)."""
    return f"break|{'broken' if tc.get('sl_mode') == 'broken' else 'extreme'}|plan"
VARIANT_KEYS = [f"{e}|{s}|{t}" for e in ENTRY_MODES for s in SL_MODES for t in TP_MODES]


def _near_extreme(frame: pd.DataFrame, o: Order) -> float:
    """Đỉnh (SELL) / đáy (BUY) cao/thấp nhất từ điểm neo mới nhất của mô hình tới nến phá (hai đỉnh: đỉnh 2,
    vai-đầu-vai: vai phải, nêm: nhịp cuối)."""
    anchor = max(pd.Timestamp(e[2]) for e in o.meta["edges"]) if o.meta.get("edges") else o.time
    seg = frame[(frame["time"] >= anchor) & (frame["close_time"] <= o.time)]
    if seg.empty:
        return o.meta["extreme"]
    return float(seg["high"].max() if int(o.direction) < 0 else seg["low"].min())


def variant_orders(frame: pd.DataFrame, o: Order, plan, atr: float, tc: dict, lc: dict,
                   rule_atr: float | None = None) -> dict[str, Order]:
    """Lệnh của từng tổ hợp vào / SL / TP (khoá "vào|sl|tp"): vào ở nến phá = lệnh thị trường ngay sau nến tín hiệu,
    retest = lệnh chờ tại neckline hết hạn sau `retest_bars` nến; SL/TP tuyệt đối, đóng sau `max_hold_bars` nến."""
    d, close, line = int(o.direction), o.meta["entry"], o.meta["line"]
    step = tf_delta(o.meta["tf"])
    buffer = lc["sl_buffer_atr"] * atr
    broken_pad = tc.get("sl_buffer_atr", lc["sl_buffer_atr"]) * (rule_atr if rule_atr is not None else atr) - buffer
    extremes = {"extreme": o.meta["extreme"], "near": _near_extreme(frame, o),
                "broken": line - d * broken_pad}  # mức vừa phá; đệm theo quy tắc lệnh (trừ đệm chung cộng ở dưới)
    entries = {"break": (MARKET, None, close, None), "retest": (LIMIT, line, line, o.time + step * lc["retest_bars"])}
    out = {}
    for em, (kind, price, entry, expiry) in entries.items():
        for sm, ext in extremes.items():
            sl = ext - d * buffer
            risk = (entry - sl) * d
            if risk <= 0:
                continue
            tps = {"plan": close + d * plan.tp_dist, "height": o.meta["target"], "r2": entry + d * 2 * risk}
            for tm, tp in tps.items():
                if (tp - entry) * d <= 0:
                    continue
                key = f"{em}|{sm}|{tm}"
                out[key] = Order(f"{o.key}|{key}", o.time, o.direction, kind, price=price, sl=sl, tp=tp,
                                 sl_dist=risk if kind == MARKET else None, expiry=expiry,
                                 max_hold=hold_delta(o.meta["tf"], tc), risk_scale=tc.get("risk_mult", 1.0),
                                 reasons=o.reasons, meta={"signal": o.key, "variant": key})
    return out


def money_run(outcomes: list[SimOutcome], spec: SymbolSpec, capital: float) -> tuple[dict, dict[str, dict]]:
    """Vốn đầu → vốn cuối của một chuỗi lệnh đã mô phỏng (lãi kép theo % equity, có spread + trượt giá)
    + lãi/lỗ từng tín hiệu (khoá = tín hiệu)."""
    filled = sorted((o for o in outcomes if o.status == "filled"), key=lambda o: o.end)
    pnl = np.array([spec.money(o.price_pnl(), 1.0) for o in filled])
    equity = capital + np.cumsum(pnl)
    peak = np.maximum.accumulate(np.concatenate([[capital], equity]))[1:]
    wins = int((pnl > 0).sum())
    ci = wilson(wins, len(pnl))
    loss = float(-pnl[pnl < 0].sum())
    end = float(equity[-1]) if len(pnl) else capital
    summary = {
        "trades": len(pnl), "missed": sum(o.status != "filled" and o.reason == "expired" for o in outcomes),
        "skipped": sum(o.status == "skipped" for o in outcomes), "winrate": wins / len(pnl) if len(pnl) else None,
        "wr_lo": ci[0] if ci else None, "wr_hi": ci[1] if ci else None, "start": capital, "end": end,
        "return_pct": (end - capital) / capital * 100, "min_equity": float(min(capital, equity.min())) if len(pnl) else capital,
        "max_dd_pct": float(((peak - equity) / peak).max() * 100) if len(pnl) else 0.0,
        "profit_factor": float(pnl[pnl > 0].sum()) / loss if loss > 0 else None,
    }
    trades = {o.order.meta["signal"]: {"pnl": round(float(x), 2), "reason": o.legs[-1].exit_reason,
                                       "entry_time": _ts(o.entry_time), "exit_time": _ts(o.end), "lot": o.volume,
                                       "entry": o.entry, "sl": o.sl, "tp": o.tp}
              for o, x in zip(filled, pnl)}
    return summary, trades


def _edges(o: Order) -> list:
    return [[_ts(t1), p1, _ts(t2), p2] for t1, p1, t2, p2 in o.meta.get("edges", [])]


def _item(o: Order, plan, atr: float) -> dict:
    d = int(o.direction)
    entry = o.meta["entry"]
    return {
        "key": o.key, "time": _ts(o.time), "tf": o.meta["tf"], "kind": o.meta["kind"],
        "direction": "BUY" if d > 0 else "SELL", "entry": entry, "sl": entry - d * o.sl_dist,
        "extreme": o.meta["extreme"], "line": o.meta["line"], "target": o.meta["target"],
        "tp": entry + d * plan.tp_dist, "tp_source": plan.tp_source, "rr": round(plan.rr, 2),
        "sl_atr": round(plan.sl_atr, 2), "atr": float(atr), "status": plan.reject or "ok",
        "blocked": plan.reject in BLOCKED,
        "status_label": REJECT_LABELS.get(plan.reject, "Bot vào lệnh"),
        "zone": o.meta.get("reversal_zone"), "choch": [{"tf": tf, "time": _ts(t)} for tf, t in o.meta.get("choch", [])],
        "edges": _edges(o), "breakout_time": _ts(o.meta["breakout_time"]), "reasons": list(o.reasons),
        "squeeze": _squeeze(o.meta.get("squeeze")), "sl_anchor": o.meta.get("sl_anchor", "extreme"),
        "wedge": o.meta.get("wedge"),
    }


def _squeeze(sq: dict | None) -> dict | None:
    """Trendline nén (đáy cao dần / đỉnh thấp dần): [t1, p1, t2, p2] + số chạm."""
    if not sq:
        return None
    t1, p1, t2, p2, touches = sq["line"]
    return {"line": [_ts(t1), p1, _ts(t2), p2], "touches": touches, "zone": sq.get("zone")}


BLOCKED = {"squeeze", "wedge_weak", *BREAK_BLOCKS}  # bị quy tắc chặn (vẫn hiện để xem)


def matches(item: dict, direction: str | None, status: str | None, kind: str | None) -> bool:
    """Bộ lọc danh sách tín hiệu (giống giao diện): chiều, bot vào / bị loại, loại mẫu hình."""
    status_ok = {None: True, "": True, "ok": item["status"] == "ok", "rejected": item["status"] != "ok",
                 "blocked": item["blocked"], "unblocked": not item["blocked"]}
    return ((not direction or item["direction"] == direction)
            and status_ok.get(status, True)
            and (not kind or item["kind"] == kind))


@dataclass
class _Snapshot:
    data: MarketData
    items: list[dict]
    orders: dict[str, dict[str, Order]]   # tín hiệu → tổ hợp → lệnh
    book: ZoneBook
    rc: dict
    sim: OrderSimulator
    limits: Limits
    spec: SymbolSpec
    settings: dict
    payload: dict
    stories: dict[str, dict] = field(default_factory=dict)


class ReversalLab:
    """Tính tín hiệu theo phương pháp (khối `reversal` trong playbook.yaml) trên nến M15 (MT5, không có thì cache);
    cache theo (phương pháp, số ngày) tới khi có nến `refresh_tf` mới đóng hoặc playbook.yaml đổi. Backtest các cách trade bằng tiền: bộ mô phỏng lệnh của
    backtest chính (spread + trượt giá, lot làm tròn, lãi kép theo % equity của phương pháp × `risk_mult`)."""

    def __init__(self, cfg: dict, gateway: MT5Gateway, root: Path, clock: BarClock) -> None:
        self._cfg = cfg
        self._clock = clock
        self._lc = cfg["web"]["reversal_lab"]
        self._gateway = gateway
        self._root = root
        self._lock = threading.Lock()
        self._cache = StampedCache()
        self._path = root / cfg["bot_common"]["playbook"]

    def _playbook(self) -> dict:
        return load_playbook(self._path)

    def methods(self) -> list[dict]:
        """Phương pháp có khối `reversal.trade` (dùng được cho trang này)."""
        pb = self._playbook()
        return [{"key": k, "title": m.get("title", k)} for k, m in pb["methods"].items()
                if (m.get("reversal") or {}).get("trade")]

    def _market(self, start: pd.Timestamp, now: pd.Timestamp) -> tuple[MarketData, Bars, SymbolSpec] | None:
        base = base_frame(self._cfg, self._gateway, start, now)
        if base is None or base.empty:
            return None
        spec = load_spec(spec_path(Path(self._cfg["data"]["cache_dir"]), self._cfg["symbol"]), self._cfg)
        data, bars = build_market(base, BASE_TF, self._cfg, spec, now)
        return data, bars, spec

    def _account(self, p: dict, tc: dict, bars: Bars, spec: SymbolSpec) -> tuple[OrderSimulator, Limits, SymbolSpec, dict]:
        """Tài khoản mô phỏng: vốn `capital`, tài khoản cent nếu có `cent_scale`, rủi ro + lot tối đa của phương pháp."""
        cent = self._lc.get("cent_scale")
        max_lot = p.get("max_lot")
        if cent:
            spec = cent_account(spec, cent)
            max_lot = max_lot / cent if max_lot else None
        spec = capped(spec, max_lot)
        sim = OrderSimulator(bars, spec, p["risk_per_trade_money"], self._cfg["backtest"]["slippage_points"], [],
                             None, bool(p.get("min_lot_fallback")))
        limits = Limits(self._lc["max_positions"], None, p.get("risk_pct"), float(self._lc["capital"]),
                        tuple(tuple(c) for c in (p.get("risk_caps") or [])))
        settings = {"capital": limits.initial_equity, "risk_pct": limits.risk_pct,
                    "risk_money": None if limits.risk_pct is not None else p["risk_per_trade_money"],
                    "risk_mult": tc.get("risk_mult", 1.0), "cent": bool(cent), "max_positions": limits.max_positions,
                    "max_hold": (f"{tc['max_hold_days']} ngày" if tc.get("max_hold_days")
                                 else f"{tc['max_hold_bars']} nến khung mẫu hình"),
                    "retest_bars": self._lc["retest_bars"]}
        return sim, limits, spec, settings

    def _compute(self, method: str, days: int) -> _Snapshot:
        pb = self._playbook()
        if method not in pb["methods"] or not (pb["methods"][method].get("reversal") or {}).get("trade"):
            raise ValueError(f"Phương pháp {method} không có khối reversal.trade trong playbook.yaml")
        p = {**pb["common"], **pb["methods"][method]}
        rc, tc = p["reversal"], p["reversal"]["trade"]
        now = self._clock.now()
        since = now - pd.Timedelta(days=days)
        market = self._market(since - pd.Timedelta(days=self._lc["history_days"]), now)
        if market is None:
            raise LookupError("Không lấy được nến (MT5 chưa kết nối và cache không có khoảng này)")
        data, bars, spec = market
        book = build_book(data, rc["zones"])
        atr_of = atr_lookup(data, rc["patterns"]["timeframes"], rc["patterns"]["atr"])
        items, orders = [], {}
        for o in reversal_signals(data, rc, method, None, book, keep_blocked=True):
            if o.time < since or o.key in orders:  # cùng nến phá, nhiều cặp đỉnh/đáy → một ý tưởng lệnh (giữ cái đầu)
                continue
            atr = atr_of(o)
            rule_atr = plan_atr(o, tc, book, atr_of)
            o = with_sl(o, tc, rule_atr)
            plan = plan_trade(o, tc, book.at(o.time)[0], rule_atr)
            if o.meta.get("blocked"):  # bị quy tắc chặn (vd nén vào vùng) — vẫn hiện để xem
                plan = dataclasses.replace(plan, reject=o.meta["blocked"])
            items.append(_item(o, plan, atr))
            orders[o.key] = variant_orders(data.frame(o.meta["tf"]), o, plan, atr, tc, self._lc, rule_atr)
        items.sort(key=lambda it: it["time"], reverse=True)
        sim, limits, spec, settings = self._account(p, tc, bars, spec)
        payload = {"method": method, "title": p.get("title", method), "days": days, "items": items,
                   "rules": {"trade": tc, "zone": rc["zone"], "choch": rc.get("choch"), "kinds": rc["kinds"],
                             "timeframes": rc["patterns"]["timeframes"]},
                   "data_end": _ts(data.frame(BASE_TF)["time"].iat[-1]),
                   "variants": {"entry": ENTRY_MODES, "sl": SL_MODES, "tp": TP_MODES, "plan": plan_key(tc)}}
        return _Snapshot(data, items, orders, book, rc, sim, limits, spec, settings, payload)

    def _snapshot(self, method: str, days: int) -> _Snapshot:
        with self._lock:
            stamp = (self._clock.stamp(self._lc["refresh_tf"]), file_stamp(self._path))
            return self._cache.get((method, days), stamp, lambda: self._compute(method, days))

    def signals(self, method: str, days: int) -> dict:
        return self._snapshot(method, days).payload

    def backtest(self, method: str, days: int, direction: str | None = None, status: str | None = None,
                 kind: str | None = None, review: bool = False) -> dict:
        """Mỗi cách trade = một tài khoản riêng vào lần lượt các tín hiệu đang lọc: vốn đầu → vốn cuối."""
        snap = self._snapshot(method, days)
        only = set((self._lc.get("review_set") or {}).get("keys") or []) if review else None
        keys = [it["key"] for it in snap.items if matches(it, direction, status, kind)
                and (only is None or it["key"] in only)]
        rows, trades = [], {}
        for variant in VARIANT_KEYS:
            orders = [snap.orders[k][variant] for k in keys if variant in snap.orders[k]]
            outcomes = simulate(orders, snap.sim, snap.limits, snap.spec, self._cfg["sessions"])
            summary, trades[variant] = money_run(outcomes, snap.spec, snap.limits.initial_equity)
            entry, sl, tp = variant.split("|")
            rows.append({"key": variant, "entry": entry, "sl": sl, "tp": tp, "signals": len(orders), **summary})
        rows.sort(key=lambda r: r["end"], reverse=True)
        return {"signals": len(keys), "settings": snap.settings, "rows": rows, "trades": trades}

    @staticmethod
    def story(snap: _Snapshot, item: dict) -> dict:
        """Lý do vào lệnh có số liệu + hình học vẽ chart (tính một lần cho mỗi tín hiệu)."""
        if item["key"] not in snap.stories:
            zones, zone_atr = snap.book.at(pd.Timestamp(item["time"], unit="s", tz="UTC"))
            snap.stories[item["key"]] = build_story(snap.data, snap.rc, item, zones, zone_atr)
        return snap.stories[item["key"]]

    def chart(self, method: str, days: int, key: str, tf: str | None) -> dict:
        """Nến khung `tf` (mặc định khung mẫu hình) quanh tín hiệu, nhiều nến hai bên + hình học để vẽ tay."""
        snap = self._snapshot(method, days)
        item = next((it for it in snap.items if it["key"] == key), None)
        if item is None:
            raise KeyError(key)
        story = self.story(snap, item)
        tf = tf or item["tf"]
        if tf not in self._lc["chart_tfs"]:
            raise ValueError(f"Khung {tf} không hỗ trợ")
        frame = snap.data.frame(tf)
        step = tf_delta(tf)
        starts = ([e[0] for e in item["edges"]] + [c["time"] for c in item["choch"]] + [item["time"]]
                  + [x["t"] for x in story["touches"]] + [c["swing_time"] for c in story["choch"] if c["swing_time"]])
        first = pd.Timestamp(min(starts), unit="s", tz="UTC")
        last = pd.Timestamp(item["time"], unit="s", tz="UTC") + hold_delta(item["tf"], snap.rc["trade"])
        lo_t, hi_t = first - step * self._lc["pad_before"], last + step * self._lc["pad_after"]
        view = frame[(frame["time"] >= lo_t) & (frame["time"] <= hi_t)]
        if len(view) > self._lc["max_bars"]:
            i_sig = int(view["time"].searchsorted(pd.Timestamp(item["time"], unit="s", tz="UTC")))
            i0 = max(0, min(i_sig - self._lc["max_bars"] * 3 // 4, len(view) - self._lc["max_bars"]))
            view = view.iloc[i0:i0 + self._lc["max_bars"]]
        candles = [{"time": _ts(t), "open": o, "high": h, "low": lo, "close": c}
                   for t, o, h, lo, c in view[["time", "open", "high", "low", "close"]].itertuples(index=False)]
        zone = item["zone"]
        return {
            "tf": tf, "candles": candles, "direction": 1 if item["direction"] == "BUY" else -1, "open": False,
            "entry_time": item["time"], "entry": item["entry"], "sl": item["sl"], "sl_now": None, "tp": item["tp"],
            "target": item["target"], "exit_time": None, "exit_price": None, "r": None,
            "edges": item["edges"], "breakout_time": item["breakout_time"],
            "zone": {"low": zone[0], "high": zone[1], "from": _ts(first - step * 20),
                     "to": _ts(last + step * 10)} if zone else None,
            "choch": item["choch"], "story": story,
        }


def wilson(wins: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = wins / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return float(mid - half), float(mid + half)
