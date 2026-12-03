"""Lý do vào lệnh cụ thể của một tín hiệu đảo chiều (trang "Đảo chiều"): mỗi điều kiện của docs/methods/REVERSAL.md kèm
bằng chứng có số liệu (điểm mẫu hình, các lần chạm tạo vùng S/R, đáy/đỉnh swing bị CHoCH phá, cách đặt Vào/SL/TP) và
hình học để vẽ lên chart. Chỉ dùng nến đã đóng trước thời điểm tín hiệu, giống code bot. Thời gian = Unix giây UTC."""
from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

from playbook import indicators as ind
from playbook.common import MarketData
from playbook.sr_zones import zone_frame

KIND_TEXT = {"double_top": "Hai đỉnh", "double_bottom": "Hai đáy", "head_shoulders": "Vai-đầu-vai",
             "inv_head_shoulders": "Vai-đầu-vai ngược", "wedge_break": "Phá nêm", "squeeze_break": "Phá vùng sau nén",
             "tl_wave": "Phá trendline sóng", "range_break": "Phá vùng đi ngang"}
SQUEEZE = "squeeze_break"
RANGE = "range_break"


def _ts(t) -> int:
    return int(pd.Timestamp(t).timestamp())


LOCAL_TZ = datetime.now().astimezone().tzinfo  # web chạy trên máy người dùng → giờ hiển thị giống trình duyệt


def _when(sec: int) -> str:
    return pd.Timestamp(sec, unit="s", tz="UTC").tz_convert(LOCAL_TZ).strftime("%d/%m/%y %H:%M")


def _day(sec: int) -> str:
    return pd.Timestamp(sec, unit="s", tz="UTC").tz_convert(LOCAL_TZ).strftime("%d/%m/%y")


def _last_closed(df: pd.DataFrame, t: pd.Timestamp) -> int:
    """Vị trí nến cuối đã đóng ≤ t."""
    return int(df["close_time"].searchsorted(t, side="right")) - 1


def _at(df: pd.DataFrame, sec: int) -> int:
    return int(df["time"].searchsorted(pd.Timestamp(sec, unit="s", tz="UTC")))


# ---------- mẫu hình ----------

def pattern_points(frame: pd.DataFrame, item: dict, swing: int) -> list[dict]:
    """Các điểm chính của mẫu hình theo thứ tự thời gian (đỉnh/đáy, vai/đầu, đáy giữa) + nến phá."""
    up = item["direction"] == "SELL"   # mẫu hình đỉnh (SELL) / đáy (BUY)
    top, bottom = ("high", "low") if up else ("low", "high")
    peak, trough = ("Đỉnh", "Đáy") if up else ("Đáy", "Đỉnh")
    pick_top = np.argmax if up else np.argmin
    pick_bottom = np.argmin if up else np.argmax
    kind, edges = item["kind"], item["edges"]
    brk = _at(frame, item["breakout_time"])
    pts = []
    if kind in ("double_top", "double_bottom") and edges:
        a, b = _at(frame, edges[0][0]), _at(frame, edges[0][2])
        mid = a + 1 + int(pick_bottom(frame[bottom].iloc[a + 1:b].to_numpy())) if b > a + 1 else a
        pts = [(a, frame[top].iat[a], f"{peak} 1"), (mid, frame[bottom].iat[mid], f"{trough} giữa"),
               (b, frame[top].iat[b], f"{peak} 2")]
    elif kind == "tl_wave" and edges:
        pts = [(_at(frame, edges[0][0]), edges[0][1], f"{trough} neo"), (_at(frame, edges[0][2]), edges[0][3], f"{trough} hồi")]
    elif kind == SQUEEZE and item.get("squeeze"):
        t1, p1, t2, p2 = item["squeeze"]["line"]
        pts = [(_at(frame, t1), p1, f"{peak} 1"), (_at(frame, t2), p2, f"{peak} 2")]  # BUY: các đáy của trendline
    elif kind in ("head_shoulders", "inv_head_shoulders") and edges:
        t1, t2 = _at(frame, edges[0][0]), _at(frame, edges[0][2])
        highs, lows = ind.fractal_swings(frame, swing, swing)
        tops = np.flatnonzero(highs if up else lows)
        left = tops[tops < t1]
        ls = int(left[-1]) if len(left) else max(0, t1 - 1)
        hd = t1 + int(pick_top(frame[top].iloc[t1:t2 + 1].to_numpy()))
        rs = t2 + int(pick_top(frame[top].iloc[t2:brk].to_numpy())) if brk > t2 else t2
        pts = [(ls, frame[top].iat[ls], "Vai trái"), (t1, frame[bottom].iat[t1], "Neck 1"),
               (hd, frame[top].iat[hd], "Đầu"), (t2, frame[bottom].iat[t2], "Neck 2"),
               (rs, frame[top].iat[rs], "Vai phải")]
    out = [{"t": _ts(frame["time"].iat[i]), "p": float(p), "text": text, "below": (text.startswith("Đáy") or
            (text.startswith("Neck") and up) or (not up and text in ("Vai trái", "Đầu", "Vai phải")))}
           for i, p, text in pts]
    out.append({"t": item["breakout_time"], "p": float(item["entry"]), "text": "Phá", "below": not up})
    return out


