"""Tin & kênh: nhận xét chung về xu hướng sau mỗi lần cập nhật tin Mỹ / bài channel (news/outlook.py) + quyết định của
người dùng cho bot (ghi lại; điều chỉnh xu hướng thật do giao diện tạo qua POST /api/bias rồi gửi kèm `bias_id`)."""
from __future__ import annotations

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from execution import manual_bias
from feeds.store import FeedStore
from news import outlook
from news.calendar import build_calendar
from web.routes.bias import end_active
from web.routes.feeds import gold_posts
from web.services.analysis import ts
from web.services.feed_sync import all_channels
from web.services.market_map import frames_trend
from web.state import AppState, get_state

router = APIRouter(prefix="/api/outlook")
CHOICES = ("auto", "block:BUY", "block:SELL", "block:BOTH", "force:BUY", "force:SELL")


def _news(state: AppState, now: pd.Timestamp) -> dict:
    nc = state.cfg["news"]
    view = build_calendar(state.news.all(), nc).forecast_view(now, nc["lookahead_hours"])
    events = [{"time": ts(e.time), "title": e.title, "forecast": e.forecast, "previous": e.previous, "gold": d.name}
              for e, d in view.events]
    return {"direction": view.direction.name, "score": view.score, "events": events}


def _posts(state: AppState, store: FeedStore, now: pd.Timestamp, hours: float) -> list[dict]:
    fc = state.cfg["feeds"]
    since = (now - pd.Timedelta(hours=hours)).isoformat()
    rows = [r for r in store.recent(all_channels(fc, store), 500) if r["time"] >= since]
    found = store.analyses([(r["channel"], r["post_id"]) for r in rows])
    return gold_posts([{**r, "analysis": found.get((r["channel"], r["post_id"]))} for r in rows], fc)


def _frames(state: AppState, tfs: list[str]) -> list[dict]:
    bots = list(state.cfg.get("bots", {}))
    snap = state.market_map.snapshot(bots[0]) if bots else None
    if snap is None:
        return []
    mf = state.cfg["bot_common"].get("manual_force") or {}
    return frames_trend(snap.data, tfs, *mf.get("ema", [50, 200]))


def own_direction(state: AppState) -> list[dict]:
    """"Để bot tự quyết": mỗi bot chỉ vào chiều mà mọi bộ lọc chiều của chính nó cho phép (EMA H4, vĩ mô, ADX…), ở nến đã
    đóng gần nhất. Bot vẫn chỉ vào khi có tín hiệu của nó và qua lớp học / vùng S/R / tin mạnh."""
    out = []
    for name in state.cfg.get("bots", {}):
        snap = state.market_map.snapshot(name)
        if snap is None:
            out.append({"bot": name, "allow": [], "gates": [], "error": "Không lấy được nến (MT5/cache)"})
            continue
        allow = {1, -1}
        for g in snap.gates:
            allow &= set(g["allow"])
        out.append({"bot": name, "allow": [outlook.DIR_NAME[d] for d in (1, -1) if d in allow],
                    "gates": [{"name": g["name"], "allow": [outlook.DIR_NAME[d] for d in g["allow"]],
                               "detail": g.get("detail", "")} for g in snap.gates]})
    return out


def bias_changed_at(state: AppState) -> pd.Timestamp | None:
    """Lần gần nhất người dùng tạo / kết thúc điều chỉnh xu hướng (ở bất kỳ trang nào) trên bot nào đó."""
    times = []
    for name in state.cfg.get("bots", {}):
        with state.journal(f"bot:{name}") as journal:
            for i in manual_bias.load(journal):
                times.append(pd.Timestamp(i["created_at"]))
                if i.get("ended_by") == "manual" and i.get("ended_at"):
                    times.append(pd.Timestamp(i["ended_at"]))
    return max(times) if times else None


def current(state: AppState) -> dict:
    oc = state.cfg["web"]["outlook"]
    now = pd.Timestamp.now(tz="UTC")
    news = _news(state, now)
    with FeedStore(state.cfg["feeds"]["db"]) as store:
        posts = _posts(state, store, now, oc["channel_hours"])
        decisions = store.decisions(oc.get("history", 10))
        view = outlook.build(news, posts, _frames(state, oc["trend_tfs"]), oc, state.cfg["news"]["lookahead_hours"])
        seen = store.first_seen(view["fingerprint"], now)
    last = decisions[0] if decisions else None
    changed = bias_changed_at(state)
    # đã quyết = chốt ở đây cho đúng cập nhật này, HOẶC đã chặn / ép / bỏ điều chỉnh ở trang chính sau khi cập nhật xuất hiện
    decided = (last is not None and last["fingerprint"] == view["fingerprint"]) or (changed is not None and changed >= seen)
    last_news = state.news.last_refresh()
    return {**view, "checked_at": now.isoformat(), "news_refreshed": last_news.isoformat() if last_news is not None else None,
            "pending": not decided, "decisions": decisions,
            "decision_hours": oc["decision_hours"], "news_events": news["events"], "own": own_direction(state)}


@router.get("")
def get_outlook(state: AppState = Depends(get_state)) -> dict:
    return current(state)


class DecideRequest(BaseModel):
    fingerprint: str
    choice: str               # auto (bot tự quyết: kết thúc điều chỉnh tay) | block:<BUY|SELL|BOTH> | force:<BUY|SELL>
    bias_id: str | None = None
    note: str = ""


@router.post("/decide")
def decide(body: DecideRequest, state: AppState = Depends(get_state)) -> dict:
    if body.choice not in CHOICES:
        raise HTTPException(400, f"choice phải là {', '.join(CHOICES)}")
    if body.choice != "auto" and not body.bias_id:
        raise HTTPException(400, "chặn / ép chiều cần bias_id của điều chỉnh vừa tạo")
    view = current(state)
    if body.choice == "auto":  # bot tự quyết = bỏ mọi điều chỉnh tay đang chạy, bot quay lại bộ lọc chiều của chính nó
        ended = end_active(state, forces_only=False)
        if ended:
            body.note = f"{body.note} (kết thúc {ended} điều chỉnh tay)".strip()
    with FeedStore(state.cfg["feeds"]["db"]) as store:
        return store.save_decision(body.fingerprint, body.choice, view["proposal"], view["comment"], body.bias_id,
                                   body.note)
