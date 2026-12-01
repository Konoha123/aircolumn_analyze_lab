"""api.static：静态前端（06 第 2.6 节）。静态文件随包分发于 aircloumn_analyze/web/。"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

WEB_DIR = Path(__file__).resolve().parents[1] / "web"
INDEX_NAME = "index.html"


def static_dir() -> Path:
    return WEB_DIR


def build_static_router(prefix: str = "/static") -> APIRouter:
    router = APIRouter()

    @router.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(WEB_DIR / INDEX_NAME, media_type="text/html")

    router.mount(prefix, StaticFiles(directory=str(WEB_DIR)), name="static")
    return router
