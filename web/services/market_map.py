"""Bản đồ thị trường cho trang Tổng quan — tính bằng đúng code bot, trên nến đã đóng:
- xu hướng: EMA50/200 các khung + ADX D1, và các bộ lọc chiều của bot (EMA H4 `trend_filter`, vĩ mô `macro`,
  xu hướng rõ `trend_strength`) → bot đang được vào chiều nào;
- vùng S/R mạnh: như lớp vùng trên chart (`web.bot_overlays.sr`), kèm khoảng cách tới giá;
- điểm vào tiềm năng: mẫu hình đang hình thành (playbook/patterns.pending — nến kế tiếp đóng cửa vượt mức là tín hiệu) và
  trendline ≥ 3 chạm còn hiệu lực (tl_bounce: chạm đường rồi nến đóng cửa bật lại). Mỗi điểm vào kèm đường để vẽ (cạnh /
  trendline + các lần chạm) và từng lý do (đạt / chặn / thông tin); trạng thái = lý do chặn đầu tiên, hoặc ready.
Chỉ để xem: bot vẫn chỉ vào lệnh khi nến thật sự đóng và qua mọi bộ lọc (vùng S/R, số lệnh, tin…)."""
from __future__ import annotations

import json
import threading
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.environment import env_frame
from playbook.macro import macro_series
from playbook.methods_trendline import line_rules, tl_bounce
from playbook.methods_unified import TREND_MODES, trend_frame
from playbook.patterns import Pending, pending
from playbook.runner import file_stamp, load_playbook
from playbook.sr_zones import current_zones, obstacle, zone_frame
from playbook.trend_strength import passes, strength_frame
from playbook.trendlines import build
from web.services.bot_overlays import bar_time, key_zones, line_touches, unix_time
from web.services.freshness import BarClock, StampedCache

B, S = Direction.BUY, Direction.SELL
TREND_TEXT = {1: "Tăng", -1: "Giảm", 0: "Đan xen"}


# ---------- xu hướng ----------
def ema_trend(df: pd.DataFrame, fast: int, slow: int) -> dict:
    """Close và EMA nhanh cùng phía EMA chậm (như bộ lọc EMA của bot)."""
    c = df["close"]
    f, s = float(ind.ema(c, fast).iat[-1]), float(ind.ema(c, slow).iat[-1])
    close = float(c.iat[-1])
    state = 1 if close > s and f > s else -1 if close < s and f < s else 0
    return {"state": state, "text": TREND_TEXT[state], "close": close, "ema_fast": f, "ema_slow": s}


def frames_trend(data: MarketData, tfs: list[str], fast: int, slow: int) -> list[dict]:
    return [{"tf": tf, **ema_trend(data.frame(tf), fast, slow)} for tf in tfs]


def environment(data: MarketData, cfg: dict | None) -> dict:
    row = env_frame(data, cfg).iloc[-1]
    return {"tf": (cfg or {}).get("tf", "D1"), "adx": float(row["adx"]), "state": str(row["state"])}


def direction_gates(data: MarketData, p: dict, macro: pd.DataFrame | None = None) -> list[dict]:
    """Các bộ lọc chiều của phương pháp ở nến đã đóng gần nhất: mỗi cái cho phép chiều nào (+1/−1). `macro` = chuỗi
    trạng thái vĩ mô đã tính sẵn (đắt: quét mẫu hình W1/D1 dài hạn, chỉ đổi khi có nến D1 mới)."""
    gates = []
    tc = p.get("trend_filter")
    if tc:
        row = trend_frame(data, tc).iloc[-1]
        keep = TREND_MODES[tc.get("mode", "with")]
        t, fast_side = int(row["trend"]), int(row["fast_side"])
        view = ema_trend(data.frame(tc["tf"]), tc.get("fast", 50), tc.get("slow", 200))
        gates.append({"key": "trend_filter", "name": f"EMA{tc.get('fast', 50)}/{tc.get('slow', 200)} {tc['tf']}", "state": t,
                      "allow": [d for d in (1, -1) if keep(t, fast_side, d)],
                      "detail": f"giá {view['close']:.2f}, EMA{tc.get('fast', 50)} {view['ema_fast']:.2f}, "
                                f"EMA{tc.get('slow', 200)} {view['ema_slow']:.2f}"})
    mc = p.get("macro")
    if mc:
        series = macro_series(data, mc) if macro is None else macro
        state = int(series["state"].iat[-1]) if len(series) else 0
        since = (f"từ {series['close_time'].iat[-1]:%d/%m/%Y} ({series['tf'].iat[-1]}: {series['pattern'].iat[-1]})"
                 if len(series) else "chưa có cú phá dài hạn")
        blocks = mc.get("mode") == "block_against" and state != 0
        gates.append({"key": "macro", "name": "Vĩ mô (phá mẫu hình W1/D1)", "state": state,
                      "allow": [state] if blocks else [1, -1], "detail": since})
    sc = p.get("trend_strength")
    if sc:
        row = strength_frame(data.frame(sc["tf"]), sc).iloc[-1]
        allow = [d for d in (1, -1) if passes(row, d, sc)]
        detail = f"ADX {row['adx']:.1f} (cần ≥ {sc['adx']['min']})" if sc.get("adx") else ""
        gates.append({"key": "trend_strength", "name": f"Xu hướng rõ {sc['tf']}", "state": 0, "allow": allow,
                      "detail": detail})
    return gates


