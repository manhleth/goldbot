"""Lớp vẽ của bot trên chart chính — đúng code bot dùng: vùng S/R cứng (playbook/sr_zones.py), trendline đa tỉ lệ
đang hiệu lực / vừa bị phá còn trong cửa sổ retest (playbook/tl_scales.py), cạnh mẫu hình của các tín hiệu đã quét,
Ichimoku khung của bot (khi phương pháp có trigger `ichimoku`, playbook/ichimoku.py). Thời gian trả về là Unix giây UTC.

Theo khung chart (`web.bot_overlays.follow_chart_tf`): vùng S/R + trendline tính lại trên đúng khung chart đang xem (cùng
quy tắc của bot, tham số vùng theo khung ở `sr.timeframes` + `chart_sr`) thay vì gộp các khung bot dùng, cộng vùng /
trendline của khung lớn hơn (`context`). Giá tích lũy trong kênh ngắn hạn (`channels`) → vẽ kênh, bỏ vùng S/R nằm trong
khoảng giá của kênh.

Cách vẽ theo Active Trading (docs/knowledge/active-trading.md, Lớp 1 + Lớp 14): đỉnh/đáy vùng theo giá đóng cửa
(`sr.basis`), đếm lần "thử" (`sr.test_atr`), trendline nối đáy chỉ đi lên / nối đỉnh chỉ đi xuống và không quá dốc, kèm
đường kênh song song (`trendline_rules`), khung lớn luôn hiện trên khung nhỏ (`context`)."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Callable

import pandas as pd

from core.timeframes import tf_delta
from data.history import load_spec, spec_path
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.ichimoku import overlay as ichimoku_overlay
from playbook.patterns import Edge, pending, scan_all
from playbook.runner import build_market, load_playbook
from playbook.sr_zones import (current_zones, pivot_prices, weekly, zone_absence, zone_departure, zone_frame,
                               zone_tests)
from playbook.trendlines import Line, LineRules, build, channel_width
from web.services.mt5_gateway import MT5Gateway
from web.services.signal_chart import BASE_TF, base_frame


def unix_time(t) -> int:
    return int(pd.Timestamp(t).timestamp())


TF_RANK = {"W1": 0, "D1": 1, "H4": 2, "H2": 3, "H1": 4}


def bar_time(df: pd.DataFrame, tf: str, until: int) -> int:
    """Thời điểm của nến thứ `until` (có thể vượt nến cuối) của khung `tf`."""
    return unix_time(df["time"].iat[-1] + (until - (len(df) - 1)) * tf_delta(tf))


def _zone_source(data: MarketData, sr: dict, tf: str) -> pd.DataFrame:
    """Nến dựng vùng của khung `tf`: theo `sr.frames` (D1_long = lịch sử D1 dài nối nến D1 gần nhất), mặc định như bot."""
    if (sr.get("frames") or {}).get(tf) != "D1_long" or "D1_long" not in data.frames:
        return data.frames[tf] if tf in data.frames else zone_frame(data, tf)
    recent = data.frame("D1")  # D1_long theo giờ broker (22:00 UTC), D1 gộp theo UTC (00:00) → nối, không trộn giờ
    long = data.frames["D1_long"]
    daily = pd.concat([long[long["time"] < recent["time"].iat[0]], recent]).reset_index(drop=True)
    return weekly(daily) if tf == "W1" else daily


def _overlaps(z: dict, lo: float, hi: float) -> bool:
    return z["low"] <= hi and lo <= z["high"]


def zone_candidates(df: pd.DataFrame, tf: str, tc: dict, sr: dict, extend_bars: int) -> list[dict]:
    """Vùng S/R còn hiệu lực của khung `tf` (playbook/sr_zones, đỉnh/đáy theo `sr.basis`), kèm các lần chạm (đỉnh/đáy
    swing tạo nên vùng) để đánh dấu Đỉnh 1, 2… / Đáy 1, 2… và các lần "thử" (sr_zones.zone_tests, râu xuyên ≥
    `sr.test_atr` × ATR; null = không đếm). `sr.important` (null = không lọc): chỉ giữ vùng lúc hình thành giá bật ≥
    `depart_atr` × ATR trong `horizon` nến và giá vắng vùng ≥ `away_bars` nến trước lượt quay lại (người dùng 2026-12-13;
    đo: docs/reports/zone-strength.md). `depart` / `absent` trả kèm để hiển thị."""
    basis = sr.get("basis", "wick")
    is_high, _, prices = pivot_prices(df, tc["swing"], basis)
    atr = ind.atr(df, sr["atr"]).to_numpy(float)
    depth, imp = sr.get("test_atr"), sr.get("important")
    out = []
    for lo, hi, members in current_zones(df, tc["swing"], tc["lookback"], tc.get("max_age"), sr["tol_atr"],
                                        sr["min_touches"], sr["atr"], basis):
        depart = zone_departure(df, lo, hi, members, is_high, atr, imp["horizon"] if imp else 20)
        absent = zone_absence(df, lo, hi, atr, sr["tol_atr"])
        if imp and (depart < imp["depart_atr"] or absent < imp["away_bars"]):
            continue
        tests = [] if depth is None else zone_tests(df, lo, hi, members[0], atr, depth, sr["tol_atr"])
        touches = [{"t": unix_time(df["time"].iat[m]), "p": float(prices[m]), "kind": "high" if is_high[m] else "low"}
                   for m in members]
        out.append({"tf": tf, "low": float(lo), "high": float(hi), "touches": touches, "start": touches[0]["t"],
                    "extend_to": bar_time(df, tf, len(df) - 1 + extend_bars), "depart": round(depart, 1),
                    "absent": absent, "tests": [{"t": unix_time(df["time"].iat[i]), "p": p} for i, p in tests]})
    return out


def nearest_zones(zones: list[dict], price: float, each_side: int) -> list[dict]:
    """`each_side` kháng cự gần nhất phía trên, hỗ trợ gần nhất phía dưới, cộng vùng đang chứa giá; gắn `role`."""
    above = sorted((z for z in zones if z["low"] > price), key=lambda z: z["low"])[:each_side]
    below = sorted((z for z in zones if z["high"] < price), key=lambda z: -z["high"])[:each_side]
    inside = [z for z in zones if z["low"] <= price <= z["high"]]
    return ([{**z, "role": "resistance"} for z in above] + [{**z, "role": "support"} for z in below]
            + [{**z, "role": "inside"} for z in inside])


def key_zones(data: MarketData, sr: dict, each_side: int, extend_bars: int,
              exclude: list[tuple[float, float]] = ()) -> list[dict]:
    """Vùng S/R quan trọng kiểu "đỉnh/đáy trong quá khứ": `each_side` vùng kháng cự gần nhất phía trên, hỗ trợ gần
    nhất phía dưới (và vùng giá đang nằm trong). Vùng chồng nhau giữa các khung → giữ khung lớn / nhiều chạm hơn.
    `exclude` = các khoảng giá [thấp, cao] bỏ vùng chạm vào (vd khoảng giá của kênh đang vẽ)."""
    cands = [z for tf, tc in sr["timeframes"].items()
             for z in zone_candidates(_zone_source(data, sr, tf), tf, tc, sr, extend_bars)
             if not any(_overlaps(z, lo, hi) for lo, hi in exclude)]
    cands.sort(key=lambda z: (TF_RANK.get(z["tf"], 9), -len(z["touches"])))
    kept: list[dict] = []
    for z in cands:
        if not any(_overlaps(z, k["low"], k["high"]) for k in kept):
            kept.append(z)
    price = float(data.frame(data.base)["close"].iat[-1])
    return nearest_zones(kept, price, each_side)


def layered_zones(cands: dict[str, list[dict]], quotas: dict[str, int], price: float,
                  exclude: dict[str, list[tuple[float, float]]], margin: dict[str, float]) -> list[dict]:
    """Vùng theo từng khung, khung lớn trước (Active Trading Lớp 14: S/R khung càng lớn càng mạnh): mỗi khung `quotas[tf]`
    vùng gần nhất mỗi phía trong `cands[tf]`, bỏ vùng chồng lên (hoặc cách ≤ `margin[tf]`, cùng dung sai gom vùng) vùng
    khung lớn hơn đã chọn, hoặc chạm khoảng giá `exclude[tf]`."""
    kept: list[dict] = []
    for tf in sorted(quotas, key=tf_delta, reverse=True):
        m = margin.get(tf, 0.0)
        blocked = [(k["low"] - m, k["high"] + m) for k in kept] + list(exclude.get(tf, ()))
        kept += nearest_zones([z for z in cands.get(tf, ()) if not any(_overlaps(z, lo, hi) for lo, hi in blocked)],
                              price, quotas[tf])
    return kept


def line_touches(df: pd.DataFrame, line: Line | Edge, side: int, swing: int, tol: float) -> list[dict]:
    """Đỉnh (đường nối đỉnh) / đáy (nối đáy) swing nằm trên đường trong dung sai, từ điểm đầu tới nay."""
    is_high, is_low = ind.fractal_swings(df, swing, swing)
    col, mask = ("low", is_low) if side > 0 else ("high", is_high)
    prices = df[col].to_numpy(float)
    idx = [i for i in range(line.i1, len(df)) if mask[i] and abs(prices[i] - float(line.value(i))) <= tol]
    return [{"t": unix_time(df["time"].iat[i]), "p": float(prices[i])} for i in idx]


def line_rules(tls: dict, ov: dict) -> LineRules:
    """Luật trendline của bot (`tl_scales.rules`) + ghi đè khi vẽ (`web.bot_overlays.trendline_rules`)."""
    r = {**tls["rules"], **(ov.get("trendline_rules") or {})}
    return LineRules(r["min_touches"], r["touch_tol_atr"], r.get("channel_min_touches", 99), r["max_pivots"],
                     r.get("any_slope", True), r.get("max_slope_atr"), r.get("anchor"))


def line_candidates(df: pd.DataFrame, tf: str, tls: dict, ov: dict, rules: LineRules) -> list[dict]:
    """Trendline còn hiệu lực + đường đã phá đang được retest (giá cách đường ≤ `broken_near_atr` × ATR, còn trong cửa sổ
    retest) ở mọi cỡ swing `tls.swings` của khung `tf`; điểm = số chạm × độ dài (thời gian)."""
    rt = tls["retest"]
    last = len(df) - 1
    atr = float(ind.atr(df, tls["atr"]).iat[-1])
    price = float(df["close"].iat[-1])
    step = tf_delta(tf).total_seconds()
    cands = []
    for swing in tls["swings"]:
        series = build(df, swing, rules, tls["break_atr"], tls["atr"])
        found = [(line, int(side), "active", last + ov["extend_bars"])
                 for side, line in (series.active or {}).items() if line is not None]
        for brk in series.breaks:
            window = max(rt["min_bars"], int(round(rt["span_frac"] * (brk.index - brk.line.i1))))
            near = abs(float(brk.line.value(last)) - price) <= ov["broken_near_atr"] * atr
            if brk.index + window >= last and near:
                found.append((brk.line, int(brk.side), "broken", brk.index + window))
        cands += [{"df": df, "tf": tf, "swing": swing, "line": line, "side": side, "state": state, "until": until,
                   "atr": atr, "score": line.touches * (last - line.i1) * step} for line, side, state, until in found]
    return cands


def line_channel(c: dict, rules: LineRules) -> dict | None:
    """Đường kênh song song của trendline đang hiệu lực, qua đỉnh (đường nối đáy) / đáy xa nhất, ≥ `channel_min_touches`
    chạm (Active Trading Lớp 1: kênh tăng — biên dưới tìm mua, biên trên tìm bán). `offset` = giá kênh − giá trendline."""
    line, side, df = c["line"], c["side"], c["df"]
    tol = rules.touch_tol_atr * c["atr"]
    width = channel_width(df, line, side, c["swing"], tol, rules.channel_min_touches)
    if width is None:
        return None
    shift = side * width
    edge = Line(line.i1, line.p1 + shift, line.i2, line.p2 + shift, 0)
    marks = line_touches(df, edge, -side, c["swing"], tol)
    return {"offset": shift, "touches": len(marks), "marks": marks}


def pick_lines(cands: list[dict], each_side: int, rules: LineRules, taken: set | None = None) -> list[dict]:
    """Mỗi phía (nối đáy / nối đỉnh), mỗi trạng thái (còn hiệu lực / đã phá đang retest): `each_side` đường điểm cao nhất.
    `taken` = khoá (phía, giá điểm đầu, giá điểm cuối) của đường đã vẽ (vd ở khung lớn hơn) → bỏ đường trùng; được cập nhật."""
    out, seen = [], set() if taken is None else taken
    for side in (1, -1):
        for state in ("active", "broken"):
            best = sorted((c for c in cands if c["side"] == side and c["state"] == state), key=lambda c: -c["score"])
            picked = 0
            for c in best:
                line, df = c["line"], c["df"]
                key = (side, round(line.p1, 2), round(line.p2, 2))
                if picked >= each_side:
                    break
                if key in seen:
                    continue
                seen.add(key)
                picked += 1
                t = df["time"]
                out.append({"tf": c["tf"], "swing": c["swing"], "side": side, "state": state, "touches": line.touches,
                            "points": [[unix_time(t.iat[line.i1]), float(line.p1)], [unix_time(t.iat[line.i2]), float(line.p2)]],
                            "extend_to": bar_time(df, c["tf"], c["until"]),
                            "marks": line_touches(df, line, side, c["swing"], rules.touch_tol_atr * c["atr"]),
                            "channel": line_channel(c, rules) if state == "active" else None})
    return out


def key_trendlines(data: MarketData, tls: dict, ov: dict) -> list[dict]:
    """Trendline quan trọng nhất của các khung `tls.timeframes` gộp chung: mỗi phía `lines_each_side` đường còn hiệu lực
    + đường đã phá đang được retest."""
    rules = line_rules(tls, ov)
    cands = [c for tf in tls["timeframes"] for c in line_candidates(data.frame(tf), tf, tls, ov, rules)]
    return pick_lines(cands, ov["lines_each_side"], rules)


def chart_market(data: MarketData, sr: dict, tf: str, max_bars: int) -> tuple[str, MarketData]:
    """(khung thật dùng, thị trường chỉ gồm khung gốc + khung chart `tf`): khung nhỏ hơn khung gốc (M5 < M15) → khung
    gốc; W1/D1 theo `sr.frames` (lịch sử D1 dài); chỉ giữ `max_bars` nến gần nhất cho nhanh ở khung nhỏ."""
    if tf_delta(tf) < tf_delta(data.base):
        tf = data.base
    frame = _zone_source(data, sr, tf).tail(max_bars).reset_index(drop=True)
    return tf, MarketData({data.base: data.frame(data.base), tf: frame}, data.timezone, data.point, data.base)


def channel_params(pc: dict, cc: dict, tf: str) -> tuple[dict, int]:
    """(tham số mẫu hình, cỡ swing) để dựng kênh của lớp vẽ trên khung `tf`: mẫu hình của bot + `channels.patterns`."""
    p = {**pc, **(cc.get("patterns") or {}), "wedge": True, "channel_break": None}  # chỉ để vẽ: gọi đúng tên nêm, không bỏ cú phá
    swing = (pc["swing"] or {}).get(tf, cc["swing"]) if isinstance(pc["swing"], dict) else pc["swing"]
    return p, swing


def key_channels(df: pd.DataFrame, tf: str, pc: dict, cc: dict, retest: dict, extend_bars: int) -> list[dict]:
    """Giá tích lũy trong kênh ngắn hạn (người dùng 2026-12-11: đi ngang biên hẹp thì vẽ kênh, vùng S/R trong đó nhiễu và
    yếu): mẫu hình hai cạnh của bot (playbook/patterns — kênh song song, nêm, tam giác, loe; trong `window_bars` nến) trên
    khung chart, dạng `shapes`, đang chứa giá (`pending`) hoặc vừa bị phá còn trong cửa sổ retest như trendline
    (`scan_all`). Giữ `count` mẫu hình rõ nhất: nhiều chạm nhất, rồi còn hiệu lực tới gần nhất (vừa phá / đang chứa giá). `range` = đáy thấp nhất / đỉnh cao nhất của giá từ điểm đầu kênh tới
    nến cuối trong kênh (bỏ vùng S/R nằm trong)."""
    if len(df) < 2:
        return []
    p, swing = channel_params(pc, cc, tf)
    last = len(df) - 1
    shapes = set(cc["shapes"])
    cands = [(x.edges, x.shape, "active", last + 1, last + extend_bars, x.atr) for x in pending(df, p, swing)
             if len(x.edges) == 2 and x.shape in shapes]
    atr = ind.atr(df, pc["atr"]).to_numpy(float)
    for s in scan_all(df, p, swing, start=max(1, last - p["window_bars"])):
        if s.shape not in shapes or s.kind.endswith("_bounce"):
            continue
        window = max(retest["min_bars"], int(round(retest["span_frac"] * (s.k - min(e.i1 for e in s.edges)))))
        if s.k + window >= last:
            cands.append((s.edges, s.shape, "broken", s.k, s.k + window, float(atr[s.k - 1])))
    cands.sort(key=lambda c: (-(c[0][0].touches + c[0][1].touches), -c[3]))
    out, seen = [], set()
    for (upper, lower), shape, state, end, until, a in cands:
        key = (upper.i1, upper.i2, lower.i1, lower.i2)
        if key in seen:
            continue
        seen.add(key)
        start = min(upper.i1, lower.i1)
        tol = pc["zone_atr"] * a
        t = df["time"]
        edges = [{"side": side, "touches": e.touches, "extend_to": bar_time(df, tf, until),
                  "points": [[unix_time(t.iat[e.i1]), float(e.p1)], [unix_time(t.iat[e.i2]), float(e.p2)]],
                  "marks": line_touches(df, e, side, swing, tol)}
                 for e, side in ((upper, -1), (lower, 1))]
        inside = df.iloc[start:end]  # broken: tới trước nến phá
        out.append({"tf": tf, "shape": shape, "state": state, "edges": edges,
                    "range": [float(inside["low"].min()), float(inside["high"].max())]})
        if len(out) >= cc["count"]:
            break
    return out


def higher_frames(data: MarketData, sr: dict, tf: str, ctx: dict, max_bars: int) -> dict[str, pd.DataFrame]:
    """Nến các khung lớn hơn `tf` trong `ctx.timeframes` (W1/D1 theo `sr.frames`), `max_bars` nến gần nhất — cùng cách
    lấy nến với khung chart (`chart_market`), nên kết quả của một khung dùng chung được cho mọi khung chart."""
    out = {}
    for t in ctx.get("timeframes") or ():
        if tf_delta(t) > tf_delta(tf) and (t in data.frames or t == "W1"):
            out[t] = _zone_source(data, sr, t).tail(max_bars).reset_index(drop=True)
    return out


Layer = Callable[[str, pd.DataFrame], dict]


def layer_of(sr: dict | None, tls: dict, oc: dict) -> Layer:
    """Hàm (khung, nến) → {zones, lines, gap}: vùng + trendline ứng viên của một khung, không phụ thuộc khung chart (để
    cache); `gap` = dung sai gom vùng của khung (`sr.tol_atr` × ATR nến cuối)."""
    params = {**(sr or {}).get("timeframes", {}), **(oc.get("chart_sr") or {})}
    rules = line_rules(tls, oc)

    def layer(tf: str, df: pd.DataFrame) -> dict:
        has_zones = bool(sr) and tf in params
        return {"zones": zone_candidates(df, tf, params[tf], sr, oc["extend_bars"]) if has_zones else [],
                "lines": line_candidates(df, tf, tls, oc, rules),
                "gap": sr["tol_atr"] * float(ind.atr(df, sr["atr"]).iat[-1]) if has_zones else 0.0}
    return layer


def chart_structure(data: MarketData, sr: dict | None, tls: dict, pc: dict | None, oc: dict, tf: str,
                    layer: Layer | None = None) -> dict:
    """{tf, sr, trendlines, channels} tính trên đúng khung chart `tf`, cộng vùng + trendline của khung lớn hơn trong
    `context` (Active Trading Lớp 14: giá khựng ở khung nhỏ vì chạm S/R / kênh khung lớn; vùng khung lớn thắng khi chồng
    nhau, trendline trùng giữ khung lớn). Giá đang / vừa tích lũy trong kênh → vẽ kênh, bỏ vùng S/R khung chart trong
    khoảng giá kênh. `layer` = hàm `layer_of` (có thể đã cache)."""
    tf, view = chart_market(data, sr or {}, tf, oc["chart_max_bars"])
    cc = oc.get("channels")
    channels = (key_channels(view.frame(tf), tf, pc, cc, tls["retest"], oc["extend_bars"])
                if pc and cc and tf in cc["timeframes"] else [])
    ctx = oc.get("context") or {}
    frames = {tf: view.frame(tf), **higher_frames(data, sr or {}, tf, ctx, oc["chart_max_bars"])}
    layer = layer or layer_of(sr, tls, oc)
    layers = {t: layer(t, df) for t, df in frames.items()}
    order = sorted(frames, key=tf_delta, reverse=True)  # khung lớn trước
    quota = {t: ctx["zones_each_side"] if t != tf else oc["zones_each_side"] for t in frames}
    price = float(data.frame(data.base)["close"].iat[-1])
    zones = layered_zones({t: x["zones"] for t, x in layers.items()}, quota, price,
                          {tf: [tuple(c["range"]) for c in channels]}, {t: x["gap"] for t, x in layers.items()})
    rules, taken, lines = line_rules(tls, oc), set(), []
    for t in order:
        lines += pick_lines(layers[t]["lines"], ctx["lines_each_side"] if t != tf else oc["lines_each_side"], rules, taken)
    return {"tf": tf, "sr": zones, "trendlines": lines, "channels": channels}


def ichimoku_lines(data: MarketData, p: dict, fallback: dict, bars: int) -> dict | None:
    """Tenkan/Kijun/mây/Chikou (giờ đóng nến) theo trigger `ichimoku` của phương pháp; phương pháp không dùng Ichimoku →
    cấu hình của `fallback` (bot swing). `own` = phương pháp đang chọn có vào lệnh theo Ichimoku không."""
    own = "ichimoku" in (p.get("triggers") or ())
    cfg = p["ichimoku"] if own else fallback.get("ichimoku")
    if not cfg:
        return None
    return {"tf": cfg["tf"], "own": own, **ichimoku_overlay(data.frame(cfg["tf"]), cfg.get("periods", (9, 26, 52)), bars)}


def setups(journal, run_id: str | None, since: pd.Timestamp | None, limit: int) -> list[dict]:
    """Tín hiệu đã quét (có hình học mẫu hình) từ `since`, mới nhất trước."""
    where, params = ["meta IS NOT NULL"], []
    if run_id:
        where.append("run_id = ?")
        params.append(run_id)
    if since is not None:
        where.append("time >= ?")
        params.append(since.isoformat())
    rows = journal.rows(f"SELECT id, time, setup, setup_key, direction, accepted, reject_reason, meta FROM signals "
                        f"WHERE {' AND '.join(where)} ORDER BY time DESC LIMIT ?", [*params, limit])
    out = []
    for s in rows:
        meta = json.loads(s["meta"])
        if not meta.get("edges"):
            continue
        out.append({"id": s["id"], "time": unix_time(s["time"]), "direction": s["direction"], "key": s["setup_key"] or s["setup"],
                    "tf": meta.get("tf"), "accepted": bool(s["accepted"]), "reject": s["reject_reason"],
                    "breakout": unix_time(meta.get("breakout_time") or s["time"]),
                    "edges": [[unix_time(t1), float(p1), unix_time(t2), float(p2)] for t1, p1, t2, p2 in meta["edges"]]})
    return out


def market_data(cfg: dict, gateway: MT5Gateway, days: int, now: pd.Timestamp) -> MarketData | None:
    """Thị trường như bot dựng: nến M15 `days` ngày gần nhất (MT5, không có thì cache), khung lớn gộp theo UTC, chỉ nến
    đã đóng tới `now`."""
    base = base_frame(cfg, gateway, now - pd.Timedelta(days=days), now)
    if base is None or base.empty:
        return None
    spec = load_spec(spec_path(Path(cfg["data"]["cache_dir"]), cfg["symbol"]), cfg)
    return build_market(base, BASE_TF, cfg, spec, now)[0]


class BotOverlays:
    """Dựng thị trường từ nến M15 (MT5, không có thì cache) và tính vùng/trendline theo phương pháp; cache theo TTL."""

    def __init__(self, cfg: dict, gateway: MT5Gateway, root: Path) -> None:
        self._cfg = cfg
        self._oc = cfg["web"]["bot_overlays"]
        self._gateway = gateway
        self._root = root
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[float, object]] = {}
        self._layers: dict[tuple[str, str], dict] = {}  # (phương pháp, khung) → vùng/trendline ứng viên của thị trường hiện tại

    def _fresh(self, key: str):
        hit = self._cache.get(key)
        return hit[1] if hit and time.monotonic() - hit[0] < self._oc["cache_seconds"] else None

    def _market(self) -> MarketData | None:
        """Dựng một lần mỗi `cache_seconds`, dùng chung cho mọi phương pháp / khung chart."""
        data = self._fresh("")
        if data is None:
            data = market_data(self._cfg, self._gateway, self._oc["history_days"], pd.Timestamp.now(tz="UTC"))
            if data is not None:
                self._cache[""] = (time.monotonic(), data)
                self._layers = {}
        return data

    def _layer(self, method: str, sr: dict | None, tls: dict) -> Layer:
        """`layer_of` có nhớ: khung lớn tính một lần cho mọi khung chart tới khi dựng lại thị trường."""
        compute, memo = layer_of(sr, tls, self._oc), self._layers

        def layer(tf: str, df: pd.DataFrame) -> dict:
            if (method, tf) not in memo:
                memo[(method, tf)] = compute(tf, df)
            return memo[(method, tf)]
        return layer

    def structure(self, method: str, tf: str | None = None) -> dict:
        """{method, tf, sr, trendlines, ichimoku} cho phương pháp `method` (playbook.yaml): `tf` = khung chart → vùng /
        trendline tính trên đúng khung đó; None → gộp các khung bot dùng (`tf` trả về None)."""
        key = f"{method}|{tf or ''}"
        with self._lock:
            hit = self._fresh(key)
            if hit is not None:
                return hit
            pb = load_playbook(self._root / self._cfg["bot_common"]["playbook"])
            if method not in pb["methods"]:
                raise ValueError(f"Không có phương pháp {method} trong playbook.yaml")
            p = pb["methods"][method]
            fallback = pb["methods"][self._oc["trendlines_from"]]
            tls = p.get("tl_scales") or fallback["tl_scales"]
            pc = p.get("patterns") or fallback.get("patterns")
            data = self._market()
            if data is None:
                return {"method": method, "tf": tf, "sr": [], "trendlines": [], "channels": [], "ichimoku": None,
                        "error": "Không lấy được nến (MT5/cache)"}
            oc = self._oc
            sr = oc.get("sr") or p.get("sr")
            lines = (chart_structure(data, sr, tls, pc, oc, tf, self._layer(method, sr, tls)) if tf else
                     {"tf": None, "sr": key_zones(data, sr, oc["zones_each_side"], oc["extend_bars"]) if sr else [],
                      "trendlines": key_trendlines(data, tls, oc), "channels": []})
            payload = {"method": method, **lines,
                       "ichimoku": ichimoku_lines(data, p, pb["methods"].get(oc.get("ichimoku_from"), {}),
                                                  oc["ichimoku_bars"])}
            self._cache[key] = (time.monotonic(), payload)
            return payload


def method_of(cfg: dict, journal, mode: str, run: str | None) -> tuple[str, str | None]:
    """(phương pháp, run_id lọc tín hiệu) ứng với nguồn đang chọn: bot → method của bot; backtest → method của run."""
    default = cfg["web"]["bot_overlays"]["default_method"]
    if mode.startswith("bot:"):
        return cfg["bots"][mode[4:]]["method"], None
    if mode == "backtest":
        run_id = run or journal.latest_run("backtest")
        rows = journal.rows("SELECT params FROM runs WHERE run_id = ?", [run_id]) if run_id else []
        params = json.loads(rows[0]["params"]) if rows and rows[0]["params"] else {}
        return params.get("method") or default, run_id
    return default, None