def _squeeze_text(sq: dict, buy: bool) -> str:
    t1, p1, t2, p2 = sq["line"]
    return (f"{'đáy cao dần' if buy else 'đỉnh thấp dần'}: trendline {'tăng' if buy else 'giảm'} {sq['touches']} chạm "
            f"từ {p1:.2f} ({_when(t1)}) tới {p2:.2f} ({_when(t2)})")


def _pattern_check(item: dict, points: list[dict]) -> dict:
    atr, up = item["atr"], item["direction"] == "SELL"
    if item["kind"] == SQUEEZE:
        buy = not up
        by = abs(item["entry"] - item["line"])
        text = (f"Phá vùng sau nén {item['tf']} (ATR {atr:.2f}): {_squeeze_text(item['squeeze'], buy)} ép vào vùng. "
                f"Nến đóng lúc {_when(item['time'])} ở {item['entry']:.2f}, {'trên mép trên' if buy else 'dưới mép dưới'} "
                f"vùng {item['line']:.2f} {by:.2f} ({by / atr:.1f} ATR).")
        warn = [f"phá yếu: chỉ {by / atr:.1f} ATR qua vùng"] if by < 0.5 * atr else []
        return {"key": "pattern", "title": "Nén rồi phá vùng", "ok": True, "text": text, "warn": warn}
    if item["kind"] == RANGE and item.get("zone"):
        buy, zone = not up, item["zone"]
        far = zone[1] if buy else zone[0]
        by = abs(item["entry"] - far)
        box = abs(far - item["extreme"])
        detail = item["reasons"][1] if len(item["reasons"]) > 1 else ""
        text = (f"Phá vùng đi ngang {item['tf']} (ATR {atr:.2f}): {detail}. Hộp đi ngang từ {item['extreme']:.2f} tới "
                f"vùng, cao {box:.2f} ({box / atr:.1f} ATR). Nến đóng lúc {_when(item['time'])} ở {item['entry']:.2f}, "
                f"{'trên mép trên' if buy else 'dưới mép dưới'} vùng {far:.2f} {by:.2f} ({by / atr:.1f} ATR).")
        warn = [f"phá yếu: chỉ {by / atr:.1f} ATR qua vùng"] if by < 0.5 * atr else []
        return {"key": "pattern", "title": "Đi ngang rồi phá vùng", "ok": True, "text": text, "warn": warn}
    side = "dưới" if up else "trên"
    by = abs(item["entry"] - item["line"])
    named = {p["text"]: p for p in points}
    if item["kind"] in ("double_top", "double_bottom") and len(points) >= 3:
        a, b = points[0], points[2]
        head = (f"{a['text']} {a['p']:.2f} ({_when(a['t'])}), {b['text']} {b['p']:.2f} ({_when(b['t'])}), "
                f"chênh {abs(a['p'] - b['p']):.2f} ({abs(a['p'] - b['p']) / atr:.1f} ATR)")
    elif "Đầu" in named:
        head = (f"vai trái {named['Vai trái']['p']:.2f}, đầu {named['Đầu']['p']:.2f} ({_when(named['Đầu']['t'])}), "
                f"vai phải {named['Vai phải']['p']:.2f}")
    else:
        head = " / ".join(f"cạnh {e[1]:.2f}→{e[3]:.2f}" for e in item["edges"])
    height = abs(item["target"] - item["line"])
    line = "cạnh bị phá" if item["kind"] == "wedge_break" else "neckline"
    text = (f"{KIND_TEXT.get(item['kind'], item['kind'])} {item['tf']} (ATR {item['tf']} = {atr:.2f}): {head}. "
            f"{line.capitalize()} {item['line']:.2f}, cao {height:.2f} ({height / atr:.1f} ATR). Nến {item['tf']} đóng "
            f"lúc {_when(item['time'])} ở {item['entry']:.2f}, {side} {line} {by:.2f} ({by / atr:.1f} ATR).")
    warn = [f"phá yếu: chỉ {by / atr:.1f} ATR qua {line}"] if by < 0.5 * atr else []
    return {"key": "pattern", "title": "Mẫu hình đảo chiều", "ok": True, "text": text, "warn": warn}


