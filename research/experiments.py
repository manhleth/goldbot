"""Danh sách thí nghiệm cho research/at_backtest.py: bot gốc + biến thể theo kế hoạch T0–T8
(docs/knowledge/active-trading.md mục 8). Mỗi mục: bot gốc (`method` trong playbook.yaml) + `overrides` (gộp sâu vào
tham số của bot; dict có khoá `__replace__` thì thay hẳn thay vì gộp; danh sách luôn thay hẳn).
Tham số lấy từ tài liệu khi có; chỗ tài liệu chỉ nói định tính thì chọn trước (mục 7), không dò tối ưu.
"""
from __future__ import annotations

SWING, DAY = "one_swing_wave_tp", "one_day"
SWING_TRIG = ["patterns", "tl_bounce", "reversal"]
DAY_TRIG = ["patterns", "tl_bounce"]

ENV = {"tf": "D1", "adx": 14, "trend": 25, "range": 20}
MEASURE = {"environment": ENV, "break_quality": {"checks": []}}  # chỉ ghi meta env + q để thống kê

FB = {"timeframes": ["D1", "H4"], "box": {"tf": "D1", "bars": 20, "min_atr": 3.0, "max_atr": 12.0},
      "pierce_atr": 0.1, "two_bar": True, "approach": {"bars": 5, "max_atr": 1.5}, "max_body_atr": 1.5,
      "sl_buffer_atr": 0.2, "tp": "mid", "min_rr": 1.0, "max_hold_bars": 10, "risk_mult": 0.5,
      "regime": ["range"], "environment": ENV, "trend": None, "atr": 14}
FB_FAR = {**FB, "tp": "far", "min_rr": 1.5}
FB_PDHL = {**FB, "timeframes": ["H1"], "box": {"tf": "D1", "bars": 1, "min_atr": None, "max_atr": None},
           "max_hold_bars": 12}

FIB = {"impulse_tf": "H4", "trigger_tf": "H1", "swing": 2, "leg_bars": 30, "min_leg_atr": 3.0, "zone": [0.382, 0.618],
       "confluence_atr": 0.3, "confluence": ["zone", "ema"], "ema": 50,
       "trigger": {"pin_wick_body_ratio": 2.0, "pin_min_wick_range": 0.5, "doji_body_ratio": 0.1},
       "stoch": [14, 3, 3], "oversold": 20, "within": 3, "confirm": "stoch", "sl": "next_fib", "sl_buffer_atr": 0.2,
       "max_bars": 60, "atr": 14, "regime": ["trend"], "environment": ENV}
FIB_DAY = {**FIB, "impulse_tf": "H1", "trigger_tf": "M15"}

NEW_HIGH = {"max_bars": 10, "pullback_atr": 0.3, "buffer_atr": 0.05, "atr": 14}
ICHI_FILTER = {"trend_filter": {"tf": "H4", "method": "ichimoku", "fast": 50, "slow": 200}}
ICHI = {"fn": "ichimoku", "periods": [9, 26, 52], "sl_buffer_atr": 0.2, "min_sl_atr": 1.0, "max_sl_atr": 3.0,
        "trail": False, "learning": None, "max_positions": 1, "atr": 14}
CAM = {"tf": "H1", "breakout": True, "fade": True, "break_atr": 0.1, "sl_buffer_atr": 0.2, "min_rr": 1.0,
       "max_hold_bars": 8, "risk_mult": 0.5, "fade_regime": ["range"], "environment": ENV, "atr": 14}
HARM = {"timeframes": ["H4"], "swing": {"H4": 3}, "tol": 0.05, "sl_atr": 0.5, "max_bars": 20, "max_hold_bars": 30,
        "risk_mult": 0.5, "atr": 14}
HARM_DAY = {**HARM, "timeframes": ["H1"], "swing": {"H1": 3}}
VOL_EXIT = {"period": 20, "width": 2.0, "ratio": 0.8, "min_bars": 3}
REV_HALF = {"kinds": ["double_top", "double_bottom", "head_shoulders", "inv_head_shoulders"],
            "trade": {"sl_mode": "half", "tp_mode": "height"}}


