"""Bảng so sánh kết quả research/at_backtest.py với bot gốc theo tiêu chí định trước
(docs/knowledge/active-trading.md mục 8).

    .venv/Scripts/python.exe research/at_report.py [--period 2016-01-01|2026-11-27] [--md out.md]
    .venv/Scripts/python.exe research/at_report.py --dir run/conf --conf c0_swing,c0_day   # đo hợp lưu (C0)

- Thành phần đứng riêng (tên có `_only_`, `_ichi_`): ≥ 30 lệnh, E > 0 cả hai nửa, PF ≥ 1,2.
- Gộp vào bot: tổng R (theo rủi ro tiền) ≥ gốc và DD (R) ≤ 1,1 × gốc; hoặc ít năm lỗ hơn mà tổng R giảm ≤ 10%.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = {"one_swing_wave_tp": "base_swing", "one_day": "base_day"}
STANDALONE = ("_only_", "t6_ichi_")  # thí nghiệm đứng riêng (không gộp vào bot)
MIN_TRADES, MIN_PF, DD_TOL, R_TOL = 30, 1.2, 1.1, 0.9


def load(folder: Path) -> dict:
    out: dict = {}
    for f in sorted(folder.glob("*.json")):
        out.update(json.loads(f.read_text(encoding="utf-8")))
    return out


def standalone_ok(s: dict) -> bool:
    halves = (s.get("e_first"), s.get("e_second"))
    return s.get("trades", 0) >= MIN_TRADES and all(h is not None and h > 0 for h in halves) and s["pf"] >= MIN_PF


def combined_verdict(s: dict, base: dict) -> str:
    if not s.get("trades"):
        return "—"
    if (s["trades"], round(s["total_rw"], 6), round(s["dd_rw"], 6)) ==             (base["trades"], round(base["total_rw"], 6), round(base["dd_rw"], 6)):
        return "không đổi"
    better = s["total_rw"] >= base["total_rw"] and s["dd_rw"] <= DD_TOL * base["dd_rw"]
    years = s["losing_years"] < base["losing_years"] and s["total_rw"] >= R_TOL * base["total_rw"]
    return "ĐẠT" if better else ("ĐẠT (năm lỗ)" if years else "không")


def row(s: dict, base: dict | None) -> list[str]:
    if not s.get("trades"):
        return [s["name"], s["title"], "0"] + [""] * 10
    halves = "/".join("—" if v is None else f"{v:+.2f}" for v in (s["e_first"], s["e_second"]))
    if base is None:
        verdict, delta = "gốc", ""
    elif any(k in s["name"] for k in STANDALONE):
        verdict, delta = ("ĐẠT" if standalone_ok(s) else "không"), ""
    else:
        verdict = combined_verdict(s, base)
        delta = f"{s['total_rw'] - base['total_rw']:+.1f}"
    return [s["name"], s["title"], str(s["trades"]), f"{s['wr']:.0%}", f"{s['e']:+.2f}", f"{s['pf']:.2f}",
            f"{s['total_rw']:+.1f}", delta, f"{s['dd_rw']:.1f}", str(s["losing_years"]), halves,
            f"${s['final']:,.0f} (đáy ${s['low']:,.0f}, DD {s['dd_pct']:.0f}%)", verdict]


HEAD = ["Thí nghiệm", "Mô tả", "Lệnh", "WR", "E (R)", "PF", "Tổng R", "Δ gốc", "DD R", "Năm lỗ", "E nửa 1/2",
        "$100 →", "Tiêu chí"]


def table(results: dict, period: str) -> str:
    rows = [s for k, s in results.items() if k.endswith(period)]
    bases = {s["method"]: s for s in rows if s["name"] in BASE.values()}
    lines = []
    for method, base_name in BASE.items():
        group = sorted((s for s in rows if s["method"] == method), key=lambda s: (s["name"] != base_name, s["name"]))
        if not group:
            continue
        lines += [f"\n### {method}\n", "| " + " | ".join(HEAD) + " |", "|" + "---|" * len(HEAD)]
        lines += ["| " + " | ".join(row(s, bases.get(method) if s["name"] != base_name else None)) + " |"
                  for s in group]
    return "\n".join(lines)


def years(results: dict, period: str, names: list[str]) -> str:
    """Tổng R (theo rủi ro tiền) từng năm của các thí nghiệm."""
    rows = {s["name"]: s for k, s in results.items() if k.endswith(period) and s["name"] in names}
    all_years = sorted({int(y) for s in rows.values() for y in s.get("years_w", {})})
    lines = ["| Năm | " + " | ".join(n for n in names if n in rows) + " |", "|" + "---|" * (len(rows) + 1)]
    for y in all_years:
        cells = [f"{rows[n]['years_w'].get(str(y), rows[n]['years_w'].get(y, 0.0)):+.1f}" for n in names if n in rows]
        lines.append(f"| {y} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _cell(b: dict | None) -> str:
    if not b or not b.get("n"):
        return "—"
    halves = "/".join("—" if v is None else f"{v:+.2f}" for v in (b.get("e1"), b.get("e2")))
    return f"{b['e']:+.2f} ({b['n']}; {halves})"


def confluence(results: dict, period: str, names: list[str]) -> str:
    """E (số lệnh; E nửa 1/2) theo số loại mức trùng, đồng thuận khung, từng loại mức — cho mỗi nhóm lệnh được chấm."""
    lines = []
    for name in names:
        s = next((v for k, v in results.items() if k.endswith(period) and v["name"] == name), None)
        if s is None:
            continue
        groups = sorted({k.split(":")[0] for k in s.get("conf_n", {}) if k != "-"})
        for g in groups:
            lines += [f"\n#### {name} — {g}\n", "| Điều kiện | E (lệnh; nửa 1/2) |", "|---|---|"]
            for n in ("0", "1", "2", "3+"):
                lines.append(f"| {n} loại mức trùng | {_cell(s['conf_n'].get(f'{g}:{n}'))} |")
            for flag, text in (("yes", "D1/H4/H1 đồng thuận"), ("no", "không đồng thuận")):
                lines.append(f"| {text} | {_cell(s.get('conf_mtf', {}).get(f'{g}:{flag}'))} |")
            for fam, by_flag in s.get("conf_family", {}).items():
                lines.append(f"| có `{fam}` / không | {_cell(by_flag.get(f'{g}:yes'))} / {_cell(by_flag.get(f'{g}:no'))} |")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="run/at")
    ap.add_argument("--period", default="2016-01-01|2026-11-27")
    ap.add_argument("--md")
    ap.add_argument("--years", help="in bảng R từng năm cho các thí nghiệm này (phân cách bằng dấu phẩy)")
    ap.add_argument("--conf", help="in bảng đo hợp lưu (C0) cho các thí nghiệm này (phân cách bằng dấu phẩy)")
    args = ap.parse_args()
    results = load(ROOT / args.dir)
    if args.conf:
        text = confluence(results, args.period, args.conf.split(","))
    else:
        text = years(results, args.period, args.years.split(",")) if args.years else table(results, args.period)
    if args.md:
        (ROOT / args.md).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