# ---------- vùng S/R ----------

def zone_touches(data: MarketData, cfg: dict, zone: list[float], t: pd.Timestamp) -> list[dict]:
    """Các đỉnh/đáy swing (đã xác nhận trước t, trong `lookback`) tạo nên vùng, theo từng khung của `cfg["timeframes"]`."""
    lo, hi = zone
    eps = 1e-6
    out = []
    for tf, tc in cfg["timeframes"].items():
        df = zone_frame(data, tf)
        k = _last_closed(df, t)
        if k < 0:
            continue
        highs, lows = ind.fractal_swings(df, tc["swing"], tc["swing"])
        for s in np.flatnonzero(highs | lows):
            if s < k - tc["lookback"] or s + tc["swing"] > k:
                continue
            for flag, col, kind in ((highs[s], "high", "đỉnh"), (lows[s], "low", "đáy")):
                price = float(df[col].iat[s])
                if flag and lo - eps <= price <= hi + eps:
                    out.append({"tf": tf, "t": _ts(df["time"].iat[s]), "p": price, "kind": kind})
    return sorted(out, key=lambda x: x["t"])


def tp_zone(zones: np.ndarray, d: int, entry: float, min_gap: float = 0.0) -> list[float] | None:
    """Vùng cản gần nhất phía trước giá vào, bỏ vùng cách < `min_gap` (cùng quy tắc sr_zones.obstacle)."""
    if not len(zones):
        return None
    low, high = zones[:, 0], zones[:, 1]
    gaps = np.maximum((low - entry) if d > 0 else (entry - high), 0.0)
    ahead = (high > entry if d > 0 else low < entry) & (gaps >= min_gap)
    if not ahead.any():
        return None
    i = np.flatnonzero(ahead)[int(np.argmin(gaps[ahead]))]
    return [float(low[i]), float(high[i])]


def _zone_check(item: dict, touches: list[dict], near_atr: float, zone_atr: float) -> dict:
    zone, up, atr = item["zone"], item["direction"] == "SELL", zone_atr
    if zone and item["kind"] in (SQUEEZE, RANGE):
        role = "hỗ trợ" if up else "kháng cự"
        tfs = "/".join(sorted({x["tf"] for x in touches})) or "W1/D1"
        listing = ", ".join(f"{x['kind']} {x['tf']} {x['p']:.2f} ({_day(x['t'])})" for x in touches[-6:])
        text = (f"Vùng {role} {tfs} {zone[0]:.2f}–{zone[1]:.2f}: {len(touches)} lần chạm trước đó ({listing}); giá bị ép "
                f"vào vùng rồi đóng cửa xuyên qua → vùng đổi vai thành {'kháng cự' if up else 'hỗ trợ'}.")
        warn = [f"vùng yếu: chỉ {len(touches)} lần chạm"] if len(touches) <= 2 else []
        return {"key": "zone", "title": "Vùng S/R bị phá", "ok": True, "text": text, "warn": warn}
    if not zone:
        return {"key": "zone", "title": "Vùng S/R mạnh", "ok": False, "text": "Cực trị mô hình không nằm ở vùng S/R W1/D1."}
    role = "kháng cự" if up else "hỗ trợ"
    tfs = "/".join(sorted({x["tf"] for x in touches})) or "W1/D1"
    listing = ", ".join(f"{x['kind']} {x['tf']} {x['p']:.2f} ({_day(x['t'])})" for x in touches[-6:])
    edge = zone[1] if up else zone[0]
    beyond = (item["extreme"] - edge) * (1 if up else -1)
    who = "Đỉnh" if up else "Đáy"
    pos = (f"vượt {'lên trên' if up else 'xuống dưới'} mép vùng {beyond:.2f} ({beyond / atr:.2f} ATR vùng)" if beyond > 0
           else "nằm trong vùng")
    text = (f"Vùng {role} {tfs} {zone[0]:.2f}–{zone[1]:.2f} (ATR vùng = {atr:.2f}): {len(touches)} lần chạm trước đó "
            f"({listing}). {who} mô hình {item['extreme']:.2f} {pos}; quy tắc cho phép ±{near_atr:g} ATR vùng.")
    warn = []
    if len(touches) <= 2:
        warn.append(f"vùng yếu: chỉ {len(touches)} lần chạm")
    if beyond > 0.25 * atr:
        warn.append(f"{who.lower()} mô hình nằm ngoài vùng {beyond:.2f} — giá đã vượt vùng chứ không bị từ chối ngay tại vùng")
    return {"key": "zone", "title": "Vùng S/R mạnh", "ok": True, "text": text, "warn": warn}


