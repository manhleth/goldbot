"""Chỉ báo SMC cho chart (web/services/smc.py): chỉ hiển thị, không ảnh hưởng bot."""
import numpy as np
import pandas as pd
import yaml

from data.candles import resample
from structure.indicators import enrich
from structure.swings import Swing
from tests.conftest import ROOT, random_walk_m15
from web.services import smc

CFG = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
T0 = pd.Timestamp("2026-12-01", tz="UTC")


def _frame(rows, freq="1h"):
    """rows: (open, high, low, close); atr cố định 4."""
    t = pd.date_range(T0, periods=len(rows), freq=freq)
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"])
    return df.assign(time=t, close_time=t + pd.Timedelta(freq), atr=4.0)


def _swing(df, i, kind):
    return Swing(i, df["time"].iat[i], float(df["high" if kind == "high" else "low"].iat[i]), kind, i + 1)


def test_sweep_is_wick_through_and_close_back_break_is_not():
    df = _frame([(100, 101, 99, 100), (100, 110, 99, 105), (105, 106, 100, 101),
                 (101, 112, 100, 108), (108, 109, 104, 105), (105, 106, 90, 95), (95, 96, 85, 86)])
    high, low = _swing(df, 1, "high"), _swing(df, 2, "low")
    out = smc.sweeps(df, [high, low], lookback=10, limit=5)
    assert out == [{"direction": "SELL", "level": 110.0, "from": smc.ts(df["time"].iat[1]),
                    "time": smc.ts(df["time"].iat[3]), "extreme": 112.0}]   # đáy 100 bị đóng cửa phá → không phải quét


def test_equal_highs_status_follows_first_touch_after_second_top():
    df = _frame([(100, 101, 99, 100), (100, 110, 99, 105), (105, 106, 100, 101), (101, 110.2, 100, 104),
                 (104, 105, 101, 103), (103, 111, 102, 108)])
    tops = [_swing(df, 1, "high"), _swing(df, 3, "high")]
    [eq] = smc.equal_levels(df, tops, tol_atr=0.1)
    assert eq["kind"] == "EQH" and eq["level"] == 110.2 and eq["status"] == "swept"     # râu 111 rồi đóng 108
    assert smc.equal_levels(df, tops, tol_atr=0.01) == []                               # chênh 0.2 > 0.04


def test_nearest_each_side_keeps_closest_levels_and_zones_around_price():
    items = [{"level": 110.0}, {"level": 105.0}, {"low": 99.0, "high": 101.0}, {"level": 95.0}, {"low": 90.0, "high": 92.0}]
    assert smc.nearest_each_side(items, 100.0, 1) == [{"low": 99.0, "high": 101.0}, {"level": 105.0}, {"level": 95.0}]


def test_payload_on_random_walk_has_consistent_dealing_range():
    m15 = enrich(random_walk_m15(days=40), CFG["structure"])
    frames = {"M15": m15, "H1": enrich(resample(m15, "H1"), CFG["structure"]),
              "D1": enrich(resample(m15, "D1"), CFG["structure"])}
    now = m15["close_time"].iat[-1]
    out = smc.smc_payload(frames, "H1", CFG["web"]["smc"], CFG["sessions"], now)
    assert {s["scope"] for s in out["structure"]} == {"swing"} and len(out["structure"]) <= 2   # internal: null
    assert {s["kind"] for s in out["structure"]} <= {"BOS", "CHOCH"}
    rng = out["range"]
    assert rng["bottom"]["price"] < rng["equilibrium"] < rng["top"]["price"]
    assert rng["bottom"]["price"] <= rng["ote"]["low"] < rng["ote"]["high"] <= rng["top"]["price"]
    names = {lv["name"] for lv in out["levels"]}
    assert {"PDH", "PDL", "Asia H", "Asia L"} <= names and "PWH" not in names     # không có khung W1
    assert all(np.isfinite(b["low"]) and b["low"] <= b["high"] for b in out["breakers"]) and len(out["breakers"]) <= 3
    assert all(e["status"] == "active" for e in out["equal"]) and len(out["equal"]) <= 3
    assert "Asia H" not in {lv["name"] for lv in smc.smc_payload(frames, "M15", {**CFG["web"]["smc"], "session_tfs": ["H1"]},
                                                                  CFG["sessions"], now)["levels"]}
    assert len(out["sweeps"]) <= CFG["web"]["smc"]["max_sweeps"]


def test_dealing_range_marks_strong_extreme_closed_through_as_broken():
    df = _frame([(100, 101, 99, 100), (100, 105, 99, 104), (104, 104.5, 96, 97), (97, 106, 96.5, 105.5),
                 (105.5, 108, 104, 107), (107, 107.5, 95, 95.5)])
    swing = _swing(df, 1, "high")
    brk = smc.StructureBreak(3, smc.Direction.BUY, swing.price, swing, "BOS")
    r = smc.dealing_range(df, [brk], [0.62, 0.79])
    assert r["bottom"] == {"price": 96.0, "time": smc.ts(df["time"].iat[2]), "label": "Strong Low"}
    assert r["top"]["price"] == 108.0 and r["top"]["label"] == "Weak High"
    assert r["broken"] is True                                                   # nến cuối đóng 95.5 < 96
    assert smc.dealing_range(df.iloc[:5], [brk], [0.62, 0.79])["broken"] is False
