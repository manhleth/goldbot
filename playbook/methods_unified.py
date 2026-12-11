"""Phương pháp hợp nhất: phá cấu trúc theo xu hướng H4, gồng theo đỉnh/đáy H4, có học kinh nghiệm.

Nguồn kiến thức: XAU-02 (lọc xu hướng EMA50/EMA200 H4), XAU-05 (phá hộp phiên Á), mẫu hình trendline dạng vùng
(docs/knowledge/chart-patterns.md, docs/knowledge/mj-capital.md: cờ, tam giác, kênh, neckline).
- `triggers`: các loại điểm vào được bật (`patterns`, `asia_box`, `retest` = phá có lực + retest, playbook/retest.py,
  `tl_retest` = phá trendline đa tỉ lệ + retest, playbook/tl_scales.py, cấu hình ở `tl_scales`).
- `trend_filter`: chiều được phép theo khung `tf`: `method: ema` (close & EMA nhanh so với EMA chậm) hoặc
  `structure` (CHoCH/BOS + trendline khung lớn, playbook/trend_structure.py); null = không lọc.
- `intraday` (tuỳ chọn): không vào lệnh từ `last_entry` tới đầu ngày giao dịch mới; mọi lệnh đóng lúc `flat`
  (giờ theo `sessions.timezone`, New York) của ngày giao dịch đó.
- `patterns.tf_hours` (tuỳ chọn): {khung: [bắt đầu, kết thúc]} giờ địa phương — mẫu hình khung đó chỉ được vào lệnh
  trong khung giờ này (vd M15 chỉ phiên New York); khung không liệt kê thì không giới hạn.
- `session_exit` (tuỳ chọn): giờ đóng theo phiên vào lệnh — mỗi mục `windows` {from, to (giờ vào lệnh), flat,
  days (số ngày giao dịch giữ thêm; null = tới cuối tuần)}; không lệnh nào giữ qua `friday.flat`.
- `sr` (tuỳ chọn): vùng hỗ trợ/kháng cự cứng D1/H4 (playbook/sr_zones.py) — lọc khoảng trống, thưởng rủi ro khi phá
  vùng, chốt một phần tại vùng cản; `triggers` có `zone_bounce` = setup bật vùng.
- `profit_lock` (tuỳ chọn): [[chạy thuận R, khoá SL tại +R], ...] — chốt sớm để lệnh lãi không quay thành lỗ.
- `breakeven` (tuỳ chọn): {at_r, offset_r} — giá chạy thuận ≥ at_r × rủi ro thì dời SL về giá vào + offset_r × rủi ro.
- `channel` (tuỳ chọn): kênh xu hướng D1 (playbook/channel_regime.py) — ưu tiên hơn `macro`.
- `macro` (tuỳ chọn): trạng thái vĩ mô theo cú phá mẫu hình W1 (playbook/macro.py) — chặn lệnh ngược chiều, hệ số rủi ro.
- `rsi_course` (tuỳ chọn): bộ lọc RSI theo khoá K23 (playbook/rsi_course.py).
- `context` (tuỳ chọn): ghi bối cảnh lúc vào lệnh vào meta (playbook/context.py): xu hướng H4, vĩ mô, ADX.
- `regime_exit` (tuỳ chọn): thoát theo trạng thái thị trường lúc vào lệnh (playbook/regime.py).
- `weekend` (tuỳ chọn): giữ lệnh qua đêm, chỉ đóng lúc `flat` thứ Sáu; không vào lệnh từ `last_entry` thứ Sáu
  tới phiên tuần mới.
Bộ "Active Trading" (docs/knowledge/active-trading.md mục 7–8, mặc định tắt hết):
- `triggers` thêm `fib_pullback` (hồi Fibo hợp lưu 3 khung, playbook/fib_pullback.py), `false_break` (đánh ngược phá vỡ
  sai ở biên hộp đi ngang, nhóm `fade`, playbook/false_break.py), `camarilla` (phá H4/L4 + đánh ngược H3/L3,
  playbook/camarilla.py), `harmonic` (Gartley/Dơi/Bướm/Cua/ABCD, nhóm `harmonic`, playbook/harmonic.py), `ichimoku`
  (Tenkan cắt Kijun thuận mây + Chikou, nhóm `ichimoku`, thoát khi cắt ngược, playbook/ichimoku.py).
- `trend_filter.method: ichimoku` (playbook/ichimoku.py); `pivot_sentiment` (chỉ BUY trên PP ngày / SELL dưới PP).
- `break_quality` (Q1–Q4 cho cú phá mẫu hình, playbook/break_quality.py); `breakout_entry` (vào khi vượt đỉnh mới sau
  nhịp hồi, playbook/breakout_entry.py); `environment` (trạng thái ADX D1 → hệ số rủi ro / chặn, ghi meta env,
  playbook/environment.py); `vol_exit` (đóng lệnh phá vỡ khi biến động lắng, playbook/vol_exit.py).
Hợp lưu (docs/knowledge/confluence.md, mặc định tắt, playbook/confluence.py):
- `confluence`: chấm số loại mức trùng tại mức của lệnh bật trendline / phá mẫu hình (meta `conf`), lọc `require`,
  đồng thuận khung D1/H4/H1 `mtf` (measure | block | risk).
- `triggers` thêm `confluence` (cấu hình `confluence_entry`): vào lệnh tại cụm mức có ≥ `min_families` loại.
Mọi lệnh mang khoá `<code>:<loại>@<khung>:...` để lớp học kinh nghiệm chấm điểm theo loại.
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd

from core.types import Direction
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.methods_box import xau05
from playbook.methods_trendline import tl_bounce
from playbook.orders import Order, Signals
from playbook.patterns import patterns
from playbook.break_quality import apply_quality
from playbook.breakout_entry import apply_new_high
from playbook.camarilla import apply_pivot_sentiment, camarilla
from playbook.channel_regime import apply_channel
from playbook.confluence import apply_confluence, confluence_entries
from playbook.confluence import context as confluence_context
from playbook.context import annotate
from playbook.environment import apply_environment
from playbook.false_break import false_break
from playbook.fib_pullback import fib_pullback
from playbook.harmonic import harmonic
from playbook.ichimoku import ichimoku_group, trend_ichimoku
from playbook.macro import apply_macro, macro_series
from playbook.regime import apply_regime_exit
from playbook.rsi_course import apply_rsi_filters
from playbook.retest import retest
from playbook.reversal_zone import apply_regime, atr_lookup, regimes, reversal_signals, trade_orders
from playbook.sr_reversal import sr_reversal
from playbook.tl_zone import tl_zone
from playbook.trend_strength import apply_trend_strength
from playbook.sr_zones import apply_sr, bounce, build_book
from playbook.tl_scales import tl_retest
from playbook.trend_structure import structure_trend
from playbook.trendlines import LineRules
from playbook.vol_exit import apply_vol_exit
from risk.calendar import in_window, minutes


def _ema_trend(df: pd.DataFrame, tf_cfg: dict) -> np.ndarray:
    """Close và EMA nhanh cùng phía so với EMA chậm."""
    fast, slow = tf_cfg["fast"], tf_cfg["slow"]
    c = df["close"]
    f, s = ind.ema(c, fast), ind.ema(c, slow)
    trend = np.where((c > s) & (f > s), 1, np.where((c < s) & (f < s), -1, 0))
    return np.where(np.arange(len(df)) >= slow, trend, 0)


def _structure_trend(df: pd.DataFrame, tf_cfg: dict) -> np.ndarray:
    """CHoCH/BOS + trendline khung lớn (playbook/trend_structure.py)."""
    rules = LineRules(tf_cfg["min_touches"], tf_cfg["touch_tol_atr"], tf_cfg["channel_min_touches"],
                      tf_cfg["max_pivots"])
    return structure_trend(df, tf_cfg["swing"], tf_cfg["mode"], rules, tf_cfg["break_atr"], tf_cfg["atr"],
                           tf_cfg.get("use_trendline", True))


TREND_METHODS = {"ema": _ema_trend, "structure": _structure_trend, "ichimoku": trend_ichimoku}
MEMO_EXTRA = ("fib_pullback", "camarilla", "harmonic", "confluence_entries", "confluence_context")  # hàm tín hiệu đắt (research/at_backtest.py nhớ kết quả)


def trend_frame(data: MarketData, tf_cfg: dict) -> pd.DataFrame:
    """close_time, trend (+1/−1/0 theo `trend_filter.method`), fast_side (giá so với EMA nhanh) trên khung `tf`."""
    df = data.frame(tf_cfg["tf"])
    trend = TREND_METHODS[tf_cfg.get("method", "ema")](df, tf_cfg)
    fast_side = np.sign(df["close"] - ind.ema(df["close"], tf_cfg.get("fast", 50))).to_numpy()
    return pd.DataFrame({"close_time": df["close_time"], "trend": trend, "fast_side": fast_side})


# trend_filter.mode: giữ lệnh nào theo xu hướng t (+1/−1/0), phía giá so với EMA nhanh f (+1/−1) và chiều lệnh d
TREND_MODES = {
    "with": lambda t, f, d: t == d,                         # chỉ theo xu hướng (mặc định)
    "against": lambda t, f, d: t == -d,                     # chỉ ngược xu hướng (nghiên cứu lệnh đảo chiều)
    "reclaim": lambda t, f, d: t == -d and f == d,          # ngược xu hướng nhưng giá đã lấy lại EMA nhanh
    "with_reclaim": lambda t, f, d: t == d or (t == -d and f == d),
    "with_fast": lambda t, f, d: t == d and f == d,               # theo xu hướng và giá đang ở phía lệnh của EMA nhanh
    "off": lambda t, f, d: True,                            # không lọc, chỉ ghi bối cảnh
}


def _aligned(orders: list[Order], trend: pd.DataFrame, mode: str = "with") -> list[Order]:
    if not orders:
        return orders
    times = pd.DataFrame({"close_time": [o.time for o in orders]})
    at = pd.merge_asof(times, trend, on="close_time", direction="backward").fillna(0)
    keep = TREND_MODES[mode]
    return [o for o, t, f in zip(orders, at["trend"], at["fast_side"]) if keep(int(t), int(f), int(o.direction))]


def _tf_hours(orders: list[Order], tz: str, windows: dict) -> list[Order]:
    """Bỏ lệnh của khung có giới hạn giờ nếu thời điểm vào (giờ địa phương) nằm ngoài [bắt đầu, kết thúc)."""
    def allowed(o: Order) -> bool:
        window = windows.get(o.meta.get("tf"))
        return window is None or in_window(o.time.tz_convert(tz), *window)
    return [o for o in orders if allowed(o)]


def _rekey(orders: list[Order], code: str, kind: str) -> list[Order]:
    return [dataclasses.replace(o, key=f"{code}:{kind}:{o.time:%Y%m%d%H%M}:{o.direction.name}") for o in orders]


FRIDAY = 4


def _breakeven(orders: list[Order], rules: dict) -> list[Order]:
    """Dời SL về hòa vốn (+ offset_r × rủi ro) khi giá chạy thuận at_r × rủi ro."""
    return [dataclasses.replace(o, be_trigger_r=rules["at_r"], be_offset=rules.get("offset_r", 0.0) * o.sl_dist)
            if o.sl_dist else o for o in orders]


def _intraday(orders: list[Order], tz: str, rules: dict) -> list[Order]:
    """Lệnh trong ngày: bỏ lệnh từ `last_entry` tới `day_start` (giờ địa phương), đặt giờ đóng = `flat` cùng ngày.

    Ngày giao dịch thứ Sáu dùng `friday.last_entry` / `friday.flat` (sàn đóng vàng sớm, có tuần nến cuối 15:55 NY):
    đóng lệnh sau giờ sàn đóng = bị giữ qua cuối tuần, dính gap.
    """
    out = []
    day_start = minutes(rules["day_start"])
    friday = rules.get("friday") or {}
    for o in orders:
        local = o.time.tz_convert(tz)
        m = local.hour * 60 + local.minute
        day = local.normalize() + (pd.Timedelta(days=1) if m >= day_start else pd.Timedelta(0))
        today = friday if day.weekday() == FRIDAY and friday else rules
        last, flat = minutes(today["last_entry"]), minutes(today["flat"])
        if day == local.normalize() and m >= last:  # cùng ngày giao dịch, đã quá giờ vào lệnh cuối
            continue
        exit_at = (day + pd.Timedelta(minutes=flat)).tz_convert("UTC")
        out.append(dataclasses.replace(o, exit_at=exit_at))
    return out


def _trading_day(local: pd.Timestamp, day_start: int) -> pd.Timestamp:
    """Ngày giao dịch (giờ địa phương, 00:00) chứa thời điểm `local`; ngày mới bắt đầu lúc `day_start` hôm trước."""
    m = local.hour * 60 + local.minute
    return local.normalize() + (pd.Timedelta(days=1) if m >= day_start else pd.Timedelta(0))


def _weekend(orders: list[Order], tz: str, rules: dict) -> list[Order]:
    """Giữ lệnh qua đêm, đóng hết lúc `flat` của thứ Sáu trong tuần; bỏ lệnh từ `last_entry` thứ Sáu."""
    out = []
    day_start, last, flat = minutes(rules["day_start"]), minutes(rules["last_entry"]), minutes(rules["flat"])
    for o in orders:
        local = o.time.tz_convert(tz)
        friday = _trading_day(local, day_start)
        friday += pd.Timedelta(days=(FRIDAY - friday.weekday()) % 7)
        if local.normalize() == friday and local.hour * 60 + local.minute >= last:
            continue
        out.append(dataclasses.replace(o, exit_at=(friday + pd.Timedelta(minutes=flat)).tz_convert("UTC")))
    return out


def _session_exit(orders: list[Order], tz: str, rules: dict) -> list[Order]:
    """Giờ đóng lệnh theo phiên lúc vào lệnh; mọi lệnh đóng chậm nhất `friday.flat`, bỏ lệnh từ `friday.last_entry`."""
    out = []
    day_start, fri = minutes(rules["day_start"]), rules["friday"]
    for o in orders:
        local = o.time.tz_convert(tz)
        day = _trading_day(local, day_start)
        friday = day + pd.Timedelta(days=(FRIDAY - day.weekday()) % 7)
        if local.normalize() == friday and local.hour * 60 + local.minute >= minutes(fri["last_entry"]):
            continue
        rule = next((w for w in rules["windows"] if in_window(local, w["from"], w["to"])), None)
        if rule is None:
            continue
        target = friday if rule.get("days") is None else min(day + pd.Timedelta(days=rule["days"]), friday)
        flat = fri["flat"] if target == friday else rule["flat"]
        out.append(dataclasses.replace(o, exit_at=(target + pd.Timedelta(minutes=minutes(flat))).tz_convert("UTC")))
    return out


def _reversal(data: MarketData, p: dict, orders: list[Order], trend: pd.DataFrame | None
              ) -> tuple[list[Order], list[Order]]:
    """(lệnh chính sau trạng thái xu hướng mới, lệnh đảo chiều)."""
    rc = p["reversal"]
    since = p["patterns"].get("scan_since")
    book = build_book(data, rc["zones"])
    signals = reversal_signals(data, rc, p["code"], since, book)
    if rc.get("regime"):
        orders, _ = apply_regime(orders, regimes(signals, data, trend, rc["regime"]))
    if not rc.get("trade"):
        return orders, signals
    atr_of = atr_lookup(data, rc["patterns"]["timeframes"], rc["patterns"]["atr"])
    return orders, trade_orders(signals, rc["trade"], book, atr_of)


def unified(data: MarketData, p: dict) -> Signals:
    orders: list[Order] = []
    if "patterns" in p["triggers"]:
        found = patterns(data, {**p["patterns"], "code": p["code"]}).orders
        allowed = {f"{k}@{tf}" for k in p["patterns"]["kinds"] for tf in p["patterns"]["timeframes"]}
        orders += _tf_hours([o for o in found if o.key.split(":")[1] in allowed], data.timezone,
                            p["patterns"].get("tf_hours") or {})
    if "asia_box" in p["triggers"]:
        orders += _rekey(xau05(data, p["asia_box"]).orders, p["code"], "asia_box@M5")
    book = build_book(data, p["sr"]) if p.get("sr") else None
    if "zone_bounce" in p["triggers"]:
        orders += bounce(data, book, {**p["sr"]["bounce"], "atr": p["sr"]["atr"]}, p["code"],
                         p["patterns"].get("scan_since"))
    if "tl_bounce" in p["triggers"]:  # bật trendline đơn thuận chiều đường (playbook/methods_trendline.tl_bounce)
        tb = p["tl_bounce"]
        for tf in tb["timeframes"]:
            found = tl_bounce(data, {**tb, "line_tf": tf, "tf": tf, "code": p["code"]}).orders
            orders += _rekey(found, p["code"], f"tl_bounce@{tf}")
    if "sr_reversal" in p["triggers"]:  # đảo chiều tại vùng S/R mạnh W1/D1 (playbook/sr_reversal.py)
        orders += sr_reversal(data, p["sr_reversal"], p["code"], p["patterns"].get("scan_since"))
    since = p["patterns"].get("scan_since")
    if "fib_pullback" in p["triggers"]:  # hồi Fibo hợp lưu 3 khung (active-trading A1), qua lọc như lệnh chính
        orders += fib_pullback(data, p["fib_pullback"], p["code"], book, since)
    if "confluence" in p["triggers"]:  # vào lệnh tại cụm mức hợp lưu (C2), qua lọc như lệnh chính
        orders += confluence_entries(data, p["confluence_entry"], p["code"], book, since)
    fades: list[Order] = []
    if "camarilla" in p["triggers"]:  # phá H4/L4 = lệnh chính; đánh ngược H3/L3 = nhóm fade
        brk, fade_c = camarilla(data, p["camarilla"], p["code"], since)
        orders += brk
        fades += fade_c
    if "harmonic" in p["triggers"]:  # lệnh LIMIT tại D, nhóm harmonic, chiều qua lọc EMA như lệnh chính
        hcfg = p["harmonic"]
        for tf in hcfg["timeframes"]:
            orders += harmonic(data, {**hcfg, "tf": tf, "swing": hcfg["swing"][tf]}, p["code"], since)
    orders.sort(key=lambda o: o.time)
    trend = trend_frame(data, p["trend_filter"]) if p["trend_filter"] else None
    reversals: list[Order] = []
    if "reversal" in p["triggers"]:  # đảo chiều bổ sung (playbook/reversal_zone.py, docs/methods/REVERSAL.md)
        orders, reversals = _reversal(data, p, orders, trend)
    if trend is not None:  # lệnh trong trạng thái xu hướng mới sau đảo chiều không qua lọc EMA
        regime = [o for o in orders if o.meta.get("regime")]
        orders = sorted(regime + _aligned([o for o in orders if not o.meta.get("regime")], trend,
                                          p["trend_filter"].get("mode", "with")), key=lambda o: o.time)
    if "retest" in p["triggers"]:  # chiều theo cấu trúc khung lớn riêng (playbook/retest.py), không qua lọc EMA
        orders = sorted(orders + retest(data, p["patterns"], p["retest"], p["code"]),
                        key=lambda o: o.time)
    if "tl_zone" in p["triggers"]:  # sóng hồi: chạm vùng W1/D1 rồi phá trendline ngược chiều (playbook/tl_zone.py)
        orders = sorted(orders + tl_zone(data, p["tl_zone"], p["code"], p["patterns"].get("scan_since")),
                        key=lambda o: o.time)
    if "tl_retest" in p["triggers"]:  # phá trendline đa tỉ lệ + retest (playbook/tl_scales.py): chiều = chiều phá
        orders = sorted(orders + tl_retest(data, p["tl_scales"], p["code"]), key=lambda o: o.time)
    if book is not None:
        orders = apply_sr(orders, book, p["sr"])
    if p.get("channel"):
        orders = apply_channel(orders, data, p["channel"])
    macro = macro_series(data, p["macro"]) if p.get("macro") else None
    if macro is not None:
        orders = apply_macro(orders, macro, p["macro"])
    if p.get("trend_strength"):  # chỉ vào khi xu hướng khung lớn rõ ràng (playbook/trend_strength.py)
        orders = apply_trend_strength(orders, data, p["trend_strength"])
    if p.get("rsi_course"):
        orders = apply_rsi_filters(orders, data, p["rsi_course"])
    if p.get("pivot_sentiment"):  # chỉ BUY trên PP ngày / SELL dưới PP (playbook/camarilla.py)
        orders = apply_pivot_sentiment(orders, data)
    if p.get("break_quality"):  # Q1–Q4 cho cú phá mẫu hình (playbook/break_quality.py)
        orders = apply_quality(orders, data, p["break_quality"], env_cfg=p.get("environment"))
    if p.get("confluence"):  # chấm / lọc hợp lưu cho lệnh bật trendline, phá mẫu hình (C0/C1)
        cc = p["confluence"]
        orders = apply_confluence(orders, data, cc, confluence_context(data, cc["factors"]), book)
    if p.get("regime_exit"):
        orders = apply_regime_exit(orders, data, p["regime_exit"])
    if p.get("breakeven"):
        orders = _breakeven(orders, p["breakeven"])
    if p.get("profit_lock"):
        steps = tuple((float(t), float(r)) for t, r in p["profit_lock"])
        orders = [dataclasses.replace(o, lock_steps=steps) for o in orders]
    if reversals:  # lệnh đảo chiều không qua các bộ lọc của lệnh chính; trùng nến + chiều → giữ lệnh chính
        taken = {(o.time, o.direction) for o in orders}
        orders = sorted(orders + [o for o in reversals if (o.time, o.direction) not in taken], key=lambda o: o.time)
    if "false_break" in p["triggers"]:  # đánh ngược phá vỡ sai ở biên hộp (active-trading A2), có quy tắc riêng
        fades += false_break(data, p["false_break"], p["code"], trend, since)
    if "ichimoku" in p["triggers"]:  # Ichimoku đứng riêng thành nhóm riêng (playbook/ichimoku.py, active-trading T6)
        fades += ichimoku_group(data, p["ichimoku"], p["code"])
    if fades:  # nhóm riêng (fade, ichimoku) không qua bộ lọc của lệnh chính; trùng nến + chiều → giữ lệnh chính
        taken = {(o.time, o.direction) for o in orders}
        orders = sorted(orders + [o for o in fades if (o.time, o.direction) not in taken], key=lambda o: o.time)
    if p.get("breakout_entry"):  # vào khi vượt đỉnh mới sau nhịp hồi thay cho vào ngay nến phá
        orders = apply_new_high(orders, data, p["breakout_entry"])
    if p.get("environment"):  # trạng thái ADX D1: ghi meta env, hệ số rủi ro / chặn theo nhóm
        orders = apply_environment(orders, data, p["environment"])
    if p.get("intraday"):
        orders = _intraday(orders, data.timezone, p["intraday"])
    if p.get("session_exit"):
        orders = _session_exit(orders, data.timezone, p["session_exit"])
    if p.get("weekend"):
        orders = _weekend(orders, data.timezone, p["weekend"])
    if p.get("vol_exit"):  # đóng lệnh phá vỡ khi độ rộng Bollinger co lại (playbook/vol_exit.py)
        orders = apply_vol_exit(orders, data, p["vol_exit"])
    if p.get("context"):
        orders = annotate(orders, data, trend, macro, p["context"]["adx"])
    return Signals(orders, [])
