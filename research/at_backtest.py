"""Backtest nghiên cứu các phương pháp rút từ bộ "Active Trading" (docs/knowledge/active-trading.md, mục 7–8).

Chạy nhiều cấu hình (bot gốc + biến thể) trong cùng một tiến trình: dùng chung dữ liệu, bộ nhớ đệm cho các bước tính
tín hiệu đắt (mẫu hình, trendline, vùng S/R, vĩ mô, lệnh sóng) và mô phỏng y như backtest chính
(playbook/runner.run_method): tài khoản cent, vốn riêng mỗi cấu hình, rủi ro % lãi kép theo cấu hình bot, chặn rủi ro
theo mốc vốn, lot tối đa, gồng `hold_tf`, học kinh nghiệm. In bảng tổng hợp và lưu JSON chi tiết; `--journal` ghi thêm
mỗi cấu hình thành một lần backtest trong journal backtest (xem trên giao diện như lần chạy thường, kèm chart lệnh).

    .venv/Scripts/python.exe research/at_backtest.py --only base_swing,base_day --out run/at/base.json [--journal]
"""
from __future__ import annotations

import argparse
import copy
import dataclasses
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from journal.db import Journal  # noqa: E402
from playbook import methods_unified as MU  # noqa: E402
from playbook import runner as R  # noqa: E402
from playbook.learning import gate, paper_trade  # noqa: E402
from playbook.portfolio import Limits, simulate  # noqa: E402
from playbook.simulator import OrderSimulator, Outcome  # noqa: E402
from research.experiments import EXPERIMENTS  # noqa: E402
from risk.sizing import capped, cent_account  # noqa: E402
from stats.metrics import summarize, wilson_interval  # noqa: E402

VARIANT = "hold_tf"
CENT = 0.01


# ---------- bộ nhớ đệm các bước tính tín hiệu đắt ----------

def _key(*parts) -> str:
    return json.dumps(parts, sort_keys=True, default=str)


def _memo(fn):
    cache: dict = {}

    def wrapper(data, *args, **kwargs):
        k = (id(data), _key(args, kwargs))
        if k not in cache:
            cache[k] = fn(data, *args, **kwargs)
        return cache[k]
    return wrapper


def install_cache() -> None:
    """Thay các hàm đắt trong methods_unified bằng bản nhớ kết quả theo tham số (dữ liệu không đổi trong tiến trình)."""
    for name in ("patterns", "tl_bounce", "build_book", "macro_series", "reversal_signals", "tl_retest"):
        setattr(MU, name, _memo(getattr(MU, name)))
    for name in getattr(MU, "MEMO_EXTRA", ()):  # hàm tín hiệu mới đăng ký thêm
        setattr(MU, name, _memo(getattr(MU, name)))


def deep_merge(base: dict, extra: dict | None) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and not v.get("__replace__"):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = {a: b for a, b in v.items() if a != "__replace__"} if isinstance(v, dict) else copy.deepcopy(v)
    return out


# ---------- chạy một cấu hình ----------

@dataclasses.dataclass
class Market:
    cfg: dict
    pb: dict
    data: object
    bars: object
    spec: object
    trails: dict


def load(cfg_path: Path) -> Market:
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    pb = R.load_playbook(ROOT / "playbook.yaml")
    data_path = Path(cfg["data"]["cache_dir"]) / f"{cfg['symbol']}_M15_long.csv"
    data, bars, spec = R.load_market(cfg, "M15", ROOT / data_path)
    v = pb["variants"][VARIANT]
    trails = {R.trail_key(VARIANT, tf): R.build_trail(data, bars, {**v["trail"], "tf": tf})
              for tf in R.trail_tfs(v, data)}
    return Market(cfg, pb, data, bars, cent_account(spec, CENT), trails)


def params(m: Market, method: str, overrides: dict | None, capital: float) -> dict:
    p = deep_merge({**m.pb["common"], **m.pb["methods"][method]}, overrides)
    p["code"] = method  # giữ khoá lệnh của bot gốc → lớp học kinh nghiệm chấm như cũ
    p["initial_equity"], p["capital_share"] = float(capital), 1.0
    if p.get("max_lot"):
        p["max_lot"] = p["max_lot"] / CENT  # lot thường → lot cent (như runner.run_playbook với --cent)
    return p


def run(m: Market, method: str, overrides: dict | None, start: pd.Timestamp, end: pd.Timestamp,
        capital: float = 100.0) -> tuple[list[Outcome], list[Outcome], dict]:
    p = params(m, method, overrides, capital)
    v = m.pb["variants"][VARIANT]
    signals = R.METHODS[p.get("fn", method)](m.data, p)
    history = R.apply_variant([o for o in signals.orders if o.time < end], v, VARIANT)
    orders = [o for o in history if o.time >= start]
    spec = capped(m.spec, p.get("max_lot"))
    sim = OrderSimulator(m.bars, spec, p["risk_per_trade_money"], m.cfg["backtest"]["slippage_points"], signals.events,
                         m.trails, bool(p.get("min_lot_fallback")))
    rejected: list[Outcome] = []
    if p.get("learning"):
        experience = paper_trade(history, sim)
        orders, gated = gate(orders, experience, p["learning"])
        rejected += gated
    outcomes = simulate(orders, sim, Limits.from_params(p), spec, m.cfg["sessions"])
    return [o for o in outcomes if o.status == "filled"], outcomes + rejected, p


