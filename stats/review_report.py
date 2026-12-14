"""Báo cáo nhận xét của người dùng (vẽ tay + lỗi sai) để tìm lỗi lặp lại, rồi sửa quy tắc và backtest lại."""
from __future__ import annotations

from collections import Counter

import pandas as pd


def _labels(options: list[dict]) -> dict[str, str]:
    return {o["key"]: o["label"] for o in options}


def _when(seconds: int) -> str:
    return f"{pd.Timestamp(seconds, unit='s', tz='UTC'):%Y-%m-%d %H:%M}"


LEVEL_NAME = {"entry": "Vào", "sl": "SL", "tp": "TP"}


def _levels(shapes: list[dict]) -> dict[str, float]:
    return {s["tag"]: s["points"][0]["p"] for s in shapes if s.get("kind") == "level" and s.get("tag")}


def _levels_line(shapes: list[dict], snap: dict) -> str | None:
    """Mức vào / SL / TP người dùng đặt, R:R của họ, so với bot."""
    lv = _levels(shapes)
    if not lv:
        return None
    parts = [f"{LEVEL_NAME[k]} {v:.2f}" for k, v in lv.items() if k in LEVEL_NAME]
    e, sl, tp = lv.get("entry"), lv.get("sl"), lv.get("tp")
    if None not in (e, sl, tp) and e != sl:
        parts.append(f"R:R {abs(tp - e) / abs(e - sl):.2f}")
    bot = f" (bot: vào {snap.get('entry')}, SL {snap.get('sl')})" if snap.get("entry") is not None else ""
    return "Bạn đặt: " + ", ".join(parts) + bot


def _shape_line(shape: dict, roles: dict[str, str]) -> str:
    pts = " → ".join(f"{_when(p['t'])} @ {p['p']:.2f}" for p in shape["points"])
    return f"{roles.get(shape['role'], shape['role'])} · {shape['kind']}: {pts}"


def _counts(title: str, counter: Counter, labels: dict[str, str]) -> list[str]:
    if not counter:
        return []
    return [f"## {title}", "", *[f"- {labels.get(k, k)}: {n}" for k, n in counter.most_common()], ""]


def build(rows: list[dict], cfg: dict) -> str:
    """Markdown: tổng hợp kết luận/lỗi (kèm R trung bình theo lỗi) + chi tiết từng lệnh (nét vẽ theo giờ UTC)."""
    verdicts, errors, roles = (_labels(cfg[k]) for k in ("verdicts", "error_tags", "roles"))
    if not rows:
        return "Chưa có lệnh nào được nhận xét."
    by_verdict = Counter(r["verdict"] or "none" for r in rows)
    by_error = Counter(e for r in rows for e in r["errors"] or [])
    r_by_error: dict[str, list[float]] = {}
    for r in rows:
        for e in r["errors"] or []:
            if (r["snapshot"] or {}).get("r") is not None:
                r_by_error.setdefault(e, []).append(r["snapshot"]["r"])
    out = [f"# Nhận xét lệnh ({len(rows)})", ""]
    out += _counts("Kết luận", by_verdict, {**verdicts, "none": "Chưa xét"})
    out += _counts("Lỗi sai", by_error, errors)
    if r_by_error:
        out += ["## R trung bình theo lỗi (lệnh đã đóng)", ""]
        out += [f"- {errors.get(k, k)}: {sum(v) / len(v):+.2f}R trên {len(v)} lệnh" for k, v in r_by_error.items()]
        out.append("")
    out += ["## Chi tiết", ""]
    for r in rows:
        snap = r["snapshot"] or {}
        head = " · ".join(str(x) for x in (snap.get("setup_key") or r["scope"], snap.get("direction"),
                                           snap.get("entry_time"), f"{snap['r']:+.2f}R" if snap.get("r") is not None
                                           else None) if x)
        out.append(f"### {head}")
        out.append(f"- Kết luận: {verdicts.get(r['verdict'], 'Chưa xét')}")
        if r["errors"]:
            out.append(f"- Lỗi: {', '.join(errors.get(e, e) for e in r['errors'])}")
        if r["note"]:
            out.append(f"- Ghi chú: {r['note']}")
        if snap.get("entry") is not None:
            out.append(f"- Vào {snap['entry']} · SL {snap.get('sl')} · TP {snap.get('tp')} · thoát: {snap.get('exit_reason')}")
        levels = _levels_line(r["shapes"] or [], snap)
        if levels:
            out.append(f"- {levels}")
        out += [f"- Nét vẽ: {_shape_line(s, roles)}" for s in r["shapes"] or [] if s.get("kind") != "level"]
        out.append("")
    return "\n".join(out)