def allowed(gates: list[dict]) -> list[int]:
    return [d for d in (1, -1) if all(d in g["allow"] for g in gates)]


# ---------- vùng S/R ----------
def zones(data: MarketData, sr: dict, each_side: int, atr_tf: str) -> list[dict]:
    price = float(data.frame(data.base)["close"].iat[-1])
    atr = float(ind.atr(data.frame(atr_tf), 14).iat[-1])
    out = []
    for z in key_zones(data, sr, each_side, 0):
        gap = z["low"] - price if z["role"] == "resistance" else price - z["high"] if z["role"] == "support" else 0.0
        out.append({"tf": z["tf"], "low": z["low"], "high": z["high"], "role": z["role"], "touches": len(z["touches"]),
                    "distance": gap, "distance_atr": gap / atr if atr > 0 else None})
    return sorted(out, key=lambda z: -z["high"])  # trên xuống dưới như thang giá


# ---------- điểm vào tiềm năng ----------
SHAPE_TEXT = {"channel": "kênh", "triangle": "tam giác", "broadening": "loe", "wedge": "nêm"}
EDGE_LABEL = {-1: "Cạnh trên", 1: "Cạnh dưới"}  # side: +1 nối đáy, −1 nối đỉnh (như line_touches)


@dataclass(frozen=True)
class EntryContext:
    """Dữ liệu chung khi xét điểm vào: bộ lọc chiều, kinh nghiệm (lớp học), vùng S/R cản của bot (mảng N×2 hoặc None
    khi phương pháp không lọc S/R), số nến kéo dài khi vẽ đường."""
    gates: list[dict]
    experience: dict
    learning: dict | None
    sr_zones: np.ndarray | None
    room: dict | None
    extend: int


def reason(ok: bool | None, text: str, block: str | None = None) -> dict:
    """Một dòng lý do: ok True = đạt, False = chặn (`block` = mã lý do bot bỏ), None = thông tin."""
    return {"ok": ok, "text": text, "block": block}


def _drawn(df: pd.DataFrame, tf: str, line, side: int, swing: int, tol: float, extend: int, label: str,
           broken: bool) -> dict:
    """Đường để vẽ khi bấm điểm vào: hai điểm neo, kéo tới sau nến kế tiếp `extend` nến, đánh dấu các lần chạm."""
    t = df["time"]
    return {"label": label, "side": side, "broken": broken,
            "points": [[unix_time(t.iat[line.i1]), float(line.p1)], [unix_time(t.iat[line.i2]), float(line.p2)]],
            "extend_to": bar_time(df, tf, len(df) + extend), "marks": line_touches(df, line, side, swing, tol)}


def sr_zones(data: MarketData, sr: dict) -> np.ndarray:
    """Vùng S/R cứng của bot ở nến cuối (cùng quy tắc `build_book`), gộp mọi khung: mảng N×2 (thấp, cao)."""
    rows = [(lo, hi) for tf, tc in sr["timeframes"].items()
            for lo, hi, _ in current_zones(zone_frame(data, tf), tc["swing"], tc["lookback"], tc.get("max_age"),
                                           sr["tol_atr"], sr["min_touches"], sr["atr"])]
    return np.array(rows, float).reshape(-1, 2)