# ---------- thống kê ----------

def group_of(o: Outcome) -> str:
    return o.order.meta.get("group") or "main"


def cls_of(o: Outcome) -> str:
    return o.order.key.split(":")[1] if o.order.key.count(":") >= 1 else "?"


def env_of(o: Outcome) -> str:
    return o.order.meta.get("env", {}).get("state", "?") if isinstance(o.order.meta.get("env"), dict) else "?"


def _align(o: Outcome, key: str) -> str:
    """fan/dbb của môi trường D1 so với chiều lệnh: thuận / ngược / không."""
    env = o.order.meta.get("env")
    if not isinstance(env, dict) or not env.get(key):
        return "none"
    return "with" if env[key] * int(o.order.direction) > 0 else "against"


def _quality(rows: list[Outcome]) -> dict:
    """Mỗi điều kiện Q1–Q4: kết quả lệnh đạt / không đạt (chỉ lệnh có meta q)."""
    marked = [o for o in rows if isinstance(o.order.meta.get("q"), dict)]
    out = {}
    for q in ("q1", "q2", "q3", "q4"):
        for flag in (True, False):
            r = np.array([o.r_multiple() for o in marked if o.order.meta["q"].get(q) is flag])
            out[f"{q}_{'pass' if flag else 'fail'}"] = _block(r)
    return out


FAMILIES = ("zone", "fib", "ema", "tl", "round", "fvg")


def _conf(o: Outcome) -> dict | None:
    c = o.order.meta.get("conf")
    return c if isinstance(c, dict) else None


def _conf_bucket(o: Outcome) -> str:
    """Nhóm lệnh hợp lưu + số loại mức trùng (0 / 1 / 2 / 3+), '-' nếu lệnh không được chấm."""
    c = _conf(o)
    return "-" if c is None else f"{c['group']}:{min(c['n'], 3)}{'+' if c['n'] >= 3 else ''}"


def _block(r: np.ndarray) -> dict:
    if not len(r):
        return {"n": 0}
    s = summarize(r)
    return {"n": int(len(r)), "wr": s["winrate"], "e": s["expectancy_r"], "pf": s["profit_factor"],
            "total": s["total_r"], "dd_r": s["max_dd_r"]}


def stats(filled: list[Outcome], p: dict, spec, start: pd.Timestamp, end: pd.Timestamp) -> dict:
    rows = sorted(filled, key=lambda o: o.end)
    if not rows:
        return {"trades": 0}
    r = np.array([o.r_multiple() for o in rows])
    rw = np.array([o.r_multiple() * o.order.risk_scale for o in rows])  # R theo rủi ro tiền thực của lệnh
    pnl = np.array([spec.money(o.price_pnl(), 1.0) for o in rows])
    equity = p["initial_equity"] + np.cumsum(pnl)
    peak = np.maximum.accumulate(np.concatenate([[p["initial_equity"]], equity]))[1:]
    dd_pct = float(((peak - equity) / peak).max() * 100)
    entry = pd.DatetimeIndex([o.entry_time for o in rows])
    s = summarize(r)
    lo, hi = wilson_interval(s["wins"], s["trades"])
    years = defaultdict(float)
    years_w = defaultdict(float)
    for t, x, xw in zip(entry, r, rw):
        years[int(t.year)] += float(x)
        years_w[int(t.year)] += float(xw)
    mid = start + (end - start) / 2
    first, second = r[entry < mid], r[entry >= mid]

    def by(f) -> dict:
        """Kết quả theo nhóm f(lệnh), kèm E từng nửa giai đoạn (e1/e2)."""
        out = {}
        for k in sorted({f(x) for x in rows}):
            sel = [x for x in rows if f(x) == k]
            rk = np.array([x.r_multiple() for x in sel])
            early = np.array([x.entry_time < mid for x in sel])
            out[k] = {**_block(rk), "e1": float(rk[early].mean()) if early.any() else None,
                      "e2": float(rk[~early].mean()) if (~early).any() else None}
        return out
    low = float(equity.min()) if len(equity) else p["initial_equity"]
    return {
        "trades": int(len(r)), "wr": s["winrate"], "wr_lo": lo, "wr_hi": hi, "e": s["expectancy_r"],
        "pf": s["profit_factor"], "total_r": s["total_r"], "dd_r": s["max_dd_r"], "total_rw": float(rw.sum()),
        "dd_rw": float(np.max(np.maximum.accumulate(np.concatenate([[0.0], np.cumsum(rw)]))[1:] - np.cumsum(rw))),
        "final": float(equity[-1]), "low": low, "dd_pct": dd_pct, "streak": s["longest_losing_streak"],
        "e_first": float(first.mean()) if len(first) else None, "e_second": float(second.mean()) if len(second) else None,
        "years": dict(sorted(years.items())), "years_w": dict(sorted(years_w.items())),
        "losing_years": int(sum(1 for v in years_w.values() if v < 0)),
        "groups": by(group_of), "classes": by(cls_of), "env": by(env_of),
        "env_main": {k: _block(np.array([x.r_multiple() for x in rows if group_of(x) == "main" and env_of(x) == k]))
                     for k in ("trend", "transition", "range")},
        "fan": by(lambda x: _align(x, "fan")), "dbb": by(lambda x: _align(x, "dbb")), "quality": _quality(rows),
        "conf_n": by(_conf_bucket),
        "conf_mtf": by(lambda x: "-" if _conf(x) is None or "mtf" not in _conf(x)
                       else f"{_conf(x)['group']}:{'yes' if _conf(x)['mtf'] else 'no'}"),
        "conf_family": {f: by(lambda x, f=f: "-" if _conf(x) is None
                              else f"{_conf(x)['group']}:{'yes' if f in _conf(x)['families'] else 'no'}")
                        for f in FAMILIES},
    }


