"""io.wyoming_csv：Wyoming CSV → 清洗后的数组（01 第 3 节）。"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

from aircloumn_analyze.core import model

RAW_COLUMNS: tuple[str, ...] = (
    "time",
    "longitude",
    "latitude",
    "pressure_hPa",
    "geopotential height_m",
    "temperature_C",
    "dew point temperature_C",
    "ice point temperature_C",
    "relative humidity_%",
    "humidity wrt ice_%",
    "mixing ratio_g/kg",
    "wind direction_degree",
    "wind speed_m/s",
)

FIELD_MAP: dict[str, str] = {
    "time": "time_utc",
    "longitude": "lon",
    "latitude": "lat",
    "pressure_hPa": "pressure_hpa",
    "geopotential height_m": "height_m",
    "temperature_C": "temperature_c",
    "dew point temperature_C": "dewpoint_c",
    "ice point temperature_C": "frostpoint_c",
    "relative humidity_%": "rh",
    "humidity wrt ice_%": "rh_ice",
    "mixing ratio_g/kg": "mixing_ratio_gpkg",
    "wind direction_degree": "wind_dir_deg",
    "wind speed_m/s": "wind_speed_ms",
}

NUMERIC_FIELDS: tuple[str, ...] = tuple(field for field in FIELD_MAP.values() if field != "time_utc")

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
_FILENAME_RE = re.compile(
    r"^(?P<date>\d{8})(?P<hour>\d{2})-(?P<station>\d{5})(?:-(?P<variant>[a-z0-9]+))?\.csv$",
    re.IGNORECASE,
)
_DUPLICATE_DP_HPA = 0.05
NOMINAL_SLOT_MINUTES = 180
NOMINAL_ROUND_MINUTES = 90
_RANGE_CHECKS: tuple[tuple[str, str, tuple[float, float]], ...] = (
    ("pressure_hPa", "pressure_hpa", model.PRESSURE_RANGE_HPA),
    ("temperature_C", "temperature_c", model.TEMPERATURE_RANGE_C),
    ("dew point temperature_C", "dewpoint_c", model.TEMPERATURE_RANGE_C),
    ("longitude", "lon", model.LON_RANGE_DEG),
    ("latitude", "lat", model.LAT_RANGE_DEG),
    ("wind direction_degree", "wind_dir_deg", model.WIND_DIR_RANGE_DEG),
)


@dataclass(frozen=True)
class ParsedProfile:
    """解析与清洗的中间结果，尚未解析站表与地面基准。"""

    arrays: dict[str, np.ndarray]
    warnings: tuple[model.Warning, ...]


def parse_filename(name: str) -> tuple[str, datetime] | None:
    """01 第 2.2 节：`<YYYYMMDDHH>-<站号>.csv` → (站号, UTC 名义时次)；不匹配返回 None。"""
    match = _FILENAME_RE.match(name.strip())
    if match is None:
        return None
    stamp = datetime.strptime(f"{match['date']}{match['hour']}", "%Y%m%d%H")
    return match["station"], stamp


def infer_nominal_time(launch: datetime) -> datetime:
    """DEC-46：由首行时间取就近 3 小时 synoptic 时次；恰满 90 分钟向上取，k = 8 落到次日 00Z；只看时分。"""
    slot = (launch.hour * 60 + launch.minute + NOMINAL_ROUND_MINUTES) // NOMINAL_SLOT_MINUTES
    return launch.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(hours=3 * slot)


def infer_source_type(granularity: model.Granularity) -> model.SrcType:
    """DEC-47：按 CSV 粒度推断 Wyoming 数据源类型——highres → BUFR，coarse → FM35（FM36 待核实，02 第 8 节）。"""
    return "BUFR" if granularity == "highres" else "FM35"


def parse_wyoming_csv(
    data: bytes | str,
    *,
    station_lon: float | None = None,
    station_lat: float | None = None,
) -> ParsedProfile:
    """解析并清洗 Wyoming CSV（01 第 3.5–3.7 节）。格式错误抛 DataValidationError。"""
    text = _decode(data)
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = next(reader)
    except StopIteration as exc:
        raise model.DataValidationError("文件为空") from exc
    raw_rows = list(reader)

    names = [cell.strip() for cell in header]
    index: dict[str, int] = {}
    for column in RAW_COLUMNS:
        if column not in names:
            raise model.DataValidationError(f"表头缺少列 {column!r}；实际列：{names}")
        index[column] = names.index(column)
    width = len(names)

    warnings: list[model.Warning] = []
    times: list[datetime] = []
    values: dict[str, list[float]] = {field: [] for field in NUMERIC_FIELDS}
    for line_no, raw in enumerate(raw_rows, start=2):
        if not any(cell.strip() for cell in raw):
            continue
        cells = [cell.strip() for cell in raw] + [""] * (width - len(raw))
        time_cell = cells[index["time"]]
        if not time_cell:
            warnings.append(model.Warning("row_dropped", f"第 {line_no} 行：time 缺失，已丢弃", level_index=line_no - 2))
            continue
        try:
            stamp = datetime.strptime(time_cell, _TIME_FORMAT)
        except ValueError as exc:
            raise model.DataValidationError(f"第 {line_no} 行：time {time_cell!r} 不符合 {_TIME_FORMAT}") from exc
        row: dict[str, float] = {}
        for column in RAW_COLUMNS[1:]:
            field = FIELD_MAP[column]
            cell = cells[index[column]]
            if not cell:
                row[field] = float("nan")
                continue
            try:
                number = float(cell)
            except ValueError as exc:
                raise model.DataValidationError(f"第 {line_no} 行：列 {column!r} 的值 {cell!r} 不是数值") from exc
            if not np.isfinite(number):
                raise model.DataValidationError(f"第 {line_no} 行：列 {column!r} 的值 {cell!r} 不是有限数")
            row[field] = number + 0.0
        times.append(stamp)
        for field in NUMERIC_FIELDS:
            values[field].append(row[field])

    if not times:
        raise model.DataValidationError("没有可用的记录")

    arrays: dict[str, np.ndarray] = {field: np.asarray(column, dtype=np.float64) for field, column in values.items()}
    arrays["time_utc"] = np.array(times, dtype="datetime64[s]")
    original = np.arange(len(times))

    def line_of(i: int) -> int:
        return int(original[i]) + 2

    for column, field in (("pressure_hPa", "pressure_hpa"), ("geopotential height_m", "height_m"), ("temperature_C", "temperature_c")):
        arrays, original = _drop_rows(
            arrays,
            original,
            ~np.isfinite(arrays[field]),
            warnings,
            lambda i, c=column: f"第 {line_of(i)} 行：{c} 缺失，已丢弃",
        )
    for column, field, bounds in _RANGE_CHECKS:
        offending = arrays[field]
        arrays, original = _drop_rows(
            arrays,
            original,
            ~model.within_range(offending, bounds),
            warnings,
            lambda i, c=column, v=offending, b=bounds: f"第 {line_of(i)} 行：{c} = {v[i]:g} 超出范围 {b}，已丢弃",
        )
    _require_rows(arrays)

    n_360 = int(np.count_nonzero(arrays["wind_dir_deg"] == 360.0))
    if n_360:
        arrays["wind_dir_deg"] = np.where(arrays["wind_dir_deg"] == 360.0, 0.0, arrays["wind_dir_deg"])

    order = np.argsort(-arrays["pressure_hpa"], kind="stable")
    if not np.array_equal(order, np.arange(order.size)):
        warnings.append(model.Warning("pressure_reordered", "气压非单调递减，已按气压降序重排"))
        arrays = {field: arr[order] for field, arr in arrays.items()}
        original = original[order]

    pressure = arrays["pressure_hpa"]
    duplicate = np.zeros(pressure.size, dtype=bool)
    i = 0
    while i < pressure.size - 1:
        j = i + 1
        while j < pressure.size and abs(pressure[i] - pressure[j]) < _DUPLICATE_DP_HPA:
            duplicate[j] = True
            warnings.append(
                model.Warning(
                    "duplicate_level_dropped",
                    f"第 {line_of(j)} 行：气压 {pressure[j]:g} hPa 与上一层相同，已丢弃",
                    level_index=int(original[j]),
                )
            )
            j += 1
        i = j
    arrays, original = _apply_mask(arrays, original, ~duplicate)

    arrays["lon"], arrays["lat"] = _fill_lonlat(arrays, original, warnings, station_lon, station_lat)
    arrays["u"], arrays["v"] = model.derive_uv(arrays["wind_dir_deg"], arrays["wind_speed_ms"])
    _warn_optional(arrays, original, warnings)

    _require_rows(arrays)
    if not np.all(np.diff(arrays["height_m"]) > 0):
        raise model.DataValidationError("清洗后 height 未严格递增，数据存在冲突")
    return ParsedProfile(arrays=arrays, warnings=tuple(warnings))


def _decode(data: bytes | str) -> str:
    if isinstance(data, str):
        return data
    if data.startswith(b"\xef\xbb\xbf"):
        raise model.DataValidationError("文件带有 UTF-8 BOM，不符合 Wyoming CSV 格式")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise model.DataValidationError(f"文件不是 UTF-8/ASCII 编码：{exc}") from exc


def _require_rows(arrays: dict[str, np.ndarray]) -> None:
    if arrays["pressure_hpa"].size < 2:
        raise model.DataValidationError(f"清洗后记录数必须 ≥ 2，实际 {arrays['pressure_hpa'].size}")


def _apply_mask(
    arrays: dict[str, np.ndarray],
    original: np.ndarray,
    keep: np.ndarray,
) -> tuple[dict[str, np.ndarray], np.ndarray]:
    return {field: arr[keep] for field, arr in arrays.items()}, original[keep]


def _drop_rows(
    arrays: dict[str, np.ndarray],
    original: np.ndarray,
    mask: np.ndarray,
    warnings: list[model.Warning],
    describe,
) -> tuple[dict[str, np.ndarray], np.ndarray]:
    if not np.any(mask):
        return arrays, original
    for i in np.flatnonzero(mask):
        warnings.append(model.Warning("row_dropped", describe(i), level_index=int(original[i])))
    return _apply_mask(arrays, original, ~mask)


def _fill_lonlat(
    arrays: dict[str, np.ndarray],
    original: np.ndarray,
    warnings: list[model.Warning],
    station_lon: float | None,
    station_lat: float | None,
) -> tuple[np.ndarray, np.ndarray]:
    lon = arrays["lon"].copy()
    lat = arrays["lat"].copy()
    missing = ~np.isfinite(lon) | ~np.isfinite(lat)
    if not np.any(missing):
        return lon, lat
    if missing[0] and station_lon is not None and station_lat is not None:
        lon[0], lat[0] = station_lon, station_lat
    lon = _forward_fill(lon)
    lat = _forward_fill(lat)
    first = int(np.flatnonzero(missing)[0])
    warnings.append(
        model.Warning(
            "lonlat_filled",
            f"{int(missing.sum())} 层经纬度缺失，已用站点坐标或上一层填充",
            level_index=int(original[first]),
        )
    )
    return lon, lat


def _forward_fill(values: np.ndarray) -> np.ndarray:
    filled = values.copy()
    if filled.size == 0:
        return filled
    valid = np.where(np.isfinite(filled), np.arange(filled.size), -1)
    np.maximum.accumulate(valid, out=valid)
    mask = valid >= 0
    filled[mask] = filled[valid[mask]]
    return filled


def _warn_optional(arrays: dict[str, np.ndarray], original: np.ndarray, warnings: list[model.Warning]) -> None:
    def aggregate(code: str, mask: np.ndarray, message: str) -> None:
        if np.any(mask):
            first = int(np.flatnonzero(mask)[0])
            warnings.append(model.Warning(code, message, level_index=int(original[first])))

    dewpoint_missing = ~np.isfinite(arrays["dewpoint_c"])
    aggregate("dewpoint_missing", dewpoint_missing, f"{int(dewpoint_missing.sum())} 层露点缺测，依赖湿度的指标将不可用")
    wind_missing = ~np.isfinite(arrays["u"]) | ~np.isfinite(arrays["v"])
    aggregate("wind_missing", wind_missing, f"{int(wind_missing.sum())} 层风缺测，不绘制风羽")
    rh = arrays["rh"]
    rh_bad = np.isfinite(rh) & ((rh < 0.0) | (rh > 100.0))
    aggregate("rh_out_of_range", rh_bad, f"{int(rh_bad.sum())} 层相对湿度超出 0–100 %，已保留原值")