def _groups(base: str, *extra: str) -> dict:
    """Suất riêng + giới hạn 1 lệnh cho các nhóm lệnh ngắn."""
    groups = (["reversal"] if base == SWING else []) + list(extra)
    return {"separate_groups": groups, "group_limits": {g: 1 for g in groups}}


def _add(base: str, trigger: str, key: str, cfg: dict, *groups: str) -> dict:
    trig = (SWING_TRIG if base == SWING else DAY_TRIG) + [trigger]
    return {"triggers": trig, key: cfg, **_groups(base, *groups), **MEASURE}


def _only(trigger: str, key: str, cfg: dict, *groups: str) -> dict:
    """Chỉ một loại điểm vào (đo riêng), không học kinh nghiệm."""
    return {"triggers": [trigger], key: cfg, "learning": None, "separate_groups": list(groups),
            "group_limits": {g: 1 for g in groups}, **MEASURE}


EXPERIMENTS: dict[str, dict] = {
    # ---- gốc (live) ----
    "base_swing": {"method": SWING, "title": "Swing gốc (live)"},
    "base_day": {"method": DAY, "title": "Scalp gốc (live)"},
    # ---- T0: đo, không đổi quy tắc ----
    "t0_swing": {"method": SWING, "title": "T0 swing (ghi môi trường + Q)", "overrides": MEASURE},
    "t0_day": {"method": DAY, "title": "T0 scalp (ghi môi trường + Q)", "overrides": MEASURE},
}

# ---- T1: rủi ro theo môi trường (× 1 / 1 / 0,5); độ nhạy: chặn hẳn khi đi ngang ----
for bot, tag in ((SWING, "swing"), (DAY, "day")):
    EXPERIMENTS[f"t1_{tag}"] = {"method": bot, "title": f"T1 {tag}: rủi ro ×0,5 khi đi ngang",
                                "overrides": {**MEASURE, "environment": {**ENV, "risk": {"range": 0.5}}}}
    EXPERIMENTS[f"t1_{tag}_block"] = {"method": bot, "title": f"T1 {tag}: chặn lệnh chính khi đi ngang",
                                      "overrides": {**MEASURE, "environment": {**ENV, "block": ["range"]}}}

# ---- T2: chất lượng cú phá Q1–Q4, áp khi đi ngang / mọi lúc ----
for bot, tag in ((SWING, "swing"), (DAY, "day")):
    for q in ("q1", "q2", "q3", "q4"):
        for when, wtag in ((["range"], "range"), ("always", "all")):
            EXPERIMENTS[f"t2_{tag}_{q}_{wtag}"] = {
                "method": bot, "title": f"T2 {tag}: {q} {'khi đi ngang' if wtag == 'range' else 'mọi lúc'}",
                "overrides": {**MEASURE, "break_quality": {"checks": [q], "when": when}}}

