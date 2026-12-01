"""io：输入适配层。解析 CSV、查询站表；网络访问只允许出现在 io.sources（03 第 2 节）。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from aircloumn_analyze.core import model
from aircloumn_analyze.io.stations import StationInfo, lookup_station, resolve_ground
from aircloumn_analyze.io.wyoming_csv import parse_filename, parse_wyoming_csv

__all__ = [
    "StationInfo",
    "load_sounding",
    "lookup_station",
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
    stations_path: Path | str | None = None,
) -> model.Sounding:
    """Wyoming CSV（路径或字节）→ Sounding（03 第 4.3 节）。"""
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
    station_coords = (station.lon, station.lat) if station is not None else (None, None)
    parsed = parse_wyoming_csv(data, station_lon=station_coords[0], station_lat=station_coords[1])
    arrays = parsed.arrays

    ground = resolve_ground(
        elev_override_m=elev_override_m,
        station=station,
        profile_lowest_m=float(arrays["height_m"][0]),
    )
    height_agl = arrays["height_m"] - ground.elev_m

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
        granularity=model.detect_granularity(arrays["time_utc"]),
        station_id=station_id,
        station_name=station_name if station_name is not None else (station.name if station else None),
        nominal_time_utc=nominal_time_utc,
        source_kind=source_kind,
        src=src,
        warnings=parsed.warnings,
    )
