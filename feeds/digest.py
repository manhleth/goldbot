"""Bản tổng hợp để Claude (chạy local) đọc bài channel + ảnh, so với phân tích của bot rồi viết nhận xét.

`python main.py feeds-digest` → file Markdown gồm: bối cảnh thị trường theo bot (giá, xu hướng EMA50/200 H4, ADX D1,
vùng S/R W1/D1 gần giá, điều chỉnh xu hướng đang chạy) + các bài chưa có nhận xét (chữ + đường dẫn ảnh) + mẫu JSON để ghi
kết quả. Claude ghi JSON → `python main.py feeds-analysis --import <file>` → web hiện nhận xét, nút duyệt đề xuất.
Không có bước nào tự đặt lệnh: đề xuất chỉ thành điều chỉnh xu hướng khi người dùng bấm duyệt.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from execution import manual_bias
from feeds.store import FeedStore
from feeds.topics import TopicMatcher
from journal.db import Journal
from playbook import indicators as ind
from playbook.common import MarketData
from playbook.sr_zones import build_book
from structure.indicators import adx

TEMPLATE = {
    "channel": "Lucytraining", "post_id": 123,
    "channel_view": "Channel nhận định gì (chiều, vùng vào, mục tiêu, mốc vô hiệu, khung) — tóm tắt 1–3 câu",
    "my_view": "Nhận xét của Claude: đồng thuận/mâu thuẫn với bối cảnh bot, vì sao, rủi ro",
    "stance": "agree | disagree | neutral | not_analysis",
    "direction": "BUY | SELL | NEUTRAL (channel nghiêng vàng tăng / giảm / không rõ; bỏ trống nếu not_analysis)",
    "proposal": {"block": "BUY | SELL | BOTH", "release_above": None, "release_below": None, "hours": 48,
                 "note": "lý do"},
    "levels": [{"kind": "zone | line | level", "price": 0.0, "price2": None, "label": "vd kháng cự D1"}],
    "lessons": ["bài học về cách vẽ/phương pháp có thể định lượng để backtest (nếu có)"],
}


def market_snapshot(data: MarketData, sr_cfg: dict | None) -> dict:
    h4, d1 = data.frame("H4"), data.frame("D1")
    c4 = h4["close"]
    e50, e200 = ind.ema(c4, 50).iat[-1], ind.ema(c4, 200).iat[-1]
    price = float(data.frame(data.base)["close"].iat[-1])
    trend = "tăng" if price > e200 and e50 > e200 else "giảm" if price < e200 and e50 < e200 else "không rõ"
    snap = {"time": str(data.frame(data.base)["close_time"].iat[-1]), "price": price, "h4_trend": trend,
            "ema50_h4": float(e50), "ema200_h4": float(e200), "adx_d1": float(adx(d1, 14).iat[-1]),
            "d1_last5": [[f"{t:%Y-%m-%d}", round(o, 2), round(h, 2), round(lo, 2), round(c, 2)] for t, o, h, lo, c
                         in d1[["time", "open", "high", "low", "close"]].tail(5).itertuples(index=False)]}
    if sr_cfg:
        zones, _ = build_book(data, sr_cfg).at(pd.Timestamp(snap["time"]))
        above = sorted((z for z in zones if z[0] > price), key=lambda z: z[0])[:3]
        below = sorted((z for z in zones if z[1] < price), key=lambda z: -z[1])[:3]
        snap["sr_above"] = [[round(float(a), 2), round(float(b), 2)] for a, b in above]
        snap["sr_below"] = [[round(float(a), 2), round(float(b), 2)] for a, b in below]
    return snap


def active_bias(bots: dict) -> dict[str, list[dict]]:
    now = pd.Timestamp.now(tz="UTC")
    out = {}
    for name, bc in bots.items():
        with Journal(bc["journal"]) as journal:
            out[name] = [i for i in manual_bias.load(journal) if manual_bias.end_reason(i, now, None) is None]
    return out


def render(snapshot: dict, bias: dict, posts: list[dict]) -> str:
    lines = ["# Bài channel cần nhận xét", "", "## Bối cảnh theo bot", "```json",
             json.dumps({**snapshot, "manual_bias_active": bias}, ensure_ascii=False, indent=1), "```", "",
             f"## Bài ({len(posts)})", ""]
    for p in posts:
        lines += [f"### {p['channel']}/{p['post_id']} · {p['time']}", "", (p["text"] or "(không có chữ)").strip(), ""]
        lines += [f"- ảnh: {Path(path).resolve()}" for path in p["images"]] + [""]
    lines += ["## Ghi kết quả", "JSON list, mỗi bài một phần tử (proposal/levels/lessons có thể null hoặc rỗng):", "```json",
              json.dumps([TEMPLATE], ensure_ascii=False, indent=1), "```"]
    return "\n".join(lines)


def relevant(post: dict, matcher: TopicMatcher) -> bool:
    """Bài nói về vàng (theo feeds.topics.gold) hoặc có ảnh chart; bỏ tin tức không liên quan cho đỡ tốn công đọc."""
    return "gold" in matcher.topics(post["text"] or "") or bool(post["images"])


def build(cfg: dict, data: MarketData, sr_cfg: dict | None, channels: list[str], days: float,
          everything: bool = False) -> tuple[str, int]:
    fc = cfg["feeds"]
    since = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=days)
    matcher = TopicMatcher(fc["topics"], fc["exclude"])
    with FeedStore(fc["db"]) as store:
        posts = [p for p in store.unanalyzed(channels, since) if everything or relevant(p, matcher)]
    return render(market_snapshot(data, sr_cfg), active_bias(cfg.get("bots", {})), posts), len(posts)


def import_file(db: str, path: Path) -> int:
    rows = json.loads(path.read_text(encoding="utf-8"))
    for r in rows:
        if r.get("proposal"):
            p = r["proposal"]
            if p.get("block") not in manual_bias.BLOCKS or not (p.get("release_above") or p.get("release_below")
                                                                or p.get("hours")):
                raise ValueError(f"đề xuất không hợp lệ ở {r['channel']}/{r['post_id']}: {p}")
        if r.get("stance") not in ("agree", "disagree", "neutral", "not_analysis"):
            raise ValueError(f"stance không hợp lệ ở {r['channel']}/{r['post_id']}")
        if r.get("direction") not in (None, "BUY", "SELL", "NEUTRAL"):
            raise ValueError(f"direction không hợp lệ ở {r['channel']}/{r['post_id']}")
    with FeedStore(db) as store:
        return store.save_analyses(rows)