# ---------- CHoCH ----------

def choch_detail(data: MarketData, cfg: dict, tf: str, choch_time: int, d: int) -> dict:
    """Đáy (SELL) / đỉnh (BUY) swing gần nhất đã xác nhận trước nến CHoCH và giá đóng của nến CHoCH so với mức đó."""
    df = zone_frame(data, tf)
    swing = cfg["timeframes"][tf]["swing"]
    j = _last_closed(df, pd.Timestamp(choch_time, unit="s", tz="UTC"))
    highs, lows = ind.fractal_swings(df, swing, swing)
    pivots = np.flatnonzero(lows if d < 0 else highs)
    known = pivots[pivots + swing < j]
    close = float(df["close"].iat[j])
    out = {"tf": tf, "time": _ts(df["close_time"].iat[j]), "bar_time": _ts(df["time"].iat[j]), "close": close,
           "level": None, "swing_time": None, "broke": False}
    if len(known):
        s = int(known[-1])
        level = float(df["low" if d < 0 else "high"].iat[s])
        out.update(level=level, swing_time=_ts(df["time"].iat[s]), broke=(close - level) * d > 0)
    return out


def _choch_check(item: dict, details: list[dict]) -> dict:
    up = item["direction"] == "SELL"
    if item["kind"] == SQUEEZE:
        return {"key": "choch", "title": "CHoCH khung lớn", "ok": True, "warn": [],
                "text": "Không yêu cầu: lệnh đi theo hướng nén (phá vùng), không phải đảo chiều."}
    new, old = ("giảm", "tăng") if up else ("tăng", "giảm")
    parts = []
    for c in details:
        if c["level"] is not None and c["broke"]:
            parts.append(f"{c['tf']}: nến {_when(c['bar_time'])} đóng {c['close']:.2f} {'dưới đáy' if up else 'trên đỉnh'} "
                         f"swing {c['level']:.2f} ({_day(c['swing_time'])})")
        else:
            parts.append(f"{c['tf']}: cấu trúc swing đổi sang {new} lúc {_when(c['bar_time'])}")
    text = f"Cấu trúc khung lớn đổi từ {old} sang {new} — " + "; ".join(parts) + "." if parts else "Không có CHoCH H4/D1."
    return {"key": "choch", "title": "CHoCH khung lớn", "ok": bool(parts), "text": text, "warn": []}


# ---------- Vào / SL / TP ----------

def _plan_check(item: dict, tp_box: list[float] | None, tc: dict) -> dict:
    up, atr = item["direction"] == "SELL", item["atr"]
    sl_pad = abs(item["sl"] - item["extreme"])
    basis = "ATR D1" if tc.get("atr_basis") == "zone" else "ATR"
    who = ("đỉnh cao nhất từ đỉnh swing cuối của trendline nén" if up else "đáy thấp nhất từ đáy swing cuối của trendline nén")         if item["kind"] == SQUEEZE else ("đỉnh mô hình" if up else "đáy mô hình")
    move = "mép vùng bị phá + chiều cao nén" if item["kind"] == SQUEEZE else f"neckline {'−' if up else '+'} chiều cao mô hình"
    if item["tp_source"] == "vùng S/R" and tp_box:
        tp = f"mép vùng {'hỗ trợ' if up else 'kháng cự'} {tp_box[0]:.2f}–{tp_box[1]:.2f} lùi {tc['zone_buffer_atr']:g} {basis}"
    else:
        tp = move + (
            f" (vùng cản gần nhất {tp_box[0]:.2f}–{tp_box[1]:.2f} xa hơn)" if tp_box else " (không có vùng cản phía trước)")
    verdict = {"sl_far": f"SL {item['sl_atr']:.1f} {basis} > {tc['max_sl_atr']:g} {basis} → bot bỏ",
               "rr_low": f"dưới {tc['min_rr']:g} → bot bỏ",
               "no_atr": "thiếu ATR → bot bỏ",
               "squeeze": "bị chặn vì nén vào vùng (xem trên)",
               "wedge_weak": "bỏ vì nêm không chuẩn (xem trên)"}.get(item["status"], "đạt → bot vào lệnh")
    if item.get("sl_anchor") == "broken":
        pad = abs(item["sl"] - item["line"])
        sl_text = (f"SL {item['sl']:.2f} = mức S/R vừa phá {item['line']:.2f} {'+' if up else '−'} {pad:.2f} "
                   f"({item['sl_atr']:.1f} {basis} từ giá vào)")
    else:
        sl_text = (f"SL {item['sl']:.2f} = {who} {item['extreme']:.2f} {'+' if up else '−'} {sl_pad:.2f} "
                   f"({item['sl_atr']:.1f} {basis} từ giá vào)")
    text = (f"Vào {item['entry']:.2f} = giá đóng nến phá. {sl_text}. TP {item['tp']:.2f} = {tp}. "
            f"R:R {item['rr']:.2f}: {verdict}.")
    room = (item["tp"] - item["entry"]) * (-1 if up else 1)
    warn = ["giá vào đã nằm trong / sát vùng cản phía trước → không còn chỗ cho TP"] if room <= 0 else []
    return {"key": "plan", "title": "Vào / SL / TP", "ok": item["status"] == "ok", "text": text, "warn": warn}


