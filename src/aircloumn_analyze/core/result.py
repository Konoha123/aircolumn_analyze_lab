"""core.result：AnalysisResult 及其各组成部分（03 第 5 节）。所有字段显式声明，不使用无名的 dict[str, Any]（AGENTS.md 第 13 节）。"""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal, Union, cast

from aircloumn_analyze.core.model import Granularity, GroundSource, SrcType, Warning
from aircloumn_analyze.core.options import AnalysisOptions

JSONValue = Union[None, bool, int, float, str, list["JSONValue"], dict[str, "JSONValue"]]

SCHEMA_VERSION = "1.1"
STATUS_OK = "ok"
STATUS_UNAVAILABLE = "unavailable"
STATUS_NOT_APPLICABLE = "not_applicable"
Status = Literal["ok", "unavailable", "not_applicable"]
SourceKind = Literal["upload", "wyoming"]
FIGURE_IDS: tuple[str, ...] = ("skewt", "hodograph", "wind_profile", "indices_table")


@dataclass(frozen=True)
class Value:
    """一个带单位与状态的量；非 ok 时 value 为 None。"""

    unit: str
    value: float | None = None
    status: Status = STATUS_OK


def ok(value: float, unit: str) -> Value:
    number = float(value)
    if not math.isfinite(number):
        return unavailable(unit)
    return Value(unit=unit, value=number)


def unavailable(unit: str) -> Value:
    return Value(unit=unit, status=STATUS_UNAVAILABLE)


def not_applicable(unit: str) -> Value:
    return Value(unit=unit, status=STATUS_NOT_APPLICABLE)


def optional(value: float | None, unit: str) -> Value:
    return not_applicable(unit) if value is None else ok(value, unit)


def iso_utc(value: dt.datetime) -> str:
    """03 第 5 节的时间形式：秒精度 ISO 8601，UTC 后缀 Z。"""
    return value.replace(microsecond=0).isoformat() + "Z"


@dataclass(frozen=True)
class SourceInfo:
    """数据来源与站点元数据；`lat` / `lon` 为站点坐标（站表优先、CSV 首行兜底，DEC-42），未知为 None（schema 1.1，DEC-45）。"""

    kind: SourceKind
    station_id: str | None
    station_name: str | None
    src: SrcType | None
    lat: float | None
    lon: float | None
    nominal_time_utc: dt.datetime | None
    launch_time_utc: dt.datetime


@dataclass(frozen=True)
class GroundInfo:
    elev_m: float
    source: GroundSource
    note: str | None


@dataclass(frozen=True)
class ProfileStats:
    n_levels: int
    p_surface_hpa: float
    p_top_hpa: float
    z_top_m_msl: float
    granularity: Granularity


@dataclass(frozen=True)
class SurfaceValues:
    pressure_hpa: Value
    temperature_c: Value
    dewpoint_c: Value
    wind_dir_deg: Value
    wind_speed_ms: Value


@dataclass(frozen=True)
class LevelValues:
    """一个特征层次：气压、MSL 高度、AGL 高度。"""

    pressure_hpa: Value
    height_m_msl: Value
    height_m_agl: Value


@dataclass(frozen=True)
class CclValues:
    pressure_hpa: Value
    temperature_c: Value


@dataclass(frozen=True)
class WarmNoseValues:
    present: Value
    top_pressure_hpa: Value
    top_height_m_agl: Value
    max_temperature_c: Value


@dataclass(frozen=True)
class Levels:
    surface: SurfaceValues
    lcl: LevelValues
    lfc: LevelValues
    el: LevelValues
    ccl: CclValues
    convective_temperature: Value
    hgt_0c: LevelValues
    hgt_m10c: LevelValues
    hgt_m20c: LevelValues
    wbz: LevelValues
    hail_zone_depth: Value
    warm_nose: WarmNoseValues


@dataclass(frozen=True)
class ParcelValues:
    p0: Value
    t0: Value
    td0: Value
    theta_e: Value
    lcl_p: Value
    lcl_z_agl: Value
    lfc_p: Value
    lfc_z_agl: Value
    el_p: Value
    el_z_agl: Value
    cape: Value
    cin: Value
    li: Value


@dataclass(frozen=True)
class Parcels:
    sb: ParcelValues
    ml: ParcelValues
    mu: ParcelValues

    def items(self) -> tuple[tuple[str, ParcelValues], ...]:
        """按固定顺序列出 (气块名, 气块指标)，供逐气块的表格与标注遍历（AGENTS.md 第 13 节）。"""
        return (("sb", self.sb), ("ml", self.ml), ("mu", self.mu))

    def by_name(self, name: str) -> ParcelValues | None:
        """按气块名显式选取；未知名称返回 None。"""
        return dict(self.items()).get(name)