VERDICT_TEXT = {"agree": "đồng ý", "disagree": "không đồng ý", None: "chưa đánh giá"}


def plans_section(rows: list[dict], stats: dict[str, dict]) -> str:
    """Phương án bot lập từ nét vẽ tay (journal/drawing_plans.db): thống kê theo loại + từng phương án đã đánh giá /
    đã kết thúc — để tìm điểm chung giữa nhận định của người dùng và kết quả, rồi đề xuất quy tắc + backtest."""
    lines = ["", "## Phương án từ nét vẽ tay", ""]
    if not rows:
        return "\n".join([*lines, "Chưa có phương án nào."])
    for s in stats.values():
        avg = f"{s['avg_r']:+.2f}R" if s["avg_r"] is not None else "—"
        lines.append(f"- {s['kind']}: {s['total']} phương án, {s['done']} đã kết thúc, thắng {s['wins']}, TB {avg}; "
                     f"đồng ý {s['agree']['n']}, không đồng ý {s['disagree']['n']}")
    lines.append("")
    for r in rows:
        if not (r["verdict"] or r["note"] or r["r"] is not None):
            continue
        res = f"{r['status']} {r['r']:+.2f}R" if r["r"] is not None else r["status"]
        lines.append(f"- #{r['id']} {r['created_at'][:16]} {r['kind']}@{r['tf']} {'BUY' if r['direction'] > 0 else 'SELL'} "
                     f"mức {r['level']:.2f} SL {r['sl']:.2f} TP {r['tp']:.2f} → {res}; bạn {VERDICT_TEXT[r['verdict']]}"
                     + (f": {r['note']}" if r["note"] else ""))
    return "\n".join(lines)


LINE_PREFIX = "line:"   # scope nhận xét trang "Kênh & trendline"


def lines_section(rows: list[dict], cfg: dict, roles: list[dict]) -> str:
    """Nhận xét kênh / trendline (trang "Kênh & trendline"): kết luận, lỗi, từng đường kèm GIỮ / PHÁ bot đo."""
    if not rows:
        return ""
    verdicts, errors, role = _labels(cfg["verdicts"]), _labels(cfg["error_tags"]), _labels(roles)
    out = ["", f"# Nhận xét kênh / trendline ({len(rows)})", ""]
    out += _counts("Kết luận", Counter(r["verdict"] or "none" for r in rows), {**verdicts, "none": "Chưa xét"})
    out += _counts("Lỗi", Counter(e for r in rows for e in r["errors"] or []), errors)
    out += ["## Chi tiết", ""]
    for r in rows:
        s = r["snapshot"] or {}
        out.append(f"### {s.get('line_kind', '?')} {s.get('shape', '')} {s.get('tf', '')} · vẽ {_when(s['time']) if s.get('time') else '?'}")
        out.append(f"- Bot đo: {s.get('holds', 0)} GIỮ / {s.get('fails', 0)} PHÁ · gọn {s.get('clean')} · phản ứng tốt "
                   f"{s.get('reacted')} · {s.get('state')}")
        out.append(f"- Kết luận: {verdicts.get(r['verdict'], 'Chưa xét')}")
        if r["errors"]:
            out.append(f"- Lỗi: {', '.join(errors.get(e, e) for e in r['errors'])}")
        if r["note"]:
            out.append(f"- Ghi chú: {r['note']}")
        out += [f"- Nét vẽ: {_shape_line(x, role)}" for x in r["shapes"] or []]
        out.append("")
    return "\n".join(out)