def _wedge_check(item: dict, rc: dict) -> dict | None:
    """Nêm chuẩn: điểm chạm từng cạnh, đỉnh/đáy nằm ngoài cạnh, số lần đổi cạnh, độ hội tụ so với ngưỡng."""
    w, cfg = item.get("wedge"), rc.get("wedge")
    if not w or not cfg:
        return None
    text = (f"Cạnh trên {w['touches'][0]} chạm, cạnh dưới {w['touches'][1]} chạm (cần mỗi cạnh ≥ {cfg['min_touches_each']}, "
            f"tổng ≥ {cfg['min_touches_total']}); {w['violations']} đỉnh/đáy nằm ngoài cạnh (tối đa {cfg['max_violations']}); "
            f"đổi cạnh {w['alternations']} lần (cần ≥ {cfg['min_alternations']}); hội tụ {w['converge']:.0%} "
            f"(cần ≥ {cfg['min_converge']:.0%}).")
    ok = w["reason"] is None
    return {"key": "wedge", "title": "Nêm chuẩn" if ok else f"Nêm không chuẩn: {w['reason']}", "ok": ok,
            "text": text, "warn": []}


def _squeeze_block_check(item: dict) -> dict | None:
    """Tín hiệu đảo chiều bị chặn vì giá đang nén ngược chiều vào cùng vùng."""
    if item["status"] != "squeeze" or not item.get("squeeze"):
        return None
    buy = item["direction"] == "SELL"   # nén ngược chiều tín hiệu
    zone = item["squeeze"].get("zone") or item["zone"]
    text = (f"{_squeeze_text(item['squeeze'], buy).capitalize()} ép vào vùng {'kháng cự' if buy else 'hỗ trợ'} "
            f"{zone[0]:.2f}–{zone[1]:.2f} ngay trước nến phá mẫu hình → không {'SELL' if buy else 'BUY'} đảo chiều, "
            f"chờ phá {'lên' if buy else 'xuống'} khỏi vùng.")
    return {"key": "squeeze", "title": "Nén vào vùng (chặn)", "ok": False, "text": text, "warn": []}


def build_story(data: MarketData, rc: dict, item: dict, zones: np.ndarray, zone_atr: float) -> dict:
    """Các điều kiện + bằng chứng + hình học vẽ chart cho một tín hiệu (`item` của reversal_lab)."""
    t = pd.Timestamp(item["time"], unit="s", tz="UTC")
    d = 1 if item["direction"] == "BUY" else -1
    frame = data.frame(item["tf"])
    swing = rc["patterns"]["swing"]
    swing = swing[item["tf"]] if isinstance(swing, dict) else swing
    points = pattern_points(frame, item, swing)
    touches = zone_touches(data, rc["zones"], item["zone"], t) if item["zone"] else []
    chochs = [choch_detail(data, rc["choch"], c["tf"], c["time"], d) for c in item["choch"]] if rc.get("choch") else []
    choch_check = _choch_check(item, chochs) if rc.get("choch") else {
        "key": "choch", "title": "CHoCH khung lớn", "ok": True, "warn": [], "text": "Không yêu cầu với phương pháp này."}
    tc = rc["trade"]
    skip = tc.get("tp_skip_atr", 0.0) * (zone_atr if np.isfinite(zone_atr) else 0.0)
    box = tp_zone(zones, d, item["entry"], skip)
    checks = [_pattern_check(item, points), _zone_check(item, touches, rc["zone"]["near_atr"], zone_atr),
              choch_check, _plan_check(item, box, rc["trade"])]
    for extra in (_wedge_check(item, rc), _squeeze_block_check(item)):
        if extra:
            checks.insert(len(checks) - 1, extra)
    return {"checks": checks, "points": points, "touches": touches, "choch": chochs, "tp_zone": box,
            "zones": [[float(lo), float(hi)] for lo, hi in zones]}