def gate_reasons(d: int, gates: list[dict]) -> list[dict]:
    name = Direction(d).name
    return [reason(d in g["allow"], f"{g['name']}: {'cho' if d in g['allow'] else 'chặn'} {name}"
                    + (f" — {g['detail']}" if g["detail"] else ""), None if d in g["allow"] else "against_filter")
            for g in gates]


def room_reason(d: int, entry: float, risk: float | None, ctx: EntryContext) -> dict | None:
    """Khoảng trống tới vùng S/R cản phía trước (`sr.room` của bot, như `apply_sr`); `risk` None = loại lệnh bot không lọc
    theo vùng (bật trendline: lệnh không có giá vào dự kiến) → chỉ thông tin."""
    if ctx.sr_zones is None:
        return None
    gap = obstacle(ctx.sr_zones, d, entry)
    if gap is None:
        return reason(True if risk is not None else None, "Không có vùng S/R cứng nào cản phía trước")
    where = "Giá vào nằm trong vùng S/R cứng" if gap == 0 else f"Vùng S/R cản gần nhất phía trước cách {gap:.2f}"
    if risk is None or not ctx.room or risk <= 0:
        return reason(None, f"{where} (chỉ tham khảo: loại lệnh này bot không lọc theo vùng)")
    ok = gap >= ctx.room["min_r"] * risk
    return reason(ok, f"{where} ({gap / risk:.1f}R, cần ≥ {ctx.room['min_r']}R)", None if ok else "sr_room")


def learning_reason(key: str, ctx: EntryContext) -> dict | None:
    lc = ctx.learning
    if not lc:
        return None
    n, e = ctx.experience.get(key, (0, 0.0))
    ok = n >= lc["min_trades"] and e > lc["min_expectancy"]
    return reason(ok, f"Lớp học {key}: {n} lệnh nháp, trung bình {lc['window']} lệnh gần nhất {e:+.2f}R "
                       f"(cần ≥ {lc['min_trades']} lệnh và > {lc['min_expectancy']:+g}R)", None if ok else "learning")


def pattern_reasons(x: Pending, tf: str, pc: dict, risk: float, too_far: bool) -> list[dict]:
    """Lý do của một mẫu hình đang chờ phá: mẫu hình, điều kiện vào, SL, mục tiêu đo."""
    d, a = int(x.direction), x.atr
    if x.shape == "neckline":
        what = f"Neckline {tf} nối {'đỉnh' if d > 0 else 'đáy'} {x.edges[0].touches} chạm, dài {x.span} nến"
    else:
        upper, lower = x.edges
        what = (f"Mẫu hình {SHAPE_TEXT.get(x.shape, x.shape)} {tf}: {x.span} nến, cao {x.height:.2f} "
                f"({x.height / a:.1f} ATR), cạnh trên {upper.touches} chạm, cạnh dưới {lower.touches} chạm")
    out = [reason(None, f"{what} · ATR {tf} = {a:.2f}")]
    move = abs(x.target - x.line)
    if x.kind == "flag":
        out.append(reason(None, f"Cán cờ {'tăng' if d > 0 else 'giảm'} {move:.2f} ({move / a:.1f} ATR) ≥ chiều cao mẫu "
                                 f"hình → cờ, đánh theo chiều cán"))
    confirm = ", nến sau cũng đóng ngoài cạnh" if pc.get("confirm_closes", 1) > 1 else ""
    out.append(reason(None, f"Vào khi nến {tf} đóng cửa {'trên' if d > 0 else 'dưới'} {x.trigger:.2f} "
                             f"(cạnh {x.line:.2f} {'+' if d > 0 else '−'} {pc['break_atr']} ATR){confirm}"))
    anchor = (f"ngoài {'đáy thấp' if d > 0 else 'đỉnh cao'} nhất mô hình {x.extreme:.2f} thêm "
              f"{pc.get('sl_extreme_atr', 0.2)} ATR" if x.extreme is not None
              else f"lùi vào trong cạnh {pc['sl_break_atr']} ATR")
    limit = pc.get("max_sl_atr")
    out.append(reason(not too_far if limit else None,
                       f"SL {x.sl:.2f}: {anchor} → rủi ro {risk:.2f} ({risk / a:.1f} ATR"
                       + (f", tối đa {limit}" if limit else "") + ")", "sl_too_far" if too_far else None))
    basis = "cán cờ" if x.kind == "flag" else "khoảng đầu tới neckline" if x.shape == "neckline" else "chiều cao mẫu hình"
    if risk > 0:
        out.append(reason(None, f"Mục tiêu đo {x.target:.2f} = cạnh {'+' if d > 0 else '−'} {basis} "
                                 f"({(x.target - x.trigger) * d / risk:.1f}R)"))
    return out