# ---- T3: đánh ngược phá vỡ sai (A2) ----
EXPERIMENTS.update({
    "t3_swing_mid": {"method": SWING, "title": "T3 swing + fade D1/H4, TP giữa hộp",
                     "overrides": _add(SWING, "false_break", "false_break", FB, "fade")},
    "t3_swing_far": {"method": SWING, "title": "T3 swing + fade D1/H4, TP biên đối diện",
                     "overrides": _add(SWING, "false_break", "false_break", FB_FAR, "fade")},
    "t3_swing_mid_with": {"method": SWING, "title": "T3 swing + fade D1/H4 thuận EMA, TP giữa",
                          "overrides": _add(SWING, "false_break", "false_break", {**FB, "trend": "with"}, "fade")},
    "t3_swing_far_with": {"method": SWING, "title": "T3 swing + fade D1/H4 thuận EMA, TP biên",
                          "overrides": _add(SWING, "false_break", "false_break", {**FB_FAR, "trend": "with"}, "fade")},
    "t3_only_mid": {"method": SWING, "title": "T3 chỉ fade D1/H4, TP giữa (đi ngang)",
                    "overrides": _only("false_break", "false_break", FB, "fade")},
    "t3_only_far": {"method": SWING, "title": "T3 chỉ fade D1/H4, TP biên (đi ngang)",
                    "overrides": _only("false_break", "false_break", FB_FAR, "fade")},
    "t3_only_mid_any": {"method": SWING, "title": "T3 chỉ fade D1/H4, TP giữa, MỌI môi trường",
                        "overrides": _only("false_break", "false_break", {**FB, "regime": None}, "fade")},
    "t3_day_pdhl_mid": {"method": DAY, "title": "T3 scalp + fade đỉnh/đáy ngày trước H1, TP giữa",
                        "overrides": _add(DAY, "false_break", "false_break", FB_PDHL, "fade")},
    "t3_day_pdhl_far": {"method": DAY, "title": "T3 scalp + fade đỉnh/đáy ngày trước H1, TP biên",
                        "overrides": _add(DAY, "false_break", "false_break", {**FB_PDHL, "tp": "far", "min_rr": 1.5},
                                          "fade")},
    "t3_day_box20": {"method": DAY, "title": "T3 scalp + fade hộp 20 ngày ở H1, TP giữa",
                     "overrides": _add(DAY, "false_break", "false_break", {**FB, "timeframes": ["H1"],
                                                                           "max_hold_bars": 12}, "fade")},
    "t3_only_pdhl_mid": {"method": DAY, "title": "T3 chỉ fade đỉnh/đáy ngày trước H1, TP giữa",
                         "overrides": _only("false_break", "false_break", FB_PDHL, "fade")},
    "t3_only_pdhl_any": {"method": DAY, "title": "T3 chỉ fade đỉnh/đáy ngày trước H1, MỌI môi trường",
                         "overrides": _only("false_break", "false_break", {**FB_PDHL, "regime": None}, "fade")},
})

# ---- T4: hồi Fibo hợp lưu (A1) ----
EXPERIMENTS.update({
    "t4_swing_next": {"method": SWING, "title": "T4 swing + hồi Fibo H4→H1, SL Fibo kế tiếp",
                      "overrides": _add(SWING, "fib_pullback", "fib_pullback", FIB)},
    "t4_swing_impulse": {"method": SWING, "title": "T4 swing + hồi Fibo H4→H1, SL gốc nhịp",
                         "overrides": _add(SWING, "fib_pullback", "fib_pullback", {**FIB, "sl": "impulse"})},
    "t4_swing_div": {"method": SWING, "title": "T4 swing + hồi Fibo, xác nhận phân kỳ ẩn",
                     "overrides": _add(SWING, "fib_pullback", "fib_pullback", {**FIB, "confirm": "divergence"})},
    "t4_swing_any": {"method": SWING, "title": "T4 swing + hồi Fibo, mọi môi trường",
                     "overrides": _add(SWING, "fib_pullback", "fib_pullback", {**FIB, "regime": None})},
    "t4_day_next": {"method": DAY, "title": "T4 scalp + hồi Fibo H1→M15, SL Fibo kế tiếp",
                    "overrides": _add(DAY, "fib_pullback", "fib_pullback", FIB_DAY)},
    "t4_day_impulse": {"method": DAY, "title": "T4 scalp + hồi Fibo H1→M15, SL gốc nhịp",
                       "overrides": _add(DAY, "fib_pullback", "fib_pullback", {**FIB_DAY, "sl": "impulse"})},
    "t4_only_swing": {"method": SWING, "title": "T4 chỉ hồi Fibo H4→H1 (không học)",
                      "overrides": {**_only("fib_pullback", "fib_pullback", {**FIB, "regime": None}),
                                    "max_positions": 3}},
    "t4_only_day": {"method": DAY, "title": "T4 chỉ hồi Fibo H1→M15 (không học)",
                    "overrides": {**_only("fib_pullback", "fib_pullback", {**FIB_DAY, "regime": None}),
                                  "max_positions": 3}},
})

