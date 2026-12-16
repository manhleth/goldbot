"""Ứng dụng web local (FastAPI + giao diện React đã build trong web/static/dist)."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from web.routes import (backtest, bias, feeds, journal, lines, market, news, outlook, overlays, review, reversals, settings,
                        status)
from web.state import AppState

STATIC = Path(__file__).resolve().parent / "static"
ASSETS = STATIC / "dist" / "assets"
INDEX = STATIC / "dist" / "index.html"
MISSING_BUILD = """<!doctype html><meta charset="utf-8"><title>GoldBot</title>
<body style="font-family:sans-serif;background:#181a21;color:#c9ccd3;padding:40px">
<h2>Chưa build giao diện</h2><p>Chạy: <code>cd frontend &amp;&amp; npm install &amp;&amp; npm run build</code></p></body>"""


class HashedFiles(StaticFiles):
    """File build có mã băm nội dung trong tên → trình duyệt giữ vĩnh viễn, khỏi hỏi lại mỗi lần mở."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def create_app(root: Path, config_path: Path) -> FastAPI:
    state = AppState(root, config_path)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if state.cfg["feeds"].get("auto_sync", True):
            state.feed_syncer.start()  # đọc channel Telegram định kỳ (chỉ để người dùng xem plan)
        if state.cfg["web"]["warmup"]["enabled"]:
            state.warmer.start()  # tính sẵn bản đồ, lớp vẽ, trang phân tích để mở trang là có ngay
        yield

    app = FastAPI(title="GoldBot", docs_url="/api/docs", redoc_url=None, lifespan=lifespan)
    app.state.app_state = state
    for module in (status, market, journal, backtest, news, settings, review, overlays, bias, feeds, outlook, reversals,
                   lines):
        app.include_router(module.router)
    STATIC.mkdir(exist_ok=True)
    app.mount("/static/dist/assets", HashedFiles(directory=ASSETS, check_dir=False), name="assets")
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/", include_in_schema=False, response_model=None)
    def index() -> FileResponse | HTMLResponse:
        if not INDEX.exists():
            return HTMLResponse(MISSING_BUILD)
        return FileResponse(INDEX, headers={"Cache-Control": "no-cache"})

    return app