def pattern_entries(data: MarketData, p: dict, ctx: EntryContext) -> list[dict]:
    pc = p["patterns"]
    kinds = set(pc["kinds"])
    out = []
    for tf in pc["timeframes"]:
        df, swing = data.frame(tf), pc["swing"][tf]
        seen: set[tuple] = set()
        for x in pending(df, pc, swing):
            key = (x.direction, round(x.trigger, 1))
            if x.kind not in kinds or key in seen:
                continue  # loại bot không đánh / trùng mức (nhiều cách chọn cạnh)
            seen.add(key)
            d = int(x.direction)
            risk = (x.trigger - x.sl) * d
            reward = (x.target - x.trigger) * d
            too_far = bool(pc.get("max_sl_atr")) and risk > pc["max_sl_atr"] * x.atr
            sides = (-1, 1) if len(x.edges) == 2 else (-d,)  # phá lên = cạnh nối đỉnh (−1)
            lines = [_drawn(df, tf, e, s, swing, pc["zone_atr"] * x.atr, ctx.extend,
                            EDGE_LABEL[s] if len(x.edges) == 2 else "Neckline", s == -d)
                     for e, s in zip(x.edges, sides)]
            reasons = [*pattern_reasons(x, tf, pc, risk, too_far), *gate_reasons(d, ctx.gates),
                       room_reason(d, x.trigger, risk, ctx), learning_reason(f"{x.kind}@{tf}", ctx)]
            out.append({"source": "pattern", "tf": tf, "kind": x.kind, "direction": x.direction.name, "level": x.trigger,
                        "line": x.line, "sl": x.sl, "target": x.target if reward > 0 else None, "atr": x.atr,
                        "rr": reward / risk if risk > 0 and reward > 0 else None,
                        "condition": f"Nến {tf} đóng cửa {'trên' if d > 0 else 'dưới'} {x.trigger:.2f}"
                                     + (" (2 nến liên tiếp)" if pc.get("confirm_closes", 1) > 1 else ""),
                        "lines": lines, "reasons": [r for r in reasons if r]})
    return out


def trendline_reasons(line, d: Direction, tf: str, tb: dict, level: float, sl: float, atr: float,
                      used: int) -> list[dict]:
    out = [reason(None, f"Trendline {tf} {'nối đáy' if d == B else 'nối đỉnh'} {line.touches} chạm, "
                         f"dốc {line.slope:+.2f}/nến · ATR {tf} = {atr:.2f}")]
    body = f", thân ≥ {tb['min_body_atr']} ATR" if tb.get("min_body_atr") else ""
    out.append(reason(None, f"Vào khi giá chạm đường (cách ≤ {tb['touch_atr']} ATR, ~{level:.2f}) rồi nến {tf} "
                             f"{'tăng' if d == B else 'giảm'} đóng cửa {'trên' if d == B else 'dưới'} đường{body}"))
    out.append(reason(None, f"SL ~{sl:.2f}: {'dưới đáy' if d == B else 'trên đỉnh'} nến bật (hoặc đường) thêm "
                             f"{tb['sl_buffer_atr']} ATR"))
    full = used >= tb["max_entries_per_line"]
    out.append(reason(not full, f"Đường đã cho {used}/{tb['max_entries_per_line']} lệnh", "line_used" if full else None))
    return out