# ---- T5: vào khi vượt đỉnh mới sau nhịp hồi ----
EXPERIMENTS.update({
    "t5_swing": {"method": SWING, "title": "T5 swing: vào khi vượt đỉnh sau nhịp hồi",
                 "overrides": {**MEASURE, "breakout_entry": NEW_HIGH}},
    "t5_day": {"method": DAY, "title": "T5 scalp: vào khi vượt đỉnh sau nhịp hồi",
               "overrides": {**MEASURE, "breakout_entry": NEW_HIGH}},
})

# ---- T6: Ichimoku ----
EXPERIMENTS.update({
    "t6_swing_filter": {"method": SWING, "title": "T6 swing: lọc chiều Ichimoku H4 thay EMA",
                        "overrides": {**MEASURE, **ICHI_FILTER}},
    "t6_day_filter": {"method": DAY, "title": "T6 scalp: lọc chiều Ichimoku H4 thay EMA",
                      "overrides": {**MEASURE, **ICHI_FILTER}},
    "t6_ichi_d1": {"method": SWING, "title": "T6 Ichimoku D1 đứng riêng (thoát khi cắt ngược)",
                   "overrides": {**ICHI, "tf": "D1"}},
    "t6_ichi_h4": {"method": SWING, "title": "T6 Ichimoku H4 đứng riêng (thoát khi cắt ngược)",
                   "overrides": {**ICHI, "tf": "H4"}},
    "t6_ichi_d1_trail": {"method": SWING, "title": "T6 Ichimoku D1 + gồng đỉnh/đáy",
                         "overrides": {**ICHI, "tf": "D1", "trail": True}},
    "t6_ichi_h4_trail": {"method": SWING, "title": "T6 Ichimoku H4 + gồng đỉnh/đáy",
                         "overrides": {**ICHI, "tf": "H4", "trail": True}},
})

# ---- T7: đảo chiều tại vùng mạnh, SL giữa mô hình ----
EXPERIMENTS["t7_swing_half"] = {"method": SWING, "title": "T7 swing + đảo chiều SL giữa mô hình, TP chiều cao",
                                "overrides": {**MEASURE, "reversal": REV_HALF}}

# ---- T8: Camarilla, pivot, Harmonic, thoát khi biến động lắng ----
EXPERIMENTS.update({
    "t8_day_cam": {"method": DAY, "title": "T8 scalp + Camarilla (phá H4/L4 + fade H3/L3)",
                   "overrides": _add(DAY, "camarilla", "camarilla", CAM, "fade")},
    "t8_day_cam_break": {"method": DAY, "title": "T8 scalp + Camarilla chỉ phá H4/L4",
                         "overrides": _add(DAY, "camarilla", "camarilla", {**CAM, "fade": False})},
    "t8_day_cam_fade": {"method": DAY, "title": "T8 scalp + Camarilla chỉ fade H3/L3",
                        "overrides": _add(DAY, "camarilla", "camarilla", {**CAM, "breakout": False}, "fade")},
    "t8_only_cam": {"method": DAY, "title": "T8 chỉ Camarilla H1 (không học)",
                    "overrides": {**_only("camarilla", "camarilla", CAM, "fade"), "trend_strength": None}},
    "t8_day_pivot": {"method": DAY, "title": "T8 scalp: chỉ BUY trên PP / SELL dưới PP",
                     "overrides": {**MEASURE, "pivot_sentiment": True}},
    "t8_swing_pivot": {"method": SWING, "title": "T8 swing: chỉ BUY trên PP / SELL dưới PP",
                       "overrides": {**MEASURE, "pivot_sentiment": True}},
    "t8_swing_harm": {"method": SWING, "title": "T8 swing + Harmonic H4",
                      "overrides": _add(SWING, "harmonic", "harmonic", HARM, "harmonic")},
    "t8_day_harm": {"method": DAY, "title": "T8 scalp + Harmonic H1",
                    "overrides": _add(DAY, "harmonic", "harmonic", HARM_DAY, "harmonic")},
    "t8_only_harm_h4": {"method": SWING, "title": "T8 chỉ Harmonic H4 (thuận EMA, không học)",
                        "overrides": _only("harmonic", "harmonic", HARM, "harmonic")},
    "t8_only_harm_h1": {"method": DAY, "title": "T8 chỉ Harmonic H1 (thuận EMA, không học)",
                        "overrides": {**_only("harmonic", "harmonic", HARM_DAY, "harmonic"), "trend_strength": None}},
    "t8_swing_volexit": {"method": SWING, "title": "T8 swing: thoát khi biến động lắng",
                         "overrides": {**MEASURE, "vol_exit": VOL_EXIT}},
    "t8_day_volexit": {"method": DAY, "title": "T8 scalp: thoát khi biến động lắng",
                       "overrides": {**MEASURE, "vol_exit": VOL_EXIT}},
})

