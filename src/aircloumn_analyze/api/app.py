"""api.app：FastAPI 应用工厂（06 第 1 节）。"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI

from aircloumn_analyze import __version__
from aircloumn_analyze.api.errors import install_handlers
from aircloumn_analyze.api.rendering import AnalysisCache
from aircloumn_analyze.api.routes import build_router
from aircloumn_analyze.api.static import build_static_router
from aircloumn_analyze.io.sources.wyoming import WyomingClient

CORS_ENV = "AIRCLOUMN_CORS_ORIGINS"


def cors_origins() -> list[str]:
    raw = os.environ.get(CORS_ENV, "*").strip()
    return [origin.strip() for origin in raw.split(",") if origin.strip()] or ["*"]


def create_app(wyoming: WyomingClient | None = None, cache_ttl_seconds: float = 600.0, snapshot_path: Path | str | None = None) -> FastAPI:
    client = wyoming if wyoming is not None else WyomingClient()
    cache = AnalysisCache(max_entries=50, ttl_seconds=cache_ttl_seconds)
    app = FastAPI(
        title="aircloumn-analyze API",
        version=__version__,
        description="基于 Wyoming 探空 CSV 的气象指标与图表服务（契约见 docs/specs/06-API契约草案.md）",
    )
    install_handlers(app)
    app.include_router(build_router(client, cache, snapshot_path), prefix="/api")
    app.include_router(build_static_router())
    app.state.wyoming = client
    app.state.analysis_cache = cache
    _install_cors(app)
    return app


def _install_cors(app: FastAPI) -> None:
    from fastapi.middleware.cors import CORSMiddleware

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )


app = create_app()