def trendline_entries(data: MarketData, p: dict, ctx: EntryContext) -> list[dict]:
    """Trendline ≥ `min_touches` chạm còn hiệu lực ở mỗi khung của `tl_bounce`; đường đã cho lệnh đủ
    `max_entries_per_line` lần thì bot không vào lại."""
    tb = p["tl_bounce"]
    out = []
    for tf in tb["timeframes"]:
        df = data.frame(tf)
        cfg = {**tb, "line_tf": tf, "tf": tf, "code": p.get("code", "")}
        series = build(df, tb["swing"], line_rules(cfg), tb["break_atr"], tb["atr"])
        if not series.active:
            continue
        atr = float(ind.atr(df, tb["atr"]).iat[-1])
        taken = [o for o in tl_bounce(data, cfg).orders if o.meta.get("edges")]
        t = df["time"]
        for d in (B, S):
            line = series.active.get(d)
            if line is None or not np.isfinite(series.value[d][-1]):
                continue
            if tb.get("require_channel") and not np.isfinite(series.channel[d][-1]):
                continue
            if tb.get("exclude_channel") and np.isfinite(series.channel[d][-1]):
                continue
            level = float(series.value[d][-1] + series.slope[d][-1])  # giá trị đường ở nến kế tiếp
            sl = level - int(d) * tb["sl_buffer_atr"] * atr
            anchors = (str(t.iat[line.i1]), str(t.iat[line.i2]))
            used = sum(o.direction == d and (o.meta["edges"][0][0], o.meta["edges"][0][2]) == anchors for o in taken)
            side = 1 if d == B else -1
            reasons = [*trendline_reasons(line, d, tf, tb, level, sl, atr, used), *gate_reasons(int(d), ctx.gates),
                       room_reason(int(d), level, None, ctx), learning_reason(f"tl_bounce@{tf}", ctx)]
            out.append({"source": "trendline", "tf": tf, "kind": "tl_bounce", "direction": d.name, "level": level,
                        "line": level, "sl": sl, "target": None, "atr": atr, "rr": None,
                        "condition": f"Giá chạm ~{level:.2f} rồi nến {tf} đóng cửa bật {'lên' if d == B else 'xuống'}",
                        "lines": [_drawn(df, tf, line, side, tb["swing"], tb["touch_tol_atr"] * atr, ctx.extend,
                                         "Trendline", False)],
                        "reasons": [r for r in reasons if r]})
    return out


def entry_status(entry: dict) -> str:
    """ready (bot sẽ vào nếu qua các kiểm tra lúc nến đóng) hoặc mã của lý do chặn đầu tiên."""
    return next((r["block"] for r in entry["reasons"] if r["ok"] is False and r["block"]), "ready")


def entries(data: MarketData, p: dict, ctx: EntryContext, limit: int) -> list[dict]:
    triggers = p.get("triggers") or ()
    found = (pattern_entries(data, p, ctx) if "patterns" in triggers else []) + \
        (trendline_entries(data, p, ctx) if "tl_bounce" in triggers else [])
    price = float(data.frame(data.base)["close"].iat[-1])
    rows = []
    for e in found:
        gap = abs(e["level"] - price)
        rows.append({**e, "id": f"{e['kind']}@{e['tf']}:{e['direction']}", "status": entry_status(e), "distance": gap,
                     "distance_atr": gap / e["atr"] if e["atr"] > 0 else None})
    rows.sort(key=lambda r: (r["status"] != "ready", r["distance_atr"] if r["distance_atr"] is not None else 1e9))
    return rows[:limit]


def entry_notes(bc: dict, p: dict, variant: dict) -> list[str]:
    """Các quy tắc chung của bot áp cho mọi điểm vào (hiện ở cuối thẻ mô tả)."""
    trail = variant.get("trail")
    notes = ["Không đặt TP: dời SL theo đỉnh/đáy swing khung mẫu hình "
             f"({trail['swing']} nến, đệm {trail['buffer_atr']} ATR); mục tiêu đo chỉ để tham khảo"
             if not variant.get("take_profit", True) and trail else "Chốt lời tại mục tiêu của tín hiệu"]
    checks = [f"tối đa {p.get('max_positions', 1)} lệnh mở"]
    ng = bc.get("news_guard") or {}
    if ng.get("enabled"):
        checks.append(f"tin USD mạnh (−{ng['before_minutes']}/+{ng['after_minutes']} phút)")
        if ng.get("max_spread_points") is not None:
            checks.append(f"spread ≤ {ng['max_spread_points']} point")
    return [*notes, "Khi nến đóng bot còn kiểm tra: " + ", ".join(checks)]


