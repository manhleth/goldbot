"""Kênh Telegram: danh sách channel theo dõi, bài mới nhất (kèm ảnh), đồng bộ ngay. Chỉ để đọc plan/cách trade."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from feeds.digest import relevant
from feeds.store import FeedStore
from feeds.topics import TopicMatcher
from web.routes.bias import BiasRequest, add_bias
from web.services.feed_sync import all_channels, normalize
from web.state import AppState, get_state

router = APIRouter(prefix="/api/feeds")


class ChannelRequest(BaseModel):
    name: str


def _store(state: AppState) -> FeedStore:
    return FeedStore(state.cfg["feeds"]["db"])


@router.get("/channels")
def channels(state: AppState = Depends(get_state)) -> list[dict]:
    fc = state.cfg["feeds"]
    with _store(state) as store:
        info = {c["name"]: c for c in store.channels()}
        return [{"name": n, "from_config": n in fc["channels"], "posts": len(store.known_ids(n)),
                 **{k: info.get(n, {}).get(k) for k in ("last_sync", "last_error")}} for n in all_channels(fc, store)]


@router.post("/channels")
def add_channel(body: ChannelRequest, state: AppState = Depends(get_state)) -> dict:
    try:
        name = normalize(body.name)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    with _store(state) as store:
        store.add_channel(name)
    state.feed_syncer.trigger()
    return {"name": name}


@router.delete("/channels/{name}")
def remove_channel(name: str, state: AppState = Depends(get_state)) -> dict:
    if name in state.cfg["feeds"]["channels"]:
        raise HTTPException(400, "channel này khai báo trong config.yaml (feeds.channels) — sửa ở đó")
    with _store(state) as store:
        store.remove_channel(name)  # giữ bài đã lưu, chỉ ngừng theo dõi
    return {"ok": True}


@router.get("/posts")
def posts(channel: str | None = None, limit: int = 30, before: str | None = None, hide_noise: bool = True,
          state: AppState = Depends(get_state)) -> list[dict]:
    """Bài mới nhất kèm nhận xét của Claude (nếu có); `hide_noise` ẩn bài đã đánh giá là không phải nhận định vàng."""
    with _store(state) as store:
        names = [channel] if channel else all_channels(state.cfg["feeds"], store)
        rows = store.recent(names, min(limit, 100) * (4 if hide_noise else 1), before)
        found = store.analyses([(r["channel"], r["post_id"]) for r in rows])
    out = [{**r, "analysis": found.get((r["channel"], r["post_id"]))} for r in rows]
    if hide_noise:
        out = gold_posts(out, state.cfg["feeds"])
    return out[:min(limit, 100)]


def gold_posts(rows: list[dict], fc: dict) -> list[dict]:
    """Bỏ bài đã đánh giá không phải nhận định vàng, và bài không nói về vàng mà cũng không có ảnh."""
    matcher = TopicMatcher(fc["topics"], fc["exclude"])
    return [r for r in rows if (r["analysis"]["stance"] != "not_analysis" if r["analysis"]
                                else relevant({"text": r["text"], "images": r["photos"] or [None] * r["photo_count"]}, matcher))]


class ApproveRequest(BaseModel):
    bots: list[str]


@router.post("/analysis/{channel}/{post_id}/approve")
def approve(channel: str, post_id: int, body: ApproveRequest, state: AppState = Depends(get_state)) -> dict:
    """Người dùng duyệt đề xuất của nhận xét → tạo điều chỉnh xu hướng cho các bot chọn (bot chỉ bị chặn chiều, không tự vào lệnh)."""
    with _store(state) as store:
        analysis = store.analyses([(channel, post_id)]).get((channel, post_id))
        if not analysis or not analysis.get("proposal"):
            raise HTTPException(404, "bài này không có đề xuất")
        p = analysis["proposal"]
        item = add_bias(BiasRequest(bots=body.bots, block=p["block"], release_above=p.get("release_above"),
                                    release_below=p.get("release_below"), hours=p.get("hours"),
                                    note=p.get("note", ""), source=f"tg:{channel}/{post_id}"), state)
        store.set_analysis_status(channel, post_id, "approved")
    return item


@router.post("/analysis/{channel}/{post_id}/dismiss")
def dismiss(channel: str, post_id: int, state: AppState = Depends(get_state)) -> dict:
    with _store(state) as store:
        store.set_analysis_status(channel, post_id, "dismissed")
    return {"ok": True}


@router.post("/sync")
def sync_now(state: AppState = Depends(get_state)) -> dict:
    state.feed_syncer.trigger()
    return {"ok": True}


@router.get("/media/{channel}/{post_id}/{idx}")
def media(channel: str, post_id: int, idx: int, state: AppState = Depends(get_state)) -> FileResponse:
    with _store(state) as store:
        path = store.media_path(channel, post_id, idx)
    media_dir = Path(state.cfg["feeds"]["media_dir"]).resolve()
    if not path or not Path(path).resolve().is_relative_to(media_dir) or not Path(path).exists():
        raise HTTPException(404, "chưa có ảnh")
    return FileResponse(path, media_type="image/jpeg")
