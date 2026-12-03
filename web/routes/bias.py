"""Điều chỉnh xu hướng bằng tay (execution/manual_bias.py): web chỉ ghi điều chỉnh vào kv journal từng bot, không đặt lệnh."""
from __future__ import annotations

import logging

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from execution import manual_bias
from web.state import AppState, get_state

router = APIRouter(prefix="/api/bias")
log = logging.getLogger(__name__)


class BiasRequest(BaseModel):
    bots: list[str]
    block: str                       # BUY | SELL | BOTH
    release_above: float | None = None
    release_below: float | None = None
    hours: float | None = None
    note: str = ""
    source: str | None = None        # vd "tg:Lucytraining/123" khi tạo từ bài Telegram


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


@router.post("")
def add_bias(body: BiasRequest, state: AppState = Depends(get_state)) -> dict:
    now = pd.Timestamp.now(tz="UTC")
    try:
        item = manual_bias.new_item(body.block, now, body.release_above, body.release_below, body.hours, body.note,
                                    body.source)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    for name in _bots(state, body.bots):
        with state.journal(f"bot:{name}") as journal:
            manual_bias.save(journal, manual_bias.load(journal) + [item])
    log.info("Điều chỉnh xu hướng %s cho %s: %s", item["id"], body.bots, item)
    return item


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