# Harmonic XABCD thật (Gartley/Dơi/Bướm/Cua, bỏ ABCD vốn chiếm ~95% tín hiệu) trên H4 + H1
EXPERIMENTS["t8_only_harm_x"] = {
    "method": SWING, "title": "T8 chỉ Harmonic XABCD H4+H1 (không ABCD, không học)",
    "overrides": _only("harmonic", "harmonic", {**HARM, "timeframes": ["H4", "H1"], "swing": {"H4": 3, "H1": 3},
                                                "kinds": ["gartley", "bat", "butterfly", "crab"]}, "harmonic")}

# ---- ONE-MT: gộp các thành phần đạt tiêu chí riêng (mục 8) ----
ICHI_GROUP = {"periods": [9, 26, 52], "sl_buffer_atr": 0.2, "min_sl_atr": 1.0, "max_sl_atr": 3.0, "trail": False,
              "atr": 14}
EXPERIMENTS.update({
    "mt_swing_ichi_h4": {"method": SWING, "title": "ONE-MT swing: + Ichimoku H4 (nhóm riêng)",
                         "overrides": _add(SWING, "ichimoku", "ichimoku", {**ICHI_GROUP, "tf": "H4"}, "ichimoku")},
    "mt_swing_ichi_d1": {"method": SWING, "title": "ONE-MT swing: + Ichimoku D1 (nhóm riêng)",
                         "overrides": _add(SWING, "ichimoku", "ichimoku", {**ICHI_GROUP, "tf": "D1"}, "ichimoku")},
    "mt_day_fib": {"method": DAY, "title": "ONE-MT scalp: + hồi Fibo H1→M15 (= t4_day_next)",
                   "overrides": _add(DAY, "fib_pullback", "fib_pullback", FIB_DAY)},
    "mt_day": {"method": DAY, "title": "ONE-MT scalp: + hồi Fibo H1→M15 + lọc pivot PP",
               "overrides": {**_add(DAY, "fib_pullback", "fib_pullback", FIB_DAY), "pivot_sentiment": True}},
})
# ---- Hợp lưu C0–C2 (docs/knowledge/confluence.md, định trước 2026-12-10) ----
FACTORS = {"tf": "H4", "atr": 14, "tol_atr": 0.3, "families": ["zone", "fib", "ema", "tl", "round", "fvg"],
           "fib": {"swing": 2, "leg_bars": 30, "min_leg_atr": 3.0}, "ema": 50, "round": 50,
           "tl": {"swing": 3, "min_touches": 3, "touch_tol_atr": 0.3, "channel_min_touches": 2, "max_pivots": 8,
                  "break_atr": 0.2},
           "fvg": {"min_size_atr": 0.3, "body_atr": 1.0, "max_age": 50}}
FACTORS_DAY = {**FACTORS, "tf": "H1"}
MTF = {"tfs": ["D1", "H4", "H1"], "fast": 50, "slow": 200, "mode": "measure"}
LIVE_TRIG = {SWING: SWING_TRIG + ["ichimoku"], DAY: DAY_TRIG}  # trigger bot live (swing có Ichimoku từ 2026-12-09)
CONF_ENTRY = {"factors": FACTORS, "trigger_tf": "H1", "min_families": 3, "touch_atr": 0.2, "sl_buffer_atr": 0.2,
              "max_sl_atr": 2.0, "cooldown_bars": 10, "candles": ["engulfing", "pin_bar"],
              "trigger": {"pin_wick_body_ratio": 2.0, "pin_min_wick_range": 0.5, "doji_body_ratio": 0.1}}
