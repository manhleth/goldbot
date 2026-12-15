"""Điều chỉnh xu hướng bằng tay (execution/manual_bias.py): web chỉ ghi điều chỉnh vào kv journal từng bot, không đặt lệnh.
Ép chiều cần xác nhận rủi ro; `GET /trends` trả xu hướng EMA các khung + bộ lọc chiều sẽ bị bỏ qua để giao diện cảnh báo."""
from __future__ import annotations

import logging

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from execution import manual_bias
from playbook.live_engine import bypassed
from web.services.market_map import frames_trend
from web.state import AppState, get_state

router = APIRouter(prefix="/api/bias")
log = logging.getLogger(__name__)


class BiasRequest(BaseModel):
    bots: list[str]
    block: str | None = None         # BUY | SELL | BOTH (bỏ trống khi ép chiều)
    release_above: float | None = None
    release_below: float | None = None
    hours: float | None = None
    note: str = ""
    source: str | None = None        # vd "tg:Lucytraining/123" khi tạo từ bài Telegram
    force: str | None = None         # BUY | SELL: ép chiều (bỏ qua bộ lọc chiều của bot)
    risk_ack: bool = False           # người dùng đã xác nhận rủi ro lệnh ép ngược xu hướng


def _bots(state: AppState, names: list[str]) -> list[str]:
    unknown = [n for n in names if n not in state.cfg.get("bots", {})]
    if unknown or not names:
        raise HTTPException(400, f"bot không hợp lệ: {', '.join(unknown) or 'chưa chọn bot'}")
    return names


@router.get("")
def list_bias(state: AppState = Depends(get_state)) -> list[dict]:
    """Mọi điều chỉnh (mới nhất trước) kèm tên bot; `active` = chưa hết giờ và bot chưa đánh dấu kết thúc."""
    now = pd.Timestamp.now(tz="UTC")
    out = []
    for name in state.cfg.get("bots", {}):
        with state.journal(f"bot:{name}") as journal:
            for item in manual_bias.load(journal):
                out.append({**item, "bot": name, "active": manual_bias.end_reason(item, now, None) is None})
    return sorted(out, key=lambda x: x["created_at"], reverse=True)


def _trends(state: AppState, bot: str) -> dict:
    """Xu hướng EMA các khung `bot_common.manual_force.warn_tfs` + bộ lọc chiều của bot (bản đồ thị trường, có cache)."""
    snap = state.market_map.snapshot(bot)
    if snap is None:
        return {"bot": bot, "error": "Không lấy được nến (MT5/cache)"}
    mf = state.cfg["bot_common"].get("manual_force") or {}
    overrides = mf.get("overrides") or {}
    base = snap.data.frame(snap.data.base)
    return {"bot": bot, "price": float(base["close"].iat[-1]), "time": base["close_time"].iat[-1].isoformat(),
            "frames": frames_trend(snap.data, mf.get("warn_tfs", ["D1", "H4", "H1"]), *mf.get("ema", [50, 200])),
            "gates": [{**g, "bypassed": g.get("key") in overrides} for g in snap.gates],
            "bypass": bypassed(snap.p, overrides)}


@router.get("/trends")
def trends(bots: list[str] = Query(...), state: AppState = Depends(get_state)) -> list[dict]:
    return [_trends(state, name) for name in _bots(state, bots)]


def _against(state: AppState, bots: list[str], force: str) -> list[str]:
    """Khung đang ngược chiều ép (EMA) lúc tạo, ghi vào điều chỉnh để đối chiếu sau."""
    d = 1 if force == "BUY" else -1
    view = _trends(state, bots[0])
    return [f["tf"] for f in view.get("frames", []) if f["state"] == -d]


@router.post("")
def add_bias(body: BiasRequest, state: AppState = Depends(get_state)) -> dict:
    now = pd.Timestamp.now(tz="UTC")
    names = _bots(state, body.bots)
    against = _against(state, names, body.force) if body.force in manual_bias.FORCES else None
    try:
        item = manual_bias.new_item(body.block, now, body.release_above, body.release_below, body.hours, body.note,
                                    body.source, body.force, body.risk_ack, against)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    for name in names:
        with state.journal(f"bot:{name}") as journal:
            clash = manual_bias.conflict(manual_bias.load(journal), item, now)
        if clash:
            what = f"ép {clash['force']}" if clash.get("force") else f"chặn {clash['block']}"
            raise HTTPException(409, f"Bot {name} đang có điều chỉnh {what} (#{clash['id']}) mâu thuẫn — kết thúc nó trước")
    for name in names:
        with state.journal(f"bot:{name}") as journal:
            manual_bias.save(journal, manual_bias.load(journal) + [item])
    log.info("Điều chỉnh xu hướng %s cho %s: %s", item["id"], body.bots, item)
    return item


def end_active(state: AppState, forces_only: bool) -> int:
    """Kết thúc mọi điều chỉnh còn hiệu lực trên mọi bot (chỉ ép chiều nếu `forces_only`); trả số điều chỉnh đã kết thúc."""
    now = pd.Timestamp.now(tz="UTC")
    ended = 0
    for name in state.cfg.get("bots", {}):
        with state.journal(f"bot:{name}") as journal:
            items = manual_bias.load(journal)
            live = {i["id"] for i in items if (i.get("force") or not forces_only)
                    and not i.get("ended_by") and manual_bias.end_reason(i, now, None) is None}
            if live:
                manual_bias.save(journal, [{**i, "ended_by": "manual", "ended_at": now.isoformat()}
                                           if i["id"] in live else i for i in items])
                ended += len(live)
    return ended


@router.delete("/force")
def end_force(state: AppState = Depends(get_state)) -> dict:
    """Bỏ mọi điều chỉnh ép chiều còn hiệu lực trên mọi bot → bot quay lại bộ lọc chiều của chính nó."""
    ended = end_active(state, forces_only=True)
    log.info("Bỏ ép chiều: %d điều chỉnh", ended)
    return {"ended": ended}


@router.delete("/{bot}/{item_id}")
def end_bias(bot: str, item_id: str, state: AppState = Depends(get_state)) -> dict:
    """Kết thúc sớm một điều chỉnh (giữ lại trong danh sách để đối chiếu)."""
    now = pd.Timestamp.now(tz="UTC")
    with state.journal(f"bot:{_bots(state, [bot])[0]}") as journal:
        items = manual_bias.load(journal)
        if not any(i["id"] == item_id for i in items):
            raise HTTPException(404, "không có điều chỉnh này")
        manual_bias.save(journal, [{**i, "ended_by": "manual", "ended_at": now.isoformat()}
                                   if i["id"] == item_id and not i.get("ended_by") else i for i in items])
    return {"ok": True}