# ---------- dịch vụ ----------
@dataclass(frozen=True)
class Snapshot:
    """Thị trường + phương pháp của một bot ở nến đã đóng gần nhất (dùng chung cho bản đồ và phương án từ nét vẽ)."""
    bc: dict                        # bot_common + bots.<bot>
    pb: dict                        # playbook
    p: dict                         # phương pháp của bot
    data: MarketData
    gates: list[dict]               # bộ lọc chiều (direction_gates)
    sr_zones: np.ndarray | None     # vùng S/R cứng của bot (None = phương pháp không lọc S/R)


class MarketMap:
    """Bản đồ thị trường theo bot, chỉ tính lại khi có nến M15 mới đóng, playbook.yaml hoặc kinh nghiệm (lớp học)
    đổi; `market(days, now)` dựng dữ liệu như bot."""

    def __init__(self, cfg: dict, root, market: Callable[[int, pd.Timestamp], MarketData | None],
                 clock: BarClock) -> None:
        self._cfg, self._root, self._market, self._clock = cfg, root, market, clock
        self._mc = cfg["web"]["market_map"]
        self._lock = threading.RLock()
        self._maps, self._snaps = StampedCache(), StampedCache()
        self._macro: dict[str, tuple[pd.Timestamp, pd.DataFrame]] = {}

    def _macro_series(self, bot: str, data: MarketData, p: dict) -> pd.DataFrame | None:
        """Chuỗi vĩ mô của bot, tính lại khi có nến D1 mới."""
        if not p.get("macro"):
            return None
        last = data.frame("D1")["close_time"].iat[-1]
        hit = self._macro.get(bot)
        if hit is None or hit[0] != last:
            hit = (last, macro_series(data, p["macro"]))
            self._macro[bot] = hit
        return hit[1]

    def snapshot(self, bot: str) -> Snapshot | None:
        """Dữ liệu + bộ lọc chiều của bot ở nến đã đóng gần nhất; None = không lấy được nến."""
        bc = {**self._cfg["bot_common"], **self._cfg["bots"][bot]}
        with self._lock:
            return self._snaps.get(bot, self._stamp(bc), lambda: self._take_snapshot(bot, bc))

    def _stamp(self, bc: dict) -> tuple:
        return self._clock.stamp(), file_stamp(self._root / bc["playbook"])

    def _take_snapshot(self, bot: str, bc: dict) -> Snapshot | None:
        pb = load_playbook(self._root / bc["playbook"])
        p = {**pb["common"], **pb["methods"][bc["method"]], "code": bc["method"]}
        data = self._market(bc["signal_days"], self._clock.now())
        if data is None:
            return None
        return Snapshot(bc, pb, p, data, direction_gates(data, p, self._macro_series(bot, data, p)),
                        sr_zones(data, p["sr"]) if p.get("sr") else None)

    def build(self, bot: str, experience: dict) -> dict:
        with self._lock:
            snap = self.snapshot(bot)
            if snap is None:
                return {"bot": bot, "error": "Không lấy được nến (MT5/cache)"}
            # snapshot giữ nguyên đối tượng tới khi có nến / playbook mới → dùng chính nó làm dấu
            stamp = (id(snap), self._stamp(snap.bc), json.dumps(experience, sort_keys=True))
            return self._maps.get(bot, stamp, lambda: self._payload(bot, snap, experience))

    def _payload(self, bot: str, snap: Snapshot, experience: dict) -> dict:
        bc, p, data, gates = snap.bc, snap.p, snap.data, snap.gates
        mc, oc = self._mc, self._cfg["web"]["bot_overlays"]
        sr = oc.get("sr") or p.get("sr")
        ctx = EntryContext(gates, experience, p.get("learning"), snap.sr_zones, (p.get("sr") or {}).get("room"),
                           mc["edge_extend_bars"])
        base = data.frame(data.base)
        return {
            "bot": bot, "method": bc["method"], "price": float(base["close"].iat[-1]),
            "time": base["close_time"].iat[-1].isoformat(),
            "trend": {"frames": frames_trend(data, mc["trend_tfs"], *mc["ema"]),
                      "environment": environment(data, p.get("environment")),
                      "gates": gates, "allowed": [Direction(d).name for d in allowed(gates)]},
            "zones": zones(data, sr, mc["zones_each_side"], mc["zone_atr_tf"]) if sr else [],
            "entries": entries(data, p, ctx, mc["entries_limit"]),
            "notes": entry_notes(bc, p, snap.pb["variants"][bc["variant"]]),
        }