CONF_ENTRY_DAY = {**CONF_ENTRY, "factors": FACTORS_DAY, "trigger_tf": "M15"}
for bot, tag, fac, entry in ((SWING, "swing", FACTORS, CONF_ENTRY), (DAY, "day", FACTORS_DAY, CONF_ENTRY_DAY)):
    conf = {"factors": fac, "mtf": MTF}
    EXPERIMENTS.update({
        f"c0_{tag}": {"method": bot, "title": f"C0 {tag}: đo hợp lưu (không đổi quy tắc)",
                      "overrides": {"confluence": conf}},
        f"c1_{tag}_tl": {"method": bot, "title": f"C1a {tag}: bật trendline cần ≥ 1 loại mức trùng",
                         "overrides": {"confluence": {**conf, "require": {"tl_bounce": 1}}}},
        f"c1_{tag}_pat": {"method": bot, "title": f"C1b {tag}: phá mẫu hình cần cạnh trùng ≥ 1 loại mức",
                          "overrides": {"confluence": {**conf, "require": {"patterns": 1}}}},
        f"c1_{tag}_mtf": {"method": bot, "title": f"C1c {tag}: chỉ vào khi D1/H4/H1 đồng thuận",
                          "overrides": {"confluence": {**conf, "mtf": {**MTF, "mode": "block"}}}},
        f"c1_{tag}_mtf_risk": {"method": bot, "title": f"C1c {tag}: không đồng thuận → rủi ro ×0,5",
                               "overrides": {"confluence": {**conf, "mtf": {**MTF, "mode": "risk", "risk": 0.5}}}},
        f"c2_only_{tag}": {"method": bot, "title": f"C2 chỉ vùng hợp lưu ≥ 3 loại {fac['tf']}→{entry['trigger_tf']}",
                           "overrides": {**_only("confluence", "confluence_entry", entry), "max_positions": 3}},
        f"c2_only_{tag}_2": {"method": bot, "title": f"C2 chỉ vùng hợp lưu ≥ 2 loại {fac['tf']}→{entry['trigger_tf']}",
                             "overrides": {**_only("confluence", "confluence_entry", {**entry, "min_families": 2}),
                                           "max_positions": 3}},
        f"c2_{tag}": {"method": bot, "title": f"C2 {tag} + vùng hợp lưu ≥ 3 loại",  # giữ trigger + nhóm riêng của bot live
                      "overrides": {"triggers": LIVE_TRIG[bot] + ["confluence"], "confluence_entry": entry,
                                    "confluence": conf}},
    })

EXPERIMENTS["t8_only_cam_break"] = {
    "method": DAY, "title": "T8 chỉ Camarilla phá H4/L4 H1 (qua lọc bot, không học)",
    "overrides": {**_only("camarilla", "camarilla", {**CAM, "fade": False}), "trend_strength": None}}

# ---- Vùng S/R quan trọng trong phương pháp (người dùng 2026-12-13; đo vùng: docs/reports/zone-strength.md) ----
# Định trước khi chạy: cùng tiêu chí bộ hợp lưu — E > 0 cả hai nửa; tổng R ≥ gốc và DD R ≤ 1,1 × gốc, hoặc ít năm lỗ
# hơn mà tổng R giảm ≤ 10 %. Lọc áp cho MỌI sổ vùng của bot: `sr` (lọc khoảng trống tới vùng cản của lệnh chính),
# swing thêm `reversal.zones` (nén vào vùng + TP vùng kế tiếp của lệnh sóng) và `reversal.range.zones` (phá vùng đi ngang).
# Hai mức: đủ tiêu chí của lớp vẽ (bật ≥ 2 ATR & vắng ≥ 30 nến) và chỉ bật ≥ 2 ATR (vắng tính tại nến hiện tại chứ không
# phải lúc giá tới vùng; vùng W1 của bot có max_age 26 tuần < 30 nến nên tiêu chí vắng loại hết vùng W1).
IMPORTANT = {"depart_atr": 2.0, "away_bars": 30, "horizon": 20}


