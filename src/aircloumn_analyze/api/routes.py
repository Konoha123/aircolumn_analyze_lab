"""api.routes：端点实现（06 第 2 节）。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from typing import Annotated

from fastapi import APIRouter, Request, UploadFile
from fastapi.params import File
from fastapi.responses import Response

from aircloumn_analyze.api.errors import ApiError, health_body
from aircloumn_analyze.api.options import MAX_UPLOAD_BYTES, parse_request_options
from aircloumn_analyze.api.rendering import MEDIA_TYPES, AnalysisCache, render_bytes
from aircloumn_analyze.api.schemas import AnalyzeOut, FigureOut, HealthOut, StationOut
from aircloumn_analyze.core.analyze import analyze
from aircloumn_analyze.core.model import Sounding
from aircloumn_analyze.core.result import FIGURE_IDS, AnalysisResult
from aircloumn_analyze.io import load_sounding
from aircloumn_analyze.io.sources.wyoming import StationEntry, WyomingClient
from aircloumn_analyze.io.wyoming_csv import parse_filename

FIGURE_OVERRIDE_KEYS = ("lang", "wind_unit", "height_unit", "barb", "dpi", "parcel", "show_wetbulb", "show_frostpoint", "show_corfidi", "show_critical_angle")


def build_router(wyoming: WyomingClient, cache: AnalysisCache) -> APIRouter:
    router = APIRouter()

    def _payload(sounding: Sounding, result: AnalysisResult, fmt: str) -> AnalyzeOut:
        """JSON 形式（03 第 5 节）校验进显式声明的 AnalyzeOut，并附上图片链接。"""
        key = cache.put(sounding, result)
        figures = [FigureOut(id=fid, url=f"/api/figures/{key}/{fid}.{fmt}", format=fmt) for fid in FIGURE_IDS]
        return AnalyzeOut.model_validate({**result.to_dict(), "figures": [f.model_dump() for f in figures]})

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
        return _payload(sounding, result, options.display.figure_format)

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

    @router.get("/soundings/{station_id}", response_model=AnalyzeOut, tags=["analysis"])
    async def sounding_online(station_id: str, request: Request, response: Response) -> AnalyzeOut:
        response.headers["Cache-Control"] = "no-store"
        params = dict(request.query_params)
        when = _when(params)
        options = parse_request_options(params)
        src = params.get("src", "UNKNOWN").strip() or "UNKNOWN"
        if src not in ("UNKNOWN", "BUFR", "FM35"):
            raise ApiError(422, "invalid_option", f"src {src!r} 不合法，应为 UNKNOWN/BUFR/FM35", ["src"])
        data = wyoming.fetch_csv(station_id, when, src)  # type: ignore[arg-type]
        actual_src = wyoming.station_src(station_id, when)
        s = load_sounding(
            data,
            station_id=options.station_id or station_id,
            nominal_time_utc=options.nominal_time_utc or when,
            station_name=options.station_name,
            elev_override_m=options.elev_m,
            source_kind="wyoming",
            src=actual_src if actual_src in ("BUFR", "FM35", "FM36") else None,
        )
        result = analyze(s, options.analysis)
        return _payload(s, result, options.display.figure_format)

    return router


def _mapping(form: Mapping[str, object]) -> dict[str, str]:
    """表单字段（除文件外均为字符串）。"""
    return {key: str(value) for key, value in form.items() if not isinstance(value, UploadFile)}


def _station_out(entry: StationEntry) -> StationOut:
    return StationOut(station_id=entry.station_id, name=entry.name, lat=entry.lat, lon=entry.lon, src=entry.src)


def _when(params: Mapping[str, object]) -> dt.datetime:
    raw = str(params.get("datetime", "")).strip()
    if not raw:
        raise ApiError(422, "invalid_datetime", "缺少 datetime 参数（格式 YYYY-MM-DD HH:00:00，UTC）")
    try:
        return dt.datetime.strptime(raw, "%Y-%m-%d %H:%M:%S")
    except ValueError as exc:
        raise ApiError(422, "invalid_datetime", f"datetime {raw!r} 不符合 'YYYY-MM-DD HH:00:00'") from exc
