"""api.routes：端点实现（06 第 2 节）。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Request, UploadFile
from fastapi.params import File
from fastapi.responses import Response

from aircloumn_analyze.api.errors import ApiError, health_body
from aircloumn_analyze.api.options import MAX_UPLOAD_BYTES, parse_request_options
from aircloumn_analyze.api.presenters import analyze_out
from aircloumn_analyze.api.rendering import MEDIA_TYPES, AnalysisCache, render_bytes
from aircloumn_analyze.api.schemas import (
    AnalyzeOut,
    FigureOut,
    HealthOut,
    SnapshotCheckOut,
    StationBaseOut,
    StationChangedOut,
    StationOut,
    StationSnapshotOut,
)
from aircloumn_analyze.core import model
from aircloumn_analyze.core.analyze import analyze
from aircloumn_analyze.core.model import Sounding
from aircloumn_analyze.core.result import FIGURE_IDS, AnalysisResult
from aircloumn_analyze.io import load_sounding
from aircloumn_analyze.io.sources.wyoming import SrcType, StationEntry, WyomingClient, format_datetime
from aircloumn_analyze.io.stations import WyomingSnapshot, load_wyoming_snapshot
from aircloumn_analyze.io.wyoming_csv import parse_filename
from aircloumn_analyze.render import with_font_warning
from aircloumn_analyze.render.style import DisplayConfig

FIGURE_OVERRIDE_KEYS = ("lang", "wind_unit", "height_unit", "barb", "dpi", "parcel", "show_wetbulb", "show_frostpoint", "show_corfidi", "show_critical_angle")
_SOURCE_TYPES: dict[str, SrcType] = {"UNKNOWN": "UNKNOWN", "BUFR": "BUFR", "FM35": "FM35"}
_SNAPSHOT_MISSING = "Wyoming 站点快照缺失或不可读（stations_meta/wyoming/wyoming-stations.json）"


def build_router(wyoming: WyomingClient, cache: AnalysisCache, snapshot_path: Path | str | None = None) -> APIRouter:
    router = APIRouter()

    def _payload(sounding: Sounding, result: AnalysisResult, display: DisplayConfig) -> AnalyzeOut:
        """06 第 2.2 节的响应：逐字段显式映射（api.presenters）+ 带 url 的 figures（DEC-36）；中文字体缺失时追加 cjk_font_missing（DEC-55）。"""
        result = with_font_warning(result, display)
        key = cache.put(sounding, result)
        fmt = display.figure_format
        figures = [FigureOut(id=fid, url=f"/api/figures/{key}/{fid}.{fmt}", format=fmt) for fid in FIGURE_IDS]
        return analyze_out(result, figures)

    @router.get("/health", response_model=HealthOut, tags=["meta"])
    async def health() -> HealthOut:
        return health_body()

    @router.post("/analyze", response_model=AnalyzeOut, tags=["analysis"])
    async def analyze_upload(request: Request, response: Response, file: Annotated[UploadFile | None, File()] = None) -> AnalyzeOut:
        response.headers["Cache-Control"] = "no-store"
        form = await request.form()
        if file is None:
            raise ApiError(400, "missing_file", "请求未携带文件字段 file")
        data = await file.read()
        if len(data) > MAX_UPLOAD_BYTES:
            raise ApiError(413, "payload_too_large", f"文件 {len(data)} 字节超过上限 {MAX_UPLOAD_BYTES} 字节")
        options = parse_request_options(_mapping(form))
        from_name = parse_filename(file.filename or "")
        sounding = load_sounding(
            data,
            station_id=options.station_id or (from_name[0] if from_name else None),
            nominal_time_utc=options.nominal_time_utc or (from_name[1] if from_name else None),
            station_name=options.station_name,
            elev_override_m=options.elev_m,
            source_kind="upload",
        )
        result = analyze(sounding, options.analysis)
        return _payload(sounding, result, options.display)

    @router.get("/figures/{cache_key}/{figure_name}", tags=["figures"])
    async def figure(cache_key: str, figure_name: str, request: Request) -> Response:
        figure_id, _, fmt = figure_name.rpartition(".")
        if figure_id not in FIGURE_IDS or fmt not in MEDIA_TYPES:
            raise ApiError(404, "figure_not_found", f"未知的图片 {figure_name!r}")
        entry = cache.get(cache_key)
        if entry is None:
            raise ApiError(404, "cache_expired", "图片缓存已过期或不存在，请重新分析")
        sounding, result = entry
        query = {key: value for key, value in request.query_params.items() if key in FIGURE_OVERRIDE_KEYS}
        display = parse_request_options({"format": fmt, **query}).display
        return Response(content=render_bytes(figure_id, sounding, result, display), media_type=MEDIA_TYPES[fmt], headers={"Cache-Control": "no-store"})

    @router.get("/stations", response_model=list[StationOut], tags=["wyoming"])
    async def stations(request: Request) -> list[StationOut]:
        when = _when(request.query_params)
        return [_station_out(entry) for entry in wyoming.list_stations(when)]

    @router.get("/stations/snapshot", response_model=StationSnapshotOut, tags=["stations"])
    async def stations_snapshot() -> StationSnapshotOut:
        snapshot = _require_snapshot(snapshot_path)
        by_id = snapshot.by_id()
        return StationSnapshotOut(
            snapshot_datetime=snapshot.datetime,
            station_count=len(by_id),
            stations=[_station_out(by_id[key]) for key in sorted(by_id)],
        )

    @router.get("/stations/snapshot/live", tags=["stations"])
    async def stations_snapshot_live(request: Request) -> Response:
        when = _when(request.query_params)
        return Response(
            content=wyoming.fetch_stations_json(when),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="wyoming-stations.json"', "Cache-Control": "no-store"},
        )

    @router.get("/stations/snapshot/check", response_model=SnapshotCheckOut, tags=["stations"])
    async def stations_snapshot_check(request: Request) -> SnapshotCheckOut:
        when = _when(request.query_params)
        snapshot = _require_snapshot(snapshot_path)
        snap = snapshot.by_id()
        live: dict[str, StationEntry] = {}
        for entry in wyoming.list_stations(when):
            live.setdefault(entry.station_id, entry)
        return SnapshotCheckOut(
            snapshot_datetime=snapshot.datetime,
            live_datetime=format_datetime(when),
            snapshot_count=len(snap),
            live_count=len(live),
            added=[_station_out(live[key]) for key in sorted(live) if key not in snap],
            missing=[_station_out(snap[key]) for key in sorted(snap) if key not in live],
            changed=[
                StationChangedOut(station_id=key, snapshot=_base_out(snap[key]), live=_base_out(live[key]))
                for key in sorted(snap)
                if key in live and _station_changed(snap[key], live[key])
            ],
        )

    @router.get("/soundings/{station_id}", response_model=AnalyzeOut, tags=["analysis"])
    async def sounding_online(station_id: str, request: Request, response: Response) -> AnalyzeOut:
        response.headers["Cache-Control"] = "no-store"
        params = dict(request.query_params)
        when = _when(params)
        options = parse_request_options(params)
        raw_src = params.get("src", "UNKNOWN").strip() or "UNKNOWN"
        src = _SOURCE_TYPES.get(raw_src)
        if src is None:
            raise ApiError(422, "invalid_option", f"src {raw_src!r} 不合法，应为 UNKNOWN/BUFR/FM35", ["src"])
        data = wyoming.fetch_csv(station_id, when, src)
        pinned: model.SrcType | None = src if src != "UNKNOWN" else None
        s = load_sounding(
            data,
            station_id=options.station_id or station_id,
            nominal_time_utc=options.nominal_time_utc or when,
            station_name=options.station_name,
            elev_override_m=options.elev_m,
            source_kind="wyoming",
            src=pinned,
            infer_src=pinned is None,
        )
        result = analyze(s, options.analysis)
        return _payload(s, result, options.display)

    return router


def _mapping(form: Mapping[str, object]) -> dict[str, str]:
    """表单字段（除文件外均为字符串）。"""
    return {key: str(value) for key, value in form.items() if not isinstance(value, UploadFile)}


def _station_out(entry: StationEntry) -> StationOut:
    return StationOut(station_id=entry.station_id, name=entry.name, lat=entry.lat, lon=entry.lon, src=entry.src)


def _base_out(entry: StationEntry) -> StationBaseOut:
    return StationBaseOut(name=entry.name, lat=entry.lat, lon=entry.lon)


def _station_changed(snapshot: StationEntry, live: StationEntry) -> bool:
    return snapshot.name != live.name or snapshot.lat != live.lat or snapshot.lon != live.lon


def _require_snapshot(path: Path | str | None) -> WyomingSnapshot:
    snapshot = load_wyoming_snapshot(path)
    if snapshot is None:
        raise ApiError(404, "snapshot_not_found", _SNAPSHOT_MISSING)
    return snapshot


def _when(params: Mapping[str, object]) -> dt.datetime:
    raw = str(params.get("datetime", "")).strip()
    if not raw:
        raise ApiError(422, "invalid_datetime", "缺少 datetime 参数（格式 YYYY-MM-DD HH:00:00，UTC）")
    try:
        return dt.datetime.strptime(raw, "%Y-%m-%d %H:%M:%S")
    except ValueError as exc:
        raise ApiError(422, "invalid_datetime", f"datetime {raw!r} 不符合 'YYYY-MM-DD HH:00:00'") from exc
