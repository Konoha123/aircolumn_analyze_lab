"""core.model：Sounding 数据模型、地面基准、警告与异常（03 第 4.1 节）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

import numpy as np

Granularity = Literal["coarse", "highres"]
GroundSource = Literal["override", "igra_v2", "profile_lowest"]
SourceKind = Literal["upload", "wyoming"]
SrcType = Literal["BUFR", "FM35", "FM36"]

HIGHRES_MIN_ROWS = 500
HIGHRES_MAX_MEDIAN_DT_S = 10.0
PRESSURE_RANGE_HPA = (0.0, 1100.0)
TEMPERATURE_RANGE_C = (-110.0, 60.0)
LON_RANGE_DEG = (-180.0, 180.0)
LAT_RANGE_DEG = (-90.0, 90.0)
WIND_DIR_RANGE_DEG = (0.0, 360.0)

_REQUIRED_FIELDS = ("pressure_hpa", "height_m", "temperature_c")
_PROFILE_FIELDS = (
    "time_utc",
    "lon",
    "lat",
    "pressure_hpa",
    "height_m",
    "temperature_c",
    "dewpoint_c",
    "frostpoint_c",
    "rh",
    "rh_ice",
    "mixing_ratio_gpkg",
    "wind_dir_deg",
    "wind_speed_ms",
    "u",
    "v",
    "height_agl_m",
)


class SoundingError(Exception):
    """本项目数据与数据源异常的基类。"""


class DataValidationError(SoundingError):
    """输入格式或校验失败（03 第 6 节：CLI 退出码 2，HTTP 422）。"""


class SourceError(SoundingError):
    """数据源或网络失败（03 第 6 节：CLI 退出码 3，HTTP 502/503/504）。"""


@dataclass(frozen=True)
class Warning:
    """加载或分析过程中的非致命问题；`code` 取值见 01 第 3.5–3.6 节。"""

    code: str
    message: str
    level_index: int | None = None


@dataclass(frozen=True)
class GroundDatum:
    """AGL 参考面（01 第 5 节）。"""

    elev_m: float
    source: GroundSource
    note: str | None = None


@dataclass(frozen=True)
class Sounding:
    """清洗后的探空廓线：层序固定为气压降序（01 第 3.7 节），缺测为 NaN；`station_lat` / `station_lon` 为站点坐标（IGRAv2 → Wyoming 快照，DEC-42），未知为 None。"""

    time_utc: np.ndarray
    lon: np.ndarray
    lat: np.ndarray
    pressure_hpa: np.ndarray
    height_m: np.ndarray
    temperature_c: np.ndarray
    dewpoint_c: np.ndarray
    frostpoint_c: np.ndarray
    rh: np.ndarray
    rh_ice: np.ndarray
    mixing_ratio_gpkg: np.ndarray
    wind_dir_deg: np.ndarray
    wind_speed_ms: np.ndarray
    u: np.ndarray
    v: np.ndarray
    height_agl_m: np.ndarray
    ground: GroundDatum
    granularity: Granularity
    station_id: str | None
    station_name: str | None
    nominal_time_utc: datetime | None
    source_kind: SourceKind
    src: SrcType | None
    warnings: tuple[Warning, ...]
    station_lat: float | None = None
    station_lon: float | None = None

    def __post_init__(self) -> None:
        arrays = {name: getattr(self, name) for name in _PROFILE_FIELDS}
        if "time_utc" not in arrays or arrays["time_utc"].dtype.kind != "M":
            raise DataValidationError("time_utc 必须是 numpy datetime64 数组")
        size = arrays["time_utc"].size
        if size < 2:
            raise DataValidationError(f"记录数必须 ≥ 2，实际 {size}")
        for name, arr in arrays.items():
            if arr.ndim != 1 or arr.size != size:
                raise DataValidationError(f"字段 {name} 的形状必须是一维且长度为 {size}，实际 {arr.shape}")
        pressure = arrays["pressure_hpa"]
        if not np.all(np.isfinite(pressure)):
            raise DataValidationError("pressure_hpa 不得含 NaN/Inf")
        if not np.all(np.diff(pressure) < 0):
            raise DataValidationError("pressure_hpa 必须严格递减")
        if not np.all(np.diff(arrays["height_m"]) > 0):
            raise DataValidationError("height_m 必须严格递增")
        for name in _REQUIRED_FIELDS:
            if not np.all(np.isfinite(arrays[name])):
                raise DataValidationError(f"{name} 不得含 NaN/Inf")

    def __len__(self) -> int:
        return int(self.pressure_hpa.size)

    @property
    def launch_time_utc(self) -> datetime:
        return _to_datetime(self.time_utc[0])

    @property
    def p_surface_hpa(self) -> float:
        return float(self.pressure_hpa[0])

    @property
    def p_top_hpa(self) -> float:
        return float(self.pressure_hpa[-1])

    @property
    def z_top_m_msl(self) -> float:
        return float(self.height_m[-1])


def _to_datetime(value: np.datetime64) -> datetime:
    return value.astype("datetime64[s]").item()


def to_datetime64(values: list[datetime]) -> np.ndarray:
    return np.array(values, dtype="datetime64[s]")


def derive_uv(wind_dir_deg: np.ndarray, wind_speed_ms: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """01 第 3.3 节：u = −spd·sin(dir)，v = −spd·cos(dir)；缺测为 NaN。"""
    direction = np.radians(wind_dir_deg)
    u = -wind_speed_ms * np.sin(direction)
    v = -wind_speed_ms * np.cos(direction)
    missing = ~np.isfinite(wind_dir_deg) | ~np.isfinite(wind_speed_ms)
    u = np.where(missing, np.nan, u)
    v = np.where(missing, np.nan, v)
    return u, v


def detect_granularity(time_utc: np.ndarray) -> Granularity:
    """01 第 3.4 节：时间戳恒定为 coarse；否则行数 ≥ 500 或间隔中位数 ≤ 10 s 为 highres。"""
    if time_utc.size < 2:
        return "coarse"
    seconds = np.diff(time_utc.astype("datetime64[s]").astype(np.int64))
    if np.all(seconds == 0):
        return "coarse"
    if time_utc.size >= HIGHRES_MIN_ROWS:
        return "highres"
    median = float(np.median(seconds))
    return "highres" if median <= HIGHRES_MAX_MEDIAN_DT_S else "coarse"


def within_range(values: np.ndarray, bounds: tuple[float, float]) -> np.ndarray:
    """返回“在范围内或为 NaN”的布尔掩码。"""
    lower, upper = bounds
    return np.isnan(values) | ((values >= lower) & (values <= upper))