def skipped(outcomes: list[Outcome]) -> dict:
    out = defaultdict(int)
    for o in outcomes:
        if o.status != "filled":
            out[o.reason or o.status] += 1
    return dict(out)


def fmt(name: str, s: dict) -> str:
    if not s.get("trades"):
        return f"{name:34s} 0 lệnh"
    pf = s["pf"]
    halves = "/".join("—" if v is None else f"{v:+.2f}" for v in (s["e_first"], s["e_second"]))
    return (f"{name:34s} {s['trades']:4d} lệnh WR {s['wr']:.0%} E {s['e']:+.3f}R PF {pf:.2f} tổng {s['total_r']:+7.1f}R "
            f"(theo rủi ro {s['total_rw']:+7.1f}R, DD {s['dd_rw']:.1f}R) $100→${s['final']:,.0f} đáy ${s['low']:,.0f} "
            f"DD {s['dd_pct']:.1f}% năm lỗ {s['losing_years']} nửa {halves}")


def save_to_journal(journal: Journal, m: Market, name: str, exp: dict, p: dict, outcomes: list[Outcome],
                    start: str, end: str, capital: float) -> str:
    """Ghi một cấu hình thành lần backtest trên giao diện; method = bot gốc để giao diện vẽ vùng S/R / trendline."""
    title = f"AT · {exp['title']} [vốn {capital:g}$, cent]"
    run_id, _ = R.save_run(journal, m.cfg, p, m.pb["variants"][VARIANT], m.data, capped(m.spec, p.get("max_lot")),
                           outcomes, {"start": start, "end": end, "method": exp["method"], "title": title, "base": "M15",
                                      "variant": VARIANT, "experiment": name})
    return run_id


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="danh sách tên thí nghiệm (mặc định: tất cả)")
    ap.add_argument("--from", dest="start", default="2016-01-01")
    ap.add_argument("--to", dest="end", default="2026-11-27")
    ap.add_argument("--capital", type=float, default=100.0)
    ap.add_argument("--out", default="run/at/results.json")
    ap.add_argument("--journal", action="store_true", help="ghi mỗi cấu hình thành một lần backtest trên giao diện")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # in tiếng Việt cả khi console là cp1252
    install_cache()
    t0 = time.time()
    m = load(ROOT / "config.yaml")
    print(f"Nạp dữ liệu {time.time() - t0:.0f}s", flush=True)
    start, end = pd.Timestamp(args.start, tz="UTC"), pd.Timestamp(args.end, tz="UTC")
    names = [n.strip() for n in args.only.split(",")] if args.only else list(EXPERIMENTS)
    out_path = ROOT / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    results = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    for name in names:
        exp = EXPERIMENTS[name]
        t1 = time.time()
        filled, outcomes, p = run(m, exp["method"], exp.get("overrides"), start, end, args.capital)
        s = stats(filled, p, capped(m.spec, p.get("max_lot")), start, end)
        s.update(name=name, title=exp["title"], method=exp["method"], start=args.start, end=args.end,
                 capital=args.capital, skipped=skipped(outcomes), seconds=round(time.time() - t1, 1))
        if args.journal:
            with Journal(m.cfg["journal"]["backtest_db"]) as journal:
                s["run_id"] = save_to_journal(journal, m, name, exp, p, outcomes, args.start, args.end, args.capital)
        results[f"{name}|{args.start}|{args.end}"] = s
        out_path.write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(fmt(name, s) + f"  [{s['seconds']:.0f}s]" + (f" run {s['run_id']}" if args.journal else ""), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