@dataclass(frozen=True)
class Indices:
    showalter: Value
    k_index: Value
    vertical_totals: Value
    cross_totals: Value
    total_totals: Value
    sweat_index: Value
    pwat: Value
    dcape: Value
    dcape_source_p: Value


@dataclass(frozen=True)
class VectorValues:
    """风矢量：u、v、大小、风向（来向）。"""

    u: Value
    v: Value
    magnitude: Value
    direction: Value


@dataclass(frozen=True)
class SrhValues:
    total: Value
    positive: Value
    negative: Value


@dataclass(frozen=True)
class EffectiveInflowLayerValues:
    bottom_pressure_hpa: Value
    top_pressure_hpa: Value
    bottom_height_m_agl: Value
    top_height_m_agl: Value


@dataclass(frozen=True)
class Wind:
    bulk_shear_1km: VectorValues
    bulk_shear_3km: VectorValues
    bulk_shear_6km: VectorValues
    bulk_shear_8km: VectorValues
    mean_wind_0_6km: VectorValues
    storm_motion_rm: VectorValues
    storm_motion_lm: VectorValues
    corfidi_up: VectorValues
    corfidi_down: VectorValues
    srh_1km: SrhValues
    srh_3km: SrhValues
    effective_inflow_layer: EffectiveInflowLayerValues
    srh_effective: SrhValues
    bulk_shear_effective: VectorValues
    srw_1km: VectorValues
    srw_2km: VectorValues
    srw_6km: VectorValues
    srw_8km: VectorValues
    srw_effective: VectorValues
    critical_angle: Value


@dataclass(frozen=True)
class AnalysisResult:
    """analyze() 的输出；`to_dict()` 只含 JSON 原生类型且不含 NaN/Inf。"""

    source: SourceInfo
    ground: GroundInfo
    profile_stats: ProfileStats
    levels: Levels
    parcels: Parcels
    indices: Indices
    wind: Wind
    options: AnalysisOptions
    warnings: tuple[Warning, ...] = field(default_factory=tuple)
    schema_version: str = SCHEMA_VERSION

    @property
    def figures(self) -> list[str]:
        return list(FIGURE_IDS)

    def to_dict(self) -> dict[str, JSONValue]:
        """JSON 视图（03 第 5 节）；计算与渲染代码应使用显式字段的属性访问，而非此视图。"""
        data = cast(dict[str, JSONValue], _plain(self))
        _check_json(data, "$")
        return data

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent, allow_nan=False)


def _plain(node: object) -> JSONValue:
    """递归序列化：dataclass → 以字段名为键的对象（AnalysisResult 的 schema_version/figures 置于首部）；Value → {value, unit, status}；datetime → ISO 8601。"""
    if isinstance(node, AnalysisResult):
        return {
            "schema_version": node.schema_version,
            "source": _plain(node.source),
            "ground": _plain(node.ground),
            "profile_stats": _plain(node.profile_stats),
            "levels": _plain(node.levels),
            "parcels": _plain(node.parcels),
            "indices": _plain(node.indices),
            "wind": _plain(node.wind),
            "figures": [_plain(name) for name in node.figures],
            "options": _plain(node.options),
            "warnings": _plain(node.warnings),
        }
    if isinstance(node, Value):
        return {"value": node.value, "unit": node.unit, "status": node.status}
    if dataclasses.is_dataclass(node) and not isinstance(node, type):
        return {f.name: _plain(getattr(node, f.name)) for f in dataclasses.fields(node)}
    if isinstance(node, dt.datetime):
        return iso_utc(node)
    if isinstance(node, str):
        return node
    if isinstance(node, (bool, int)) or node is None:
        return node
    if isinstance(node, float):
        return node
    if isinstance(node, Mapping):
        return {str(key): _plain(value) for key, value in node.items()}
    if isinstance(node, (list, tuple)):
        return [_plain(item) for item in node]
    raise TypeError(f"无法序列化类型 {type(node).__name__}")


def _check_json(node: JSONValue, path: str) -> None:
    if isinstance(node, dict):
        for key, child in node.items():
            _check_json(child, f"{path}.{key}")
    elif isinstance(node, list):
        for i, child in enumerate(node):
            _check_json(child, f"{path}[{i}]")
    elif isinstance(node, float) and not math.isfinite(node):
        raise ValueError(f"{path} 含 NaN/Inf，AnalysisResult 不得包含非有限数")
