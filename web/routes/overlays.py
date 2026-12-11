"""Lớp vẽ của bot trên chart chính (vùng S/R cứng, trendline đa tỉ lệ, cạnh mẫu hình các setup đã quét), bản đồ
thị trường của trang Tổng quan (xu hướng, vùng S/R mạnh, điểm vào tiềm năng) và phương án từ nét vẽ tay."""
from __future__ import annotations

import json

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from web.services.bot_overlays import method_of, setups
from web.state import AppState, get_state

router = APIRouter(prefix="/api")


@router.get("/bot-overlays")
def bot_overlays(mode: str = "bot:swing", run: str | None = None, since: int | None = None, tf: str | None = None,
                 state: AppState = Depends(get_state)) -> dict:
    """`mode`/`run` = nguồn lệnh đang chọn (bot hoặc một lần backtest); `since` = Unix giây của nến đầu trên chart;
    `tf` = khung chart: vùng S/R + trendline tính trên đúng khung đó khi bật `web.bot_overlays.follow_chart_tf`."""
    if tf and tf not in state.cfg["web"].get("chart_timeframes", []):
        raise HTTPException(400, f"Khung {tf} không có trong web.chart_timeframes")
    try:
        journal = state.journal(mode)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    with journal:
        method, run_id = method_of(state.cfg, journal, mode, run)
        start = pd.Timestamp(since, unit="s", tz="UTC") if since else None
        found = setups(journal, run_id, start, state.cfg["web"]["bot_overlays"]["setups_limit"])
    try:
        follow = state.cfg["web"]["bot_overlays"].get("follow_chart_tf")
        structure = state.overlays.structure(method, tf if follow else None)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {**structure, "setups": found}


@router.get("/market-map")
def market_map(bot: str = "swing", state: AppState = Depends(get_state)) -> dict:
    """Xu hướng + bộ lọc chiều, vùng S/R mạnh, điểm vào tiềm năng của bot `bot` (web/services/market_map.py)."""
    try:
        journal = state.journal(f"bot:{bot}")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    with journal:
        experience = json.loads(journal.get_kv("experience") or "{}")
    return state.market_map.build(bot, experience)


@router.get("/drawing-plans")
def drawing_plans(bot: str = "swing", state: AppState = Depends(get_state)) -> dict:
    """Phương án trade từ nét vẽ tay trên chart chính, đối chiếu bộ lọc chiều của bot `bot` (chỉ đề xuất)."""
    if bot not in state.cfg["bots"]:
        raise HTTPException(400, f"không có bot {bot}")
    return state.drawing_plans.build(bot)


class PlanReview(BaseModel):
    verdict: str | None = None   # agree | disagree | None (bỏ đánh giá)
    note: str | None = None


@router.put("/drawing-plans/{plan_id}/review")
def review_plan(plan_id: int, body: PlanReview, state: AppState = Depends(get_state)) -> dict:
    try:
        row = state.drawing_plans.review(plan_id, body.verdict, body.note)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if row is None:
        raise HTTPException(404, f"không có phương án {plan_id}")
    return {"plan_id": row["id"], "verdict": row["verdict"], "note": row["note"]}
