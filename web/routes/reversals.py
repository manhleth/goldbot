"""Trang "Đảo chiều": tín hiệu đảo chiều + so sánh cách trade + chart nhiều nến để vẽ/nhận xét (web/services/reversal_lab.py)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from web.state import AppState, get_state

router = APIRouter(prefix="/api/reversals")


def _days(state: AppState, days: int | None) -> int:
    lc = state.cfg["web"]["reversal_lab"]
    return days or lc["periods"][lc.get("default_period", 0)]


@router.get("/options")
def options(state: AppState = Depends(get_state)) -> dict:
    lc = state.cfg["web"]["reversal_lab"]
    return {"methods": state.reversal_lab.methods(), "default_method": lc["default_method"], "periods": lc["periods"],
            "default_period": _days(state, None), "chart_tfs": lc["chart_tfs"],
            "review_set": lc.get("review_set") or {"days": None, "keys": []}}


@router.get("")
def signals(method: str, days: int | None = None, state: AppState = Depends(get_state)) -> dict:
    try:
        return state.reversal_lab.signals(method, _days(state, days))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.get("/backtest")
def backtest(method: str, days: int | None = None, direction: str | None = None, status: str | None = None,
             kind: str | None = None, review: bool = False, state: AppState = Depends(get_state)) -> dict:
    """Backtest bằng tiền từng cách trade trên các tín hiệu khớp bộ lọc (`review`: chỉ bộ lệnh cần nhận xét)."""
    try:
        return state.reversal_lab.backtest(method, _days(state, days), direction, status, kind, review)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.get("/chart")
def chart(method: str, key: str, days: int | None = None, tf: str | None = None,
          state: AppState = Depends(get_state)) -> dict:
    try:
        return state.reversal_lab.chart(method, _days(state, days), key, tf)
    except KeyError as exc:
        raise HTTPException(404, "Không có tín hiệu này (danh sách đã làm mới?)") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(503, str(exc)) from exc
