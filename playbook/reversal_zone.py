"""Lệnh đảo chiều BỔ SUNG cho bot ONE (docs/methods/REVERSAL.md): hai đỉnh/đáy, vai-đầu-vai, nêm tại vùng S/R mạnh
W1/D1, có CHoCH khung H4/D1; đánh ngắn, SL/TP cố định; sau đảo chiều bật trạng thái xu hướng mới cho lệnh chính.

Quy tắc xác định, không nhìn trước:
1. Mẫu hình: playbook/patterns (bật `reversals` + `wedge`) trên `patterns.timeframes`, chỉ giữ loại trong `kinds`.
2. Vùng: build_book(`zones`) — cực trị mô hình nằm trong vùng ± `zone.near_atr` × ATR vùng, vùng ở phía sau giá vào.
   `zone.mode`: require (chỉ nhận ở vùng) | bonus (ngoài vùng rủi ro × `out_mult`).
3. CHoCH (`choch`, null = tắt): ở ít nhất một khung trong `choch.timeframes`, nến đã đóng gần nhất trước nến phá có
   cấu trúc swing (trend_structure, không trendline) cùng chiều lệnh, và lần đổi chiều sang chiều lệnh xảy ra trong
   `max_bars` nến gần nhất của khung đó.
   `min_height_atr` (tùy chọn): chiều cao mô hình ≥ N × ATR vùng (ATR D1) — chỉ nhận mô hình lớn (sóng D1).
4. Lệnh (`trade`): SL ngoài cực trị (patterns), bỏ nếu > `max_sl_atr` × ATR (`atr_basis`: pattern = ATR khung mẫu hình,
   zone = ATR vùng/D1); TP (`tp_mode`): nearest = mức gần hơn giữa chiều cao mô hình và mép vùng S/R gần nhất phía trước,
   zone = mép vùng S/R kế tiếp (không có vùng → chiều cao mô hình); lùi `zone_buffer_atr` × ATR; bỏ nếu R:R < `min_rr`.
   Giữ tối đa `max_hold_days` ngày hoặc `max_hold_bars` nến khung mẫu hình.
   `exit`: tp (mặc định) = TP cố định, không dời SL; trail = bỏ TP, dời SL theo đỉnh/đáy như lệnh chính (biến thể gồng
   của backtest/bot), TP chỉ dùng để lọc R:R lúc vào — bắt trọn sóng dài; partial = chốt `partial_fraction` khối lượng tại
   TP (vùng kế tiếp) rồi dời hòa vốn, phần còn lại gồng theo đỉnh/đáy.
   `sl_mode`: extreme (mặc định) = SL ngoài cực trị mô hình; broken = SL sau mức S/R vừa bị phá (neckline / cạnh nêm tại
   nến phá) `sl_buffer_atr` × ATR — đã phá cấu trúc khung lớn thì không cần SL xa (người dùng 2026-12-02). Không gồng
   (`keep_tp`, `no_trail`), đóng sau `max_hold_bars` nến khung mẫu hình, rủi ro × `risk_mult`, nhóm `reversal`
   (giới hạn số lệnh mở bằng `group_limits` của bot), không qua học kinh nghiệm.
5. Trạng thái xu hướng mới (`regime`): từ mỗi tín hiệu đủ 1–3 tới khi nến khung mẫu hình đóng cửa vượt mốc vô hiệu
   (SL), EMA H4 đã cùng chiều mới, quá `max_days` ngày, hoặc có tín hiệu đảo chiều mới hơn.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.timeframes import TF_MINUTES
from playbook import indicators as ind
from playbook.break_filter import filter_breaks, lookback
from playbook.common import MarketData
from playbook.orders import Order
from playbook.patterns import patterns
from playbook.sr_zones import ZoneBook, build_book, obstacle, zone_frame
from playbook.trend_structure import structure_trend
from playbook.trendlines import LineRules
from playbook.range_zone import range_orders
from playbook.wave_trendline import tl_wave_signals
from playbook.wedge_detect import wedge_orders
from playbook.wedge_quality import WedgeJudge
from playbook.zone_squeeze import blocking, scanners, squeeze_signals

PATTERN_KINDS = {"double_top", "double_bottom", "head_shoulders", "inv_head_shoulders"}
GROUP = "reversal"


def _utc64(times: pd.Series) -> np.ndarray:
    return times.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy(dtype="datetime64[ns]")


def _t64(t: pd.Timestamp) -> np.datetime64:
    return np.datetime64(t.tz_convert("UTC").tz_localize(None))


def _zone_at(zones: np.ndarray, atr: float, d: int, entry: float, extreme: float, near_atr: float) -> np.ndarray | None:
    """Vùng chứa cực trị mô hình (nới ± near_atr × ATR) và nằm sau giá vào; None nếu không có."""
    if not len(zones) or not np.isfinite(atr):
        return None
    pad = near_atr * atr
    low, high = zones[:, 0], zones[:, 1]
    behind = low > entry if d == -1 else high < entry
    hit = behind & (low - pad <= extreme) & (extreme <= high + pad)
    return zones[hit][0] if hit.any() else None


# ---------- CHoCH khung lớn ----------

@dataclass(frozen=True)
class Structure:
    """Cấu trúc swing một khung: `close_time`, chiều từng nến, vị trí nến đổi chiều gần nhất (−1 = chưa đổi)."""
    tf: str
    close_time: np.ndarray
    trend: np.ndarray
    flip: np.ndarray
    max_bars: int


def structure(df: pd.DataFrame, tf: str, swing: int, max_bars: int) -> Structure:
    trend = structure_trend(df, swing, "neutral", LineRules(2, 0.3, 2, 8), 0.2, 14, use_trendline=False)
    flip = np.full(len(trend), -1)
    last = -1
    for k in range(1, len(trend)):
        if trend[k] != 0 and trend[k] == -trend[k - 1]:
            last = k  # đổi chiều (CHoCH); từ 0 sang ±1 lúc đầu chuỗi không tính
        flip[k] = last
    times = _utc64(df["close_time"])
    return Structure(tf, times, trend, flip, max_bars)


def choch_at(s: Structure, t: pd.Timestamp, d: int) -> pd.Timestamp | None:
    """Thời điểm nến CHoCH theo chiều d còn hiệu lực tại t (nến đã đóng ≤ t), None nếu không có."""
    j = int(np.searchsorted(s.close_time, _t64(t), side="right")) - 1
    if j < 0 or s.trend[j] != d or s.flip[j] < 0 or j - s.flip[j] > s.max_bars:
        return None
    return pd.Timestamp(s.close_time[s.flip[j]], tz="UTC")


def structures(data: MarketData, cfg: dict | None) -> list[Structure]:
    if not cfg:
        return []
    return [structure(zone_frame(data, tf), tf, c["swing"], c["max_bars"]) for tf, c in cfg["timeframes"].items()]


# ---------- tín hiệu đảo chiều (mẫu hình + vùng + CHoCH) ----------

def _scan(data: MarketData, cfg: dict, code: str, since) -> list[Order]:
    """Mẫu hình đảo chiều; có `wedge_detect` thì nêm lấy từ bộ dò nêm hai cạnh cùng khoảng thời gian (thay nêm cũ)."""
    kinds = set(cfg["kinds"])
    if not kinds:
        return []  # không dùng mẫu hình (vd chỉ phá vùng đi ngang)
    new_wedge = bool(cfg.get("wedge_detect")) and "wedge_break" in kinds
    p = {**cfg["patterns"], "reversals": sorted(kinds & PATTERN_KINDS), "wedge": "wedge_break" in kinds and not new_wedge,
         "code": code, "scan_since": since}
    orders = [o for o in patterns(data, p).orders if o.meta.get("kind") in kinds]
    if new_wedge:
        orders = sorted(orders + wedge_orders(data, cfg, code, since), key=lambda o: o.time)
    return orders


def _judge(cache: dict, data: MarketData, cfg: dict, tf: str) -> WedgeJudge:
    if tf not in cache:
        swing = cfg["patterns"]["swing"]
        cache[tf] = WedgeJudge(data.frame(tf), swing[tf] if isinstance(swing, dict) else swing, cfg["patterns"]["atr"],
                               cfg["wedge"])
    return cache[tf]


def _bar(data: MarketData, o: Order) -> int:
    """Vị trí nến phá trong khung mẫu hình."""
    return int(data.frame(o.meta["tf"])["time"].searchsorted(pd.Timestamp(o.meta["breakout_time"])))


def reversal_signals(data: MarketData, cfg: dict, code: str, since=None, book: ZoneBook | None = None,
                     frames: list[Structure] | None = None, keep_blocked: bool = False) -> list[Order]:
    """Tín hiệu đảo chiều đã xác nhận (mẫu hình + vùng + CHoCH), chưa áp quy tắc lệnh; có `squeeze` thì chặn tín hiệu
    ngược hướng nén (`keep_blocked`: giữ lại với meta `blocked` để xem) và thêm lệnh phá vùng theo hướng nén."""
    zc = cfg["zone"]
    book = book or build_book(data, cfg["zones"])
    frames = structures(data, cfg.get("choch")) if frames is None else frames
    sc = cfg.get("squeeze") or {}
    scans = scanners(data, cfg) if sc else {}
    judges: dict[str, WedgeJudge] = {}
    out, seen = [], set()
    for o in _scan(data, cfg, code, since):
        if o.key in seen:
            continue  # cùng nến phá ghép được nhiều cặp đỉnh/đáy → một ý tưởng lệnh (giữ cái đầu)
        d = int(o.direction)
        zones, atr = book.at(o.time)
        zone = _zone_at(zones, atr, d, o.meta["entry"], o.meta["extreme"], zc["near_atr"])
        if zone is None and zc["mode"] == "require":
            continue
        if cfg.get("min_height_atr") and not abs(o.meta["target"] - o.meta["line"]) >= cfg["min_height_atr"] * atr:
            continue  # mô hình nhỏ hơn sóng D1
        chochs = [(s.tf, t) for s in frames if (t := choch_at(s, o.time, d)) is not None]
        if frames and not chochs:
            continue
        scale = zc.get("in_mult", 1.0) if zone is not None else zc.get("out_mult", 1.0)
        notes = [f"cực trị mô hình tại vùng S/R {zone[0]:.2f}–{zone[1]:.2f}" if zone is not None else "ngoài vùng S/R"]
        notes += [f"CHoCH {tf} {t:%d/%m %H:%M}" for tf, t in chochs]
        meta = {**o.meta, "reversal_zone": None if zone is None else zone.tolist(),
                "choch": [[tf, str(t)] for tf, t in chochs]}
        sig = dataclasses.replace(o, risk_scale=o.risk_scale * scale, reasons=(*o.reasons, *notes), meta=meta)
        if cfg.get("wedge") and o.meta["kind"] == "wedge_break":  # nêm chuẩn (playbook/wedge_quality.py)
            wc = _judge(judges, data, cfg, o.meta["tf"]).check(o.meta["edges"], _bar(data, o))
            info = {"touches": list(wc.touches), "violations": wc.violations, "alternations": wc.alternations,
                    "converge": wc.converge, "reason": wc.reason}
            if not wc.ok and not keep_blocked:
                continue
            sig = dataclasses.replace(sig, meta={**sig.meta, "wedge": info,
                                                 **({} if wc.ok else {"blocked": "wedge_weak"})})
        sq = blocking(sig, scans, book) if sc.get("block") and not sig.meta.get("blocked") else None
        if sq is not None:
            if not keep_blocked:
                continue
            ln = sq.line
            times = data.frame(o.meta["tf"])["time"]
            sig = dataclasses.replace(sig, meta={**sig.meta, "blocked": "squeeze", "squeeze": {
                "line": [str(times.iat[ln.i1]), float(ln.p1), str(times.iat[ln.i2]), float(ln.p2), ln.touches],
                "zone": list(sq.zone)}})
        seen.add(o.key)
        out.append(sig)
    if cfg.get("trendline"):  # phá trendline sóng D1 (playbook/wave_trendline.py) thay cho nêm
        out += tl_wave_signals(data, cfg, code, book, since)
    return out + _breaks(data, cfg, code, since, book, scans, keep_blocked)


def _breaks(data: MarketData, cfg: dict, code: str, since, book: ZoneBook, scans: dict, keep_blocked: bool
            ) -> list[Order]:
    """Lệnh phá vùng theo hướng nén + phá vùng đi ngang, qua bộ lọc `break_filter` (playbook/break_filter.py)."""
    bf = cfg.get("break_filter")
    tfs = [*scans, *([cfg["range"].get("tf", "D1")] if cfg.get("range") else [])]
    start = since - lookback(bf, tfs) if since is not None else None
    found = []
    if (cfg.get("squeeze") or {}).get("trade"):
        found += squeeze_signals(scans, book, code, start)
    if cfg.get("range"):  # phá vùng đi ngang tại kháng cự / hỗ trợ (playbook/range_zone.py)
        rz = cfg["range"].get("zones")  # bộ vùng riêng (vd cho phép 2 chạm — số lần giá chặn đã đếm bằng min_tests)
        found += range_orders(data, cfg, code, build_book(data, rz) if rz else book, start)
    return [o for o in filter_breaks(data, found, bf)
            if (keep_blocked or not o.meta.get("blocked")) and (since is None or o.time > since)]


# ---------- quy tắc lệnh ngắn ----------

def _tp_dist(o: Order, zones: np.ndarray, atr: float, buffer_atr: float, mode: str = "nearest",
             skip_atr: float = 0.0) -> tuple[float, str]:
    """Khoảng TP (lùi buffer trước mép vùng): nearest = gần hơn giữa chiều cao mô hình và vùng S/R gần nhất phía trước;
    zone = vùng S/R kế tiếp phía trước (không có vùng → chiều cao mô hình). Bỏ qua vùng cách giá vào < `skip_atr` × ATR."""
    d, entry = int(o.direction), o.meta["entry"]
    height = (o.meta["target"] - entry) * d
    if mode == "height":  # TP = mục tiêu chiều cao mô hình (active-trading Lớp 7), không xét vùng S/R
        return height, "chiều cao mô hình"
    gap = obstacle(zones, d, entry, skip_atr * atr if np.isfinite(atr) else 0.0)
    if gap is not None and np.isfinite(atr) and (mode == "zone" or gap - buffer_atr * atr < height):
        return gap - buffer_atr * atr, "vùng S/R"
    return height, "chiều cao mô hình"


@dataclass(frozen=True)
class TradePlan:
    """Đánh giá một tín hiệu theo quy tắc lệnh ngắn: khoảng TP, nguồn TP, R:R, SL theo ATR, lý do bỏ (None = vào)."""
    tp_dist: float
    tp_source: str
    rr: float
    sl_atr: float
    reject: str | None


REJECT_LABELS = {"no_atr": "Thiếu ATR", "sl_far": "SL quá xa", "rr_low": "R:R thấp", "squeeze": "Nén vào vùng",
                 "wedge_weak": "Nêm không chuẩn", "unconfirmed": "Phá chưa xác nhận",
                 "sideway": "Đi ngang trong vùng", "against_trend": "Ngược xu hướng D1"}


def with_sl(o: Order, tc: dict, atr: float) -> Order:
    """Áp `sl_mode` của quy tắc lệnh: broken → SL sau mức vừa bị phá (meta `line`) `sl_buffer_atr` × ATR;
    half → SL ở giữa mô hình: lùi nửa chiều cao từ neckline (active-trading Lớp 7, R:R ≈ 2 theo cấu trúc)."""
    mode = tc.get("sl_mode", "extreme")
    if mode not in ("broken", "half") or not np.isfinite(atr):
        return o
    d = int(o.direction)
    if mode == "half":
        sl = o.meta["line"] - d * 0.5 * abs(o.meta["target"] - o.meta["line"])
    else:
        sl = o.meta["line"] - d * tc["sl_buffer_atr"] * atr
    dist = (o.meta["entry"] - sl) * d
    if not dist > 0:
        return o
    return dataclasses.replace(o, sl_dist=float(dist), meta={**o.meta, "sl_anchor": mode})


def plan_trade(o: Order, tc: dict, zones: np.ndarray, atr: float) -> TradePlan:
    tp, source = _tp_dist(o, zones, atr, tc["zone_buffer_atr"], tc.get("tp_mode", "nearest"), tc.get("tp_skip_atr", 0.0))
    rr = tp / o.sl_dist
    sl_atr = o.sl_dist / atr if np.isfinite(atr) and atr > 0 else float("nan")
    reject = ("no_atr" if not np.isfinite(sl_atr) else "sl_far" if sl_atr > tc["max_sl_atr"]
              else "rr_low" if rr < tc["min_rr"] else None)
    return TradePlan(float(tp), source, float(rr), float(sl_atr), reject)


def hold_delta(tf: str, tc: dict) -> pd.Timedelta:
    """Thời gian giữ lệnh tối đa: `max_hold_days` ngày, không có thì `max_hold_bars` nến khung mẫu hình."""
    if tc.get("max_hold_days"):
        return pd.Timedelta(days=tc["max_hold_days"])
    return pd.Timedelta(minutes=TF_MINUTES[tf] * tc["max_hold_bars"])


def plan_atr(o: Order, tc: dict, book: ZoneBook, atr_of) -> float:
    """ATR dùng cho quy tắc lệnh: `atr_basis` zone = ATR vùng (D1) tại lúc tín hiệu, mặc định ATR khung mẫu hình."""
    return book.at(o.time)[1] if tc.get("atr_basis") == "zone" else atr_of(o)


def to_order(o: Order, plan: TradePlan, tc: dict) -> Order:
    """Lệnh đảo chiều: TP cố định, không gồng, hết hạn theo thời gian giữ, rủi ro × `risk_mult`, nhóm `reversal`."""
    hold = hold_delta(o.meta["tf"], tc)
    mode = tc.get("exit", "tp")
    fixed = mode == "tp"  # trail / partial: để biến thể gồng bỏ TP và dời SL theo cấu trúc
    meta = {**o.meta, "keep_tp": fixed, "no_trail": fixed, "keep_partial": mode == "partial", "no_learning": True,
            "group": GROUP, "tp_source": plan.tp_source, "rr": round(plan.rr, 2),
            **({"trail_tf": tc["trail_tf"]} if tc.get("trail_tf") else {})}  # khung dời SL riêng (vd D1 cho sóng lớn)
    partial = {"tp1_dist": plan.tp_dist, "tp1_fraction": tc.get("partial_fraction", 0.5)} if mode == "partial" else {}
    return dataclasses.replace(o, tp=None, tp_dist=plan.tp_dist, max_hold=hold, risk_scale=o.risk_scale * tc["risk_mult"],
                               meta=meta, reasons=(*o.reasons, f"TP theo {plan.tp_source}, R:R {plan.rr:.2f}"), **partial)


def trade_orders(signals: list[Order], tc: dict, book: ZoneBook, atr_of) -> list[Order]:
    """Lệnh từ các tín hiệu qua được quy tắc lệnh ngắn (SL không quá xa, R:R đủ)."""
    out = []
    for o in signals:
        atr = plan_atr(o, tc, book, atr_of)
        o = with_sl(o, tc, atr)
        plan = plan_trade(o, tc, book.at(o.time)[0], atr)
        if plan.reject is None:
            out.append(to_order(o, plan, tc))
    return out


def atr_lookup(data: MarketData, tfs: list[str], period: int):
    """Hàm ATR của nến tín hiệu (theo khung mẫu hình, nến đã đóng tại thời điểm lệnh)."""
    series = {}
    for tf in tfs:
        df = data.frame(tf)
        series[tf] = (_utc64(df["close_time"]), ind.atr(df, period).to_numpy(float))

    def of(o: Order) -> float:
        times, atr = series[o.meta["tf"]]
        j = int(np.searchsorted(times, _t64(o.time), side="right")) - 1
        return float(atr[j]) if j >= 0 else np.nan
    return of


def reversal_zone(data: MarketData, cfg: dict, code: str, since=None) -> list[Order]:
    """Tín hiệu (bước 1–3); có `trade` thì áp quy tắc lệnh ngắn (bước 4)."""
    book = build_book(data, cfg["zones"])
    signals = reversal_signals(data, cfg, code, since, book)
    if not cfg.get("trade"):
        return signals
    return trade_orders(signals, cfg["trade"], book, atr_lookup(data, cfg["patterns"]["timeframes"],
                                                                cfg["patterns"]["atr"]))


# ---------- trạng thái xu hướng mới ----------

@dataclass(frozen=True)
class Regime:
    start: pd.Timestamp
    end: pd.Timestamp
    direction: int
    invalid: float
    source: str


def _first_after(times: np.ndarray, mask: np.ndarray, t: pd.Timestamp) -> pd.Timestamp | None:
    i = int(np.searchsorted(times, _t64(t), side="right"))
    hit = np.flatnonzero(mask[i:])
    return pd.Timestamp(times[i + hit[0]], tz="UTC") if len(hit) else None


def regimes(signals: list[Order], data: MarketData, trend: pd.DataFrame | None, cfg: dict) -> list[Regime]:
    """Khoảng thời gian xu hướng mới sau mỗi tín hiệu đảo chiều (xem docstring module, bước 5)."""
    out: list[Regime] = []
    sigs = sorted(signals, key=lambda o: o.time)
    frames = {}
    trend_times = _utc64(trend["close_time"]) if trend is not None else None
    for i, o in enumerate(sigs):
        d = int(o.direction)
        invalid = o.meta["entry"] - d * o.sl_dist
        tf = o.meta["tf"]
        if tf not in frames:
            df = data.frame(tf)
            frames[tf] = (_utc64(df["close_time"]), df["close"].to_numpy(float))
        times, close = frames[tf]
        ends = [o.time + pd.Timedelta(days=cfg["max_days"])]
        if i + 1 < len(sigs):
            ends.append(sigs[i + 1].time)
        broken = _first_after(times, (close - invalid) * d >= 0, o.time)
        if broken is not None:
            ends.append(broken)
        if trend is not None:
            aligned = _first_after(trend_times, trend["trend"].to_numpy() == d, o.time)
            if aligned is not None:
                ends.append(aligned)
        end = min(ends)
        if end > o.time:
            out.append(Regime(o.time, end, d, float(invalid), o.key))
    return out


def regime_at(items: list[Regime], t: pd.Timestamp) -> Regime | None:
    for r in reversed(items):
        if r.start <= t < r.end:
            return r
    return None


def apply_regime(orders: list[Order], items: list[Regime]) -> tuple[list[Order], list[Order]]:
    """(lệnh giữ lại, lệnh bị chặn): cùng chiều xu hướng mới → gắn meta `regime` (bỏ qua lọc EMA/vĩ mô);
    ngược chiều → chặn; ngoài mọi khoảng → giữ nguyên."""
    kept, blocked = [], []
    for o in orders:
        r = regime_at(items, o.time)
        if r is None:
            kept.append(o)
        elif int(o.direction) == r.direction:
            kept.append(dataclasses.replace(o, meta={**o.meta, "regime": {"since": str(r.start), "invalid": r.invalid}},
                                            reasons=(*o.reasons, f"xu hướng mới sau đảo chiều (vô hiệu {r.invalid:.2f})")))
        else:
            blocked.append(o)
    return kept, blocked
