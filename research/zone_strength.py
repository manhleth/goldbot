"""Vùng S/R của lớp vẽ có giữ giá không — theo khung và độ mạnh (số chạm + số lần thử).

Tiêu chí định trước (2026-12-11, trước khi xem kết quả):
- Vùng: đúng cách lớp vẽ dựng (`web.bot_overlays.sr` + `chart_sr`: đỉnh/đáy theo giá đóng cửa, gom ≤ `tol_atr` × ATR,
  ≥ `min_touches` chạm, `lookback`/`max_age` theo khung), nhân quả: tại nến k chỉ dùng swing đã xác nhận trước k.
- Lần giá tới vùng: nến k chạm vùng (cao ≥ mép dưới khi tới từ dưới / thấp ≤ mép trên khi tới từ trên) sau khi đã có nến
  đóng cửa rời vùng ≥ `tol_atr` × ATR ở phía đó (mỗi lượt tính một lần, như `sr_zones.zone_tests`).
- Kết quả trong `HORIZON` nến: GIỮ = giá đi ngược về phía tới ≥ `BOUNCE_ATR` × ATR tính từ mép gần, trước khi có nến đóng
  cửa qua mép xa; cùng nến cả hai → tính PHÁ (bảo thủ). Không cái nào → không giữ.
- Độ mạnh lúc tới = số chạm + số lần thử (râu xuyên mép xa ≥ `test_atr` × ATR rồi đóng cửa quay lại) tính tới nến k − 1.
- Đối chứng: cùng vùng dời ±`PLACEBO_ATR` × ATR (cùng độ dày, cùng độ mạnh gán theo vùng gốc).
- Giữ một nhóm (khung × độ mạnh) khi cận dưới Wilson 95 % của tỉ lệ GIỮ > tỉ lệ GIỮ đối chứng, VÀ tỉ lệ GIỮ > đối chứng
  ở cả hai nửa dữ liệu.
Kiểm tra độ vững (thêm sau lần chạy đầu, không đổi tiêu chí): `--clean` bỏ lần tới vùng đối chứng khi vùng đối chứng chồng
lên một vùng thật đang hiệu lực; `--basis wick` dựng vùng theo râu (cách bot vào lệnh dùng).

Theo phản ứng (`--by reaction`, người dùng 2026-12-13: vùng quan trọng = lúc hình thành giá bật mạnh, một thời gian sau
giá mới quay lại chạm; khung swing H4/D1/W1), định trước khi chạy:
- Độ bật lúc hình thành = khoảng giá rời vùng xa nhất (ATR của nến chạm) trong `HORIZON` nến sau mỗi lần chạm, lấy lần
  chạm bật mạnh nhất; chỉ dùng nến trước lần tới. Nhóm: < 1, 1–2, 2–3, ≥ 3 ATR.
- Thời gian quay lại = số nến từ lần cuối giá nằm trong vùng tới lần tới. Nhóm: < 10, 10–30, 30–100, ≥ 100 nến.
- Kết hợp định trước: (bật ≥ 1, quay lại ≥ 10), (≥ 2, ≥ 30), (≥ 3, ≥ 30), (≥ 2, ≥ 100), (≥ 3, ≥ 100).
- Đạt khi qua tiêu chí ở cả hai cách dựng đối chứng (dời ±2 ATR; và bỏ đối chứng chồng vùng thật). Vùng đối chứng mang
  độ bật của vùng gốc, thời gian quay lại tính theo chính vùng đối chứng.

Chạy: python research/zone_strength.py [--by strength|reaction] [--clean] [--basis wick] [--tfs H1,H4] [--out …]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.config import load_config  # noqa: E402
from data.history import load_csv  # noqa: E402
from playbook import indicators as ind  # noqa: E402
from playbook.sr_zones import _groups, pivot_prices, weekly  # noqa: E402

HORIZON = 20
BOUNCE_ATR = 1.0
PLACEBO_ATR = 2.0
BUCKETS = [(2, 2), (3, 3), (4, 4), (5, 6), (7, 99)]


def resample(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    g = df.set_index("time").resample(rule, label="left", closed="left")
    out = g.agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna(subset=["open"])
    return out.reset_index()


def frames(cache: Path) -> dict[str, pd.DataFrame]:
    m15 = load_csv(cache / "XAUUSD_M15_long.csv", "M15")
    h1 = load_csv(cache / "XAUUSD_H1_long.csv", "H1")
    d1 = load_csv(cache / "XAUUSD_D1_long.csv", "D1")
    return {"M15": m15[m15["time"] >= "2020-01-01"].reset_index(drop=True), "H1": h1, "H4": resample(h1, "4h"),
            "D1": d1, "W1": weekly(d1.assign(close_time=d1["time"] + pd.Timedelta(days=1)))}


def segments(df: pd.DataFrame, tc: dict, sr: dict, prices: np.ndarray, pivots: np.ndarray,
             atr: np.ndarray) -> tuple[dict[tuple, list[tuple[int, int]]], list[tuple[int, np.ndarray]]]:
    """(vùng (khoá = vị trí các lần chạm) → các đoạn nến [a, b) vùng có hiệu lực, [(a, mảng N×2 vùng hiệu lực từ nến a)]);
    dựng lại khi có swing mới xác nhận, swing ra khỏi lookback / vùng hết tuổi, và mỗi 10 nến (ATR đổi)."""
    n, swing, lookback, max_age = len(df), tc["swing"], tc["lookback"], tc.get("max_age")
    checks = set(range(0, n, 10)) | {int(s + swing + 1) for s in pivots} | {int(s + lookback + 2) for s in pivots}
    if max_age is not None:
        checks |= {int(s + max_age + 2) for s in pivots}
    checks = sorted(c for c in checks if 1 <= c < n) + [n]
    out: dict[tuple, list[tuple[int, int]]] = {}
    timeline = []
    for a, b in zip(checks[:-1], checks[1:]):
        k = a - 1  # nến đã đóng cuối cùng trước nến a
        if not np.isfinite(atr[k]):
            continue
        known = pivots[(pivots >= max(0, k - lookback)) & (pivots + swing <= k)]
        live = []
        for lo, hi, members in _groups(prices[known], known, sr["tol_atr"] * atr[k], sr["min_touches"]):
            if max_age is not None and k - max(members) > max_age:
                continue
            out.setdefault((tuple(members), float(lo), float(hi)), []).append((a, b))
            live.append((lo, hi))
        timeline.append((a, np.array(live, float).reshape(-1, 2)))
    return out, timeline


def overlaps_real(timeline: list[tuple[int, np.ndarray]], starts: np.ndarray, k: int, lo: float, hi: float) -> bool:
    """Khoảng [lo, hi] chồng lên một vùng thật đang hiệu lực ở nến k."""
    i = int(np.searchsorted(starts, k, side="right")) - 1
    if i < 0:
        return False
    zones = timeline[i][1]
    return bool(((zones[:, 0] <= hi) & (lo <= zones[:, 1])).any())


def visits(high, low, close, atr, lo, hi, first, segs, test_atr, away_atr):
    """(chỉ số các lần thử, các lần tới vùng (k, phía, số nến từ lần cuối giá nằm trong vùng)) — lần tới chỉ ghi trong
    các đoạn hiệu lực `segs`."""
    end = min(len(close), segs[-1][1])
    valid = np.zeros(end, bool)
    for a, b in segs:
        valid[a:b] = True
    side, armed_test, armed_visit, tests, arrivals, contact = 0, False, False, [], [], None
    for i in range(max(0, first - 50), end):
        a, c = atr[i], close[i]
        if not np.isfinite(a):
            continue
        reached = (side < 0 and high[i] >= lo) or (side > 0 and low[i] <= hi)
        if armed_visit and reached:
            if valid[i]:
                arrivals.append((i, side, i - contact if contact is not None else 10**6))
            armed_visit = False  # lượt tới vùng này đã ghi
        if high[i] >= lo and low[i] <= hi:
            contact = i
        if i > first and armed_test:  # giống hệt sr_zones.zone_tests
            if side < 0 and high[i] - hi >= test_atr * a and c <= hi:
                tests.append(i)
                armed_test = False
            elif side > 0 and lo - low[i] >= test_atr * a and c >= lo:
                tests.append(i)
                armed_test = False
        if c < lo or c > hi:
            new_side = -1 if c < lo else 1
            away = (lo - c if new_side < 0 else c - hi) >= away_atr * a
            armed_test = (armed_test and new_side == side) or away
            armed_visit = (armed_visit and new_side == side) or away
            side = new_side
    return tests, arrivals


def outcome(high, low, close, k, side, lo, hi, a) -> bool:
    """GIỮ: giá rời mép gần ≥ BOUNCE_ATR × ATR về phía tới trước khi đóng cửa qua mép xa (cùng nến → phá)."""
    for j in range(k, min(len(close), k + HORIZON)):
        broke = close[j] > hi if side < 0 else close[j] < lo
        if broke:
            return False
        if (side < 0 and low[j] <= lo - BOUNCE_ATR * a) or (side > 0 and high[j] >= hi + BOUNCE_ATR * a):
            return True
    return False


def departure(high, low, atr, is_high, members, lo, hi, k) -> float:
    """Độ bật lúc hình thành: giá rời vùng xa nhất (ATR nến chạm) trong HORIZON nến sau mỗi lần chạm, chỉ dùng nến < k."""
    best = 0.0
    for m in members:
        e = min(m + HORIZON, k - 1)
        if e <= m or not np.isfinite(atr[m]) or atr[m] <= 0:
            continue
        move = lo - low[m + 1:e + 1].min() if is_high[m] else high[m + 1:e + 1].max() - hi
        best = max(best, move / atr[m])
    return best


def events(df: pd.DataFrame, tc: dict, sr: dict) -> pd.DataFrame:
    """Mỗi lần tới vùng thật / đối chứng: thời gian, độ mạnh, độ bật lúc hình thành, thời gian quay lại, đối chứng?,
    đối chứng chồng vùng thật?, giữ?"""
    high, low, close = (df[c].to_numpy(float) for c in ("high", "low", "close"))
    atr = ind.atr(df, sr["atr"]).to_numpy(float)
    is_high, _, prices = pivot_prices(df, tc["swing"], sr["basis"])
    pivots = np.flatnonzero(np.isfinite(prices))
    rows = []
    zones, timeline = segments(df, tc, sr, prices, pivots, atr)
    starts = np.array([a for a, _ in timeline])
    for (members, lo, hi), segs in zones.items():
        first = members[0]
        tests, arrivals = visits(high, low, close, atr, lo, hi, first, segs, sr["test_atr"], sr["tol_atr"])
        tests = np.array(tests, int)
        for k, side, gap in arrivals:
            strength = len(members) + int((tests < k).sum())
            rows.append((df["time"].iat[k], strength, departure(high, low, atr, is_high, members, lo, hi, k), gap,
                         False, False, outcome(high, low, close, k, side, lo, hi, atr[k - 1])))
        width = hi - lo
        for shift in (-PLACEBO_ATR, PLACEBO_ATR):  # vùng đối chứng: dời theo ATR lúc vùng xuất hiện
            a0 = atr[segs[0][0] - 1]
            plo = lo + shift * a0
            _, fake = visits(high, low, close, atr, plo, plo + width, first, segs, sr["test_atr"], sr["tol_atr"])
            for k, side, gap in fake:
                strength = len(members) + int((tests < k).sum())
                rows.append((df["time"].iat[k], strength, departure(high, low, atr, is_high, members, lo, hi, k), gap,
                             True, overlaps_real(timeline, starts, k, plo, plo + width),
                             outcome(high, low, close, k, side, plo, plo + width, atr[k - 1])))
    return pd.DataFrame(rows, columns=["time", "strength", "depart", "gap", "placebo", "overlap", "hold"])


def wilson_low(k: int, n: int, z: float = 1.96) -> float:
    if n == 0:
        return float("nan")
    p = k / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def verdict(b: pd.DataFrame, mid: pd.Timestamp, clean: bool) -> dict:
    """Thật vs đối chứng trong nhóm `b` (đối chứng sạch nếu `clean`): tỉ lệ giữ, cận dưới Wilson, nửa đầu / sau, đạt?"""
    real, fake = b[~b["placebo"]], b[b["placebo"] & ~(b["overlap"] & clean)]
    halves = []
    for part_r, part_f in ((real[real["time"] < mid], fake[fake["time"] < mid]),
                           (real[real["time"] >= mid], fake[fake["time"] >= mid])):
        halves.append((part_r["hold"].mean() if len(part_r) else np.nan,
                       part_f["hold"].mean() if len(part_f) else np.nan))
    rate, base = real["hold"].mean(), fake["hold"].mean() if len(fake) else np.nan
    low = wilson_low(int(real["hold"].sum()), len(real))
    return {"n": len(real), "hold": rate, "wilson_low": low, "placebo_n": len(fake), "placebo": base,
            "half1": halves[0], "half2": halves[1], "keep": bool(low > base and all(h > p for h, p in halves))}


def strength_groups() -> list[tuple[str, object]]:
    return [(f"{a}" if a == b else f"{a}–{b if b < 99 else '+'}",
             lambda e, a=a, b=b: (e["strength"] >= a) & (e["strength"] <= b)) for a, b in BUCKETS]


def reaction_groups() -> list[tuple[str, object]]:
    deps = [(0, 1), (1, 2), (2, 3), (3, None)]
    gaps = [(1, 10), (10, 30), (30, 100), (100, None)]
    out = [(f"bật {a}–{b} ATR" if b else f"bật ≥ {a} ATR",
            lambda e, a=a, b=b: (e["depart"] >= a) & ((e["depart"] < b) if b else True)) for a, b in deps]
    out += [(f"quay lại {a}–{b} nến" if b else f"quay lại ≥ {a} nến",
             lambda e, a=a, b=b: (e["gap"] >= a) & ((e["gap"] < b) if b else True)) for a, b in gaps]
    out += [(f"bật ≥ {d} & quay lại ≥ {g}", lambda e, d=d, g=g: (e["depart"] >= d) & (e["gap"] >= g))
            for d, g in ((1, 10), (2, 30), (3, 30), (2, 100), (3, 100))]
    return out


def table(ev: pd.DataFrame, tf: str, groups: list[tuple[str, object]], clean: bool | None) -> list[dict]:
    """`clean` True/False = một cách dựng đối chứng; None = phải đạt ở cả hai (báo số của đối chứng sạch)."""
    mid = ev["time"].min() + (ev["time"].max() - ev["time"].min()) / 2
    out = []
    for label, mask in groups:
        b = ev[mask(ev)]
        if not (~b["placebo"]).any():
            continue
        if clean is None:
            v, plain = verdict(b, mid, True), verdict(b, mid, False)
            v = {**v, "placebo_plain": plain["placebo"], "keep": v["keep"] and plain["keep"]}
        else:
            v = verdict(b, mid, clean)
        out.append({"tf": tf, "group": label, **v})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    ap.add_argument("--clean", action="store_true", help="bỏ lần tới vùng đối chứng chồng lên vùng thật")
    ap.add_argument("--basis", default=None, help="wick | close (mặc định theo config)")
    ap.add_argument("--tfs", default=None, help="vd H1,H4 (mặc định mọi khung; --by reaction: H4,D1,W1)")
    ap.add_argument("--by", default="strength", choices=["strength", "reaction"])
    args = ap.parse_args()
    reaction = args.by == "reaction"
    tfs = args.tfs.split(",") if args.tfs else (["H4", "D1", "W1"] if reaction else None)
    cfg = load_config(Path("config.yaml"))
    oc = cfg["web"]["bot_overlays"]
    sr = {**oc["sr"], **({"basis": args.basis} if args.basis else {})}
    params = {**sr["timeframes"], **oc["chart_sr"]}
    rows = []
    for tf, df in frames(Path(cfg["data"]["cache_dir"])).items():
        if tfs and tf not in tfs:
            continue
        ev = events(df, params[tf], sr)
        rows += table(ev, tf, reaction_groups() if reaction else strength_groups(), None if reaction else args.clean)
        print(f"{tf}: {len(df)} nến, {int((~ev['placebo']).sum())} lần tới vùng", flush=True)
    res = pd.DataFrame(rows)
    pct = lambda x: f"{100 * x:.0f}%" if pd.notna(x) else "—"  # noqa: E731
    head = "Nhóm" if reaction else "Chạm + thử"
    extra = " Đối chứng ±2 ATR |" if reaction else ""
    lines = [f"| Khung | {head} | Lần tới | Giữ | Cận dưới 95% | Đối chứng{' sạch' if reaction else ''} |{extra} "
             "Nửa đầu (thật / đối chứng) | Nửa sau | Đạt? |", "|---|---|---|---|---|---|---|---|---|" + ("---|" if reaction else "")]
    for r in res.itertuples():
        plain = f" {pct(r.placebo_plain)} |" if reaction else ""
        lines.append(f"| {r.tf} | {r.group} | {r.n} | {pct(r.hold)} | {pct(r.wilson_low)} | {pct(r.placebo)} "
                     f"(n={r.placebo_n}) |{plain} {pct(r.half1[0])} / {pct(r.half1[1])} | {pct(r.half2[0])} / "
                     f"{pct(r.half2[1])} | {'có' if r.keep else 'không'} |")
    text = "\n".join(lines)
    print(text)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
