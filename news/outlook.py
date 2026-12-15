"""Nhận xét chung về xu hướng vàng sau mỗi lần cập nhật tin Mỹ / bài channel (quy tắc xác định, chỉ để người dùng quyết).

Mỗi nguồn cho một phiếu (+1 BUY, −1 SELL, 0 trung tính) nhân trọng số `web.outlook.weights`:
- Tin Mỹ: chiều kỳ vọng của các tin USD High sắp ra trong `news.lookahead_hours` (dự báo so với kỳ trước, `news.usd_rules`).
- Channel: các bài trong `channel_hours` giờ đã được Claude nhận xét (`direction` của nhận xét; bài cũ không có thì suy từ
  đề xuất: chặn SELL → BUY, chặn BUY → SELL). Bên nào nhiều bài hơn thắng; bằng nhau → 0. Bài chưa nhận xét chỉ được đếm.
- Xu hướng EMA các khung `trend_tfs` (cùng cách tính với cảnh báo ép chiều).
Tổng điểm ≥ `min_score` → đề xuất BUY, ≤ −`min_score` → SELL, còn lại → để bot tự quyết. `fingerprint` đổi khi đầu vào đổi
(tin mới / số dự báo đổi, bài mới, nhận xét mới, xu hướng đổi chiều) → web hỏi lại người dùng.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass

DIR_NAME = {1: "BUY", -1: "SELL", 0: "NEUTRAL"}
DIR_TEXT = {1: "tăng", -1: "giảm", 0: "trung tính"}
_FROM_NAME = {"BUY": 1, "SELL": -1, "NEUTRAL": 0}


@dataclass(frozen=True)
class Vote:
    source: str        # news | channels | trend:<tf>
    label: str
    direction: int     # +1 / −1 / 0
    weight: float
    detail: str


def analysis_direction(analysis: dict | None) -> int | None:
    """Chiều vàng của channel theo nhận xét của Claude; None = chưa nhận xét / không phải nhận định vàng."""
    if not analysis or analysis.get("stance") == "not_analysis":
        return None
    if analysis.get("direction") in _FROM_NAME:
        return _FROM_NAME[analysis["direction"]]
    block = (analysis.get("proposal") or {}).get("block")
    return {"SELL": 1, "BUY": -1}.get(block, 0)


def _sign(x: float) -> int:
    return (x > 0) - (x < 0)


def news_vote(direction: str, score: int, events: list[dict], weight: float, hours: float) -> Vote:
    """events: tin sắp ra trong khung xét {title, time, gold}."""
    d = _FROM_NAME.get(direction, 0)
    if not events:
        return Vote("news", "Tin Mỹ", 0, weight, f"không có tin USD mạnh trong {hours:g} giờ tới")
    named = ", ".join(f"{e['title']} ({'▲' if e['gold'] == 'BUY' else '▼' if e['gold'] == 'SELL' else '–'} vàng)"
                      for e in events[:4])
    more = f" +{len(events) - 4} tin" if len(events) > 4 else ""
    return Vote("news", "Tin Mỹ", d, weight, f"{len(events)} tin trong {hours:g} giờ tới, điểm {score:+d} → vàng "
                                             f"{DIR_TEXT[d]}: {named}{more}")


def channel_vote(posts: list[dict], weight: float, hours: float) -> tuple[Vote, int]:
    """posts: bài liên quan vàng trong khung xét {channel, analysis}. Trả (phiếu, số bài chưa nhận xét)."""
    dirs = [(p["channel"], analysis_direction(p.get("analysis"))) for p in posts]
    unread = sum(p.get("analysis") is None for p in posts)
    known = [(c, d) for c, d in dirs if d is not None]
    up, down = sum(d > 0 for _, d in known), sum(d < 0 for _, d in known)
    d = _sign(up - down)
    if not known:
        detail = f"chưa có bài nào được nhận xét trong {hours:g} giờ qua"
    else:
        per = {}
        for c, x in known:
            per.setdefault(c, []).append(x)
        parts = [f"{c}: {sum(x > 0 for x in xs)} tăng / {sum(x < 0 for x in xs)} giảm" for c, xs in per.items()]
        detail = f"{len(known)} bài nhận định trong {hours:g} giờ qua ({'; '.join(parts)}) → {DIR_TEXT[d]}"
    if unread:
        detail += f"; {unread} bài chưa nhận xét (nhắn Claude \"đọc channel\")"
    return Vote("channels", "Channel", d, weight, detail), unread


def trend_votes(frames: list[dict], weight: float) -> list[Vote]:
    return [Vote(f"trend:{f['tf']}", f"EMA {f['tf']}", int(f["state"]), weight,
                 f"giá {f['close']:.2f}, EMA nhanh {f['ema_fast']:.2f}, EMA chậm {f['ema_slow']:.2f} → {DIR_TEXT[int(f['state'])]}")
            for f in frames]


def fingerprint(events: list[dict], posts: list[dict], frames: list[dict]) -> str:
    """Đổi khi có tin / số dự báo mới, bài hoặc nhận xét mới, xu hướng đổi chiều."""
    raw = json.dumps({
        "news": [[e["time"], e["title"], e.get("forecast"), e.get("previous")] for e in events],
        "posts": [[p["channel"], p["post_id"], analysis_direction(p.get("analysis"))] for p in posts],
        "trend": [[f["tf"], int(f["state"])] for f in frames],
    }, sort_keys=True)
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def summarize(votes: list[Vote], unread: int, min_score: float) -> dict:
    score = sum(v.direction * v.weight for v in votes)
    proposal = 1 if score >= min_score else -1 if score <= -min_score else 0
    against = [v.label for v in votes if proposal and v.direction == -proposal]
    if proposal:
        text = (f"Nghiêng {DIR_NAME[proposal]} (điểm {score:+g}, ngưỡng ±{min_score:g}) → đề xuất ưu tiên {DIR_NAME[proposal]}"
                f"{': ' + ', '.join(against) + ' đang ngược chiều' if against else ''}.")
    else:
        text = f"Các nguồn chưa đồng thuận (điểm {score:+g}, cần ±{min_score:g}) → đề xuất để bot tự theo xu hướng của nó."
    if unread:
        text += f" Còn {unread} bài channel chưa đọc, nhận xét có thể đổi khi Claude đọc."
    return {"score": score, "proposal": DIR_NAME[proposal] if proposal else None, "against": against, "comment": text,
            "votes": [asdict(v) for v in votes]}


def build(news: dict, posts: list[dict], frames: list[dict], oc: dict, lookahead_hours: float) -> dict:
    """news: {direction, score, events (sắp ra trong khung xét)}; posts: bài vàng trong `channel_hours`; frames: EMA."""
    w = oc["weights"]
    channels, unread = channel_vote(posts, w["channels"], oc["channel_hours"])
    votes = [news_vote(news["direction"], news["score"], news["events"], w["news"], lookahead_hours), channels,
             *trend_votes(frames, w["trend"])]
    return {**summarize(votes, unread, oc["min_score"]), "unread": unread,
            "fingerprint": fingerprint(news["events"], posts, frames)}