def _important(bot: str, imp: dict) -> dict:
    out = {"sr": {"important": imp}}
    if bot == SWING:
        out["reversal"] = {"zones": {"important": imp}, "range": {"zones": {"important": imp}}}
    return out


for tag, bot in (("swing", SWING), ("day", DAY)):
    EXPERIMENTS.update({
        f"imp_{tag}": {"method": bot, "title": f"{tag}: chỉ vùng S/R quan trọng (bật ≥ 2 ATR & vắng ≥ 30 nến)",
                       "overrides": _important(bot, IMPORTANT)},
        f"imp_{tag}_depart": {"method": bot, "title": f"{tag}: chỉ vùng S/R bật ≥ 2 ATR lúc hình thành",
                              "overrides": _important(bot, {**IMPORTANT, "away_bars": 0})},
    })

# ---- Điểm neo trendline / kênh: bỏ nến râu dài, thân quá bé (người dùng 2026-12-14, playbook.indicators.anchor_candles) ----
# Định trước khi chạy: cùng tiêu chí trên. Áp cho mọi đường bot dùng vào lệnh: cạnh mẫu hình (`patterns`: cờ, tam giác,
# kênh, neckline), bật trendline (`tl_bounce`), swing thêm trendline nén vào vùng (`reversal.squeeze.line`).
# Hai mức: chuẩn (râu phía điểm neo ≤ 50 % biên độ, thân ≥ 25 %) và nới (râu ≤ 60 %, thân ≥ 15 %).
ANCHOR = {"max_wick": 0.5, "min_body": 0.25}
ANCHOR_LOOSE = {"max_wick": 0.6, "min_body": 0.15}


def _anchor(bot: str, cfg: dict) -> dict:
    out = {"patterns": {"anchor": cfg}, "tl_bounce": {"anchor": cfg}}
    if bot == SWING:
        out["reversal"] = {"squeeze": {"line": {"anchor": cfg}}}
    return out


for tag, bot in (("swing", SWING), ("day", DAY)):
    EXPERIMENTS.update({
        f"anc_{tag}": {"method": bot, "title": f"{tag}: điểm neo bỏ nến râu > 50 % / thân < 25 %",
                       "overrides": _anchor(bot, ANCHOR)},
        f"anc_{tag}_loose": {"method": bot, "title": f"{tag}: điểm neo bỏ nến râu > 60 % / thân < 15 %",
                             "overrides": _anchor(bot, ANCHOR_LOOSE)},
    })

# ---- Rủi ro swing 5 % phần vốn bot (người dùng 2026-12-14, chỉ xem backtest; bot live giữ 10 %) ----
EXPERIMENTS.update({
    "base_swing_r5": {"method": SWING, "title": "swing: rủi ro 5 %/lệnh", "overrides": {"risk_pct": 5.0}},
    "anc_swing_r5": {"method": SWING, "title": "swing: điểm neo chuẩn + rủi ro 5 %/lệnh",
                     "overrides": {**_anchor(SWING, ANCHOR), "risk_pct": 5.0}},
})

# ---- Điểm neo chỉ cho bật trendline + neckline (người dùng 2026-12-14) ----
# Lựa chọn này rút ra từ chính kết quả anc_swing (tl_bounce@H4 +58R, neckline +51R; cờ/tam giác mất) → swing KHÔNG phải
# mẫu ngoài. Kiểm tra định trước: (1) cùng tiêu chí trên cho swing; (2) bot ngày (H1, không dùng khi chọn) làm mẫu kiểm
# tra — chỉ tin nếu bot ngày cũng đạt; (3) E > 0 và lợi thế giữ ở cả hai nửa.
def _anchor_sel(cfg: dict) -> dict:
    return {"tl_bounce": {"anchor": cfg}, "patterns": {"neck_anchor": cfg}}


EXPERIMENTS.update({
    "sel_swing": {"method": SWING, "title": "swing: điểm neo chỉ cho bật trendline + neckline",
                  "overrides": _anchor_sel(ANCHOR)},
    "sel_day": {"method": DAY, "title": "day: điểm neo chỉ cho bật trendline + neckline",
                "overrides": _anchor_sel(ANCHOR)},
})
