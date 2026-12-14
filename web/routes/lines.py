"""Trang "Kênh & trendline": kiểm chứng kênh giá / trendline bot vẽ trong quá khứ (web/services/line_replay.py)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from web.state import AppState, get_state

router = APIRouter(prefix="/api/lines")


@router.get("/options")
def options(state: AppState = Depends(get_state)) -> dict:
    return state.line_replay.options()


@router.get("")
def items(tf: str, state: AppState = Depends(get_state)) -> dict:
    try:
        return state.line_replay.items(tf)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.get("/chart")
def chart(tf: str, id: str, state: AppState = Depends(get_state)) -> dict:  # noqa: A002 — tên tham số của API
    try:
        return state.line_replay.chart(tf, id)
    except KeyError as exc:
        raise HTTPException(404, "Không có đường này (danh sách đã làm mới?)") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(503, str(exc)) from exc
