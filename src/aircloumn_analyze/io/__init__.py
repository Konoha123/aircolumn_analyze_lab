"""io：输入适配层。解析 CSV、查询站表与快照；网络访问只允许出现在 io.sources（03 第 2 节）。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from aircloumn_analyze.core import model
from aircloumn_analyze.io.stations import (
    StationEntry,
    StationInfo,
    load_wyoming_snapshot,
    lookup_station,
    lookup_wyoming_station,
    resolve_ground,
)
from aircloumn_analyze.io.wyoming_csv import infer_nominal_time, infer_source_type, parse_filename, parse_wyoming_csv

__all__ = [
    "StationEntry",
    "StationInfo",
    "infer_nominal_time",
    "infer_source_type",
    "load_sounding",
    "load_wyoming_snapshot",
    "lookup_station",
    "lookup_wyoming_station",
    "parse_filename",
    "parse_wyoming_csv",
    "resolve_ground",
]


def load_sounding(
    source: str | Path | bytes,
    *,
    station_id: str | None = None,
    nominal_time_utc: datetime | None = None,
    station_name: str | None = None,
    elev_override_m: float | None = None,
    source_kind: model.SourceKind = "upload",
    src: model.SrcType | None = None,
    infer_src: bool = False,
    stations_path: Path | str | None = None,
    wyoming_snapshot_path: Path | str | None = None,
) -> model.Sounding:
    """Wyoming CSV（路径或字节）→ Sounding（03 第 4.3 节）。

    站名/坐标按 显式 > IGRAv2 > Wyoming 快照 解析（DEC-42）；名义时次缺失时由首行时间按就近 3 h 推断（DEC-46）；
    `infer_src=True` 且 `src` 为 None 时按粒度推断 `src`（DEC-47）。
    """
    filename: str | None = None
    data: bytes | str
    if isinstance(source, (str, Path)):
        path = Path(source)
        data = path.read_bytes()
        filename = path.name
    else:
        data = source

    parsed_meta = parse_filename(filename) if filename else None
    if station_id is None and parsed_meta is not None:
        station_id = parsed_meta[0]
    if nominal_time_utc is None and parsed_meta is not None:
        nominal_time_utc = parsed_meta[1]

    station = lookup_station(station_id, stations_path)
    snapshot_entry = None if station is not None else lookup_wyoming_station(station_id, wyoming_snapshot_path)
    if station_name is None:
        station_name = station.name if station is not None else (snapshot_entry.name if snapshot_entry is not None else None)
    station_lat = station.lat if station is not None else (snapshot_entry.lat if snapshot_entry is not None else None)
    station_lon = station.lon if station is not None else (snapshot_entry.lon if snapshot_entry is not None else None)

    parsed = parse_wyoming_csv(data, station_lon=station_lon, station_lat=station_lat)
    arrays = parsed.arrays
    if nominal_time_utc is None:
        nominal_time_utc = infer_nominal_time(arrays["time_utc"][0].astype("datetime64[s]").item())

    ground = resolve_ground(
        elev_override_m=elev_override_m,
        station=station,
        profile_lowest_m=float(arrays["height_m"][0]),
    )
    height_agl = arrays["height_m"] - ground.elev_m
    granularity = model.detect_granularity(arrays["time_utc"])
    if src is None and infer_src:
        src = infer_source_type(granularity)

    return model.Sounding(
        time_utc=arrays["time_utc"],
        lon=arrays["lon"],
        lat=arrays["lat"],
        pressure_hpa=arrays["pressure_hpa"],
        height_m=arrays["height_m"],
        temperature_c=arrays["temperature_c"],
        dewpoint_c=arrays["dewpoint_c"],
        frostpoint_c=arrays["frostpoint_c"],
        rh=arrays["rh"],
        rh_ice=arrays["rh_ice"],
        mixing_ratio_gpkg=arrays["mixing_ratio_gpkg"],
        wind_dir_deg=arrays["wind_dir_deg"],
        wind_speed_ms=arrays["wind_speed_ms"],
        u=arrays["u"],
        v=arrays["v"],
        height_agl_m=height_agl,
        ground=ground,
        granularity=granularity,
        station_id=station_id,
        station_name=station_name,
        nominal_time_utc=nominal_time_utc,
        source_kind=source_kind,
        src=src,
        warnings=parsed.warnings,
        station_lat=station_lat,
        station_lon=station_lon,
    )
