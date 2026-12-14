"""Kênh giá của lớp vẽ có giữ giá không — và "kênh thỏa mãn" (giá gọn trong kênh + phản ứng tốt ở cạnh) có hơn không.

Người dùng 2026-12-14: kênh H1 trên chart nhiễu, giá xuyên qua lại; "giữ giá trong vùng, có phản ứng tốt thì mới là một kênh
giá thỏa mãn". Tiêu chí định trước (viết trước khi chạy):
- Kênh: đúng cách lớp vẽ dựng (`web.bot_overlays.channels`: mẫu hình hai cạnh của bot swing + `channels.patterns`, dạng
  channel / wedge / triangle, mọi cách chọn cạnh `edge_pick`), nhân quả: kênh biết ở nến đóng `last` chỉ dùng nến ≤ last.
  Mỗi kênh (cặp cạnh) tính một lần, từ nến đầu tiên nó hợp lệ.
- Chất lượng lúc phát hiện (chỉ dùng nến trước khi phát hiện):
  · gọn (clean): râu xuyên cạnh xa nhất từ điểm đầu kênh ≤ `CLEAN_ATR` × ATR (đóng cửa vượt cạnh vốn đã bị loại);
  · phản ứng tốt (reacted): mọi đỉnh/đáy swing chạm cạnh (≤ zone_atr × ATR) sau đó đi ngược về trong kênh ≥ `BOUNCE_ATR`
    × ATR trong `HORIZON` nến (tính tới trước nến phát hiện);
  · thỏa mãn = gọn VÀ phản ứng tốt.
- Lần giá tới cạnh sau khi phát hiện (trong `FWD` nến, tới khi kênh bị phá = đóng cửa vượt một cạnh ≥ break_atr × ATR):
  râu chạm cạnh (≤ zone_atr × ATR) sau khi đã có nến đóng cửa cách cạnh > zone_atr × ATR phía trong.
  GIỮ = trong `HORIZON` nến kế tiếp giá đi ngược ≥ `BOUNCE_ATR` × ATR từ cạnh trước khi có nến đóng cửa vượt cạnh ≥
  break_atr × ATR (cùng nến cả hai → PHÁ, bảo thủ; nến chạm không tính bật).
- Đối chứng: cùng kênh dời ±`PLACEBO_ATR` × ATR (cùng dốc, cùng độ cao, mang nhãn chất lượng của kênh gốc), đo y hệt.
- Một nhóm (khung × chất lượng) ĐẠT khi ≥ 100 lần tới cạnh, cận dưới Wilson 95 % tỉ lệ GIỮ > tỉ lệ GIỮ đối chứng, VÀ tỉ
  lệ GIỮ > đối chứng ở cả hai nửa dữ liệu.
- Quyết định lớp vẽ: khung có nhóm "thỏa mãn" ĐẠT và tỉ lệ GIỮ cao hơn nhóm "tất cả" ≥ 5 điểm → chỉ vẽ kênh thỏa mãn;
  "tất cả" ĐẠT mà thỏa mãn không hơn → giữ như cũ; không nhóm nào ĐẠT → không vẽ kênh ở khung đó.

Chạy: python research/channel_quality.py [--tfs M15,H1,H4] [--out docs/reports/channel-quality.md]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import load_config  # noqa: E402
from playbook import line_events as LE  # noqa: E402
from playbook.runner import load_playbook  # noqa: E402
from research.zone_strength import frames, wilson_low  # noqa: E402
from web.services.bot_overlays import channel_params  # noqa: E402

RULES = LE.Rules(horizon=20, bounce_atr=1.0, fwd=30, clean_atr=0.3)
PLACEBO_ATR = 2.0
MIN_EVENTS = 100
GROUPS = ("all", "clean", "reacted", "satisfied")


def overlay_params(tf: str) -> tuple[dict, int, set[str]]:
    """Tham số kênh của lớp vẽ (như `bot_overlays.key_channels`) cho khung `tf`."""
    cfg = load_config(ROOT / "config.yaml")
    cc = cfg["web"]["bot_overlays"]["channels"]
    pb = load_playbook(ROOT / cfg["bot_common"]["playbook"])
    pc = pb["methods"][cfg["bots"]["swing"]["method"]]["patterns"]
    p, swing = channel_params(pc, cc, tf)
    return p, swing, set(cc["shapes"])


def events(df: pd.DataFrame, tf: str) -> tuple[pd.DataFrame, dict[str, int]]:
    p, swing, shapes = overlay_params(tf)
    px, chans = LE.channels(df, p, swing, shapes, p["window_bars"] + 1, RULES, measure=False)
    counts = {"all": len(chans), "clean": sum(c.clean for c in chans), "reacted": sum(c.reacted for c in chans),
              "satisfied": sum(c.clean and c.reacted for c in chans)}
    rows = []
    for ch in chans:
        labels = {"all": True, "clean": ch.clean, "reacted": ch.reacted, "satisfied": ch.clean and ch.reacted}
        for kind, shift in (("real", 0.0), ("placebo", PLACEBO_ATR * ch.atr), ("placebo", -PLACEBO_ATR * ch.atr)):
            touches, _, _ = LE.forward(px, ch.edges, ch.found, ch.tol, ch.brk, ch.atr, RULES, shift)
            rows += [{"time": df["time"].iat[t.index], "kind": kind, "hold": t.hold, "shape": ch.shape, **labels}
                     for t in touches]
    print(f"{tf}: {len(chans)} kênh, {sum(1 for r in rows if r['kind'] == 'real')} lần tới cạnh", flush=True)
    return pd.DataFrame(rows), counts


def verdict(ev: pd.DataFrame, mid: pd.Timestamp) -> dict:
    real, plac = ev[ev["kind"] == "real"], ev[ev["kind"] == "placebo"]
    n, k = len(real), int(real["hold"].sum())
    rate = k / n if n else float("nan")
    prate = plac["hold"].mean() if len(plac) else float("nan")
    halves = []
    for part in (ev[ev["time"] < mid], ev[ev["time"] >= mid]):
        r, q = part[part["kind"] == "real"]["hold"], part[part["kind"] == "placebo"]["hold"]
        halves.append((r.mean() if len(r) else float("nan"), q.mean() if len(q) else float("nan")))
    lo = wilson_low(k, n)
    ok = n >= MIN_EVENTS and lo > prate and all(r > q for r, q in halves)
    return {"n": n, "hold": rate, "wilson_low": lo, "placebo_n": len(plac), "placebo": prate, "halves": halves, "pass": ok}


def report(results: dict[str, dict[str, dict]], counts: dict[str, dict]) -> str:
    pct = lambda x: "—" if x != x else f"{100 * x:.1f} %"  # noqa: E731
    lines = ["| Khung | Nhóm | Kênh | Lần tới cạnh | GIỮ | Cận dưới 95 % | Đối chứng | Nửa 1: GIỮ / đối chứng | "
             "Nửa 2: GIỮ / đối chứng | Đạt |", "|---|---|---|---|---|---|---|---|---|---|"]
    for tf, groups in results.items():
        for g, v in groups.items():
            (h1, p1), (h2, p2) = v["halves"]
            lines.append(f"| {tf} | {g} | {counts[tf][g]} | {v['n']} | {pct(v['hold'])} | {pct(v['wilson_low'])} | "
                         f"{pct(v['placebo'])} | {pct(h1)} / {pct(p1)} | {pct(h2)} / {pct(p2)} | "
                         f"{'ĐẠT' if v['pass'] else 'không'} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tfs", default="M15,H1,H4")
    ap.add_argument("--out", default="run/channel_quality.md")
    args = ap.parse_args()
    cfg = load_config(ROOT / "config.yaml")
    data = frames(ROOT / cfg["data"]["cache_dir"])
    results, counts = {}, {}
    for tf in args.tfs.split(","):
        df = data[tf]
        ev, counts[tf] = events(df, tf)
        mid = df["time"].iat[len(df) // 2]
        results[tf] = {g: verdict(ev[ev[g]], mid) for g in GROUPS}
        ev.to_csv(ROOT / "run" / f"channel_quality_{tf}.csv", index=False)
    text = report(results, counts)
    Path(ROOT / args.out).write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
