"""api.options：把 HTTP 请求中的选项字符串解析为 DisplayConfig / AnalysisOptions / 元数据（06 第 1 节）。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TypeVar

from aircloumn_analyze.core.options import STORM_MOTIONS, AnalysisOptions
from aircloumn_analyze.io.sources.wyoming import DATETIME_FORMAT
from aircloumn_analyze.render.style import DisplayConfig, FigureFormat

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
DEFAULT_FIGURE_FORMAT: FigureFormat = "png"
BOOL_VALUES = {"1": True, "true": True, "yes": True, "on": True, "0": False, "false": False, "no": False, "off": False}
_Choice = TypeVar("_Choice", bound=str)


class OptionError(ValueError):
    """选项取值非法（HTTP 422 invalid_option）。"""

    def __init__(self, name: str, value: str, expected: str) -> None:
        super().__init__(f"选项 {name} 的值 {value!r} 不合法，应为 {expected}")
        self.name = name
        self.value = value
        self.expected = expected


@dataclass(frozen=True)
class RequestOptions:
    display: DisplayConfig
    analysis: AnalysisOptions
    station_id: str | None
    nominal_time_utc: dt.datetime | None
    station_name: str | None
    elev_m: float | None
    provided: frozenset[str]

    def has(self, key: str) -> bool:
        return key in self.provided


def _pick(values: Mapping[str, str], key: str) -> str | None:
    raw = values.get(key)
    if raw is None:
        return None
    text = raw.strip()
    return text if text else None


def _bool(values: Mapping[str, str], key: str, default: bool) -> bool:
    raw = _pick(values, key)
    if raw is None:
        return default
    lowered = raw.lower()
    if lowered not in BOOL_VALUES:
        raise OptionError(key, raw, "true/false")
    return BOOL_VALUES[lowered]


def _float(values: Mapping[str, str], key: str) -> float | None:
    raw = _pick(values, key)
    if raw is None:
        return None
    try:
        return float(raw)
    except ValueError as exc:
        raise OptionError(key, raw, "数值") from exc


def _float_or(values: Mapping[str, str], key: str, default: float) -> float:
    value = _float(values, key)
    return default if value is None else value


def _int(values: Mapping[str, str], key: str, default: int) -> int:
    value = _float(values, key)
    if value is None:
        return default
    if not value.is_integer():
        raise OptionError(key, str(values.get(key)), "整数")
    return int(value)


def _choice(values: Mapping[str, str], key: str, allowed: tuple[_Choice, ...], default: _Choice) -> _Choice:
    """返回命中的登记项（保留 Literal 类型）或默认值。"""
    raw = _pick(values, key)
    if raw is None:
        return default
    for item in allowed:
        if item == raw:
            return item
    raise OptionError(key, raw, "/".join(allowed))


def _storm_motion(values: Mapping[str, str]) -> tuple[str, float | None, float | None]:
    raw = _pick(values, "storm_motion")
    if raw is None:
        return "bunkers_rm", None, None
    if raw in STORM_MOTIONS:
        if raw == "user":
            raise OptionError("storm_motion", raw, "预设名（user 须写成 U,V）或 U,V")
        return raw, None, None
    parts = raw.split(",")
    if len(parts) != 2:
        raise OptionError("storm_motion", raw, "预设名或 U,V")
    try:
        return "user", float(parts[0]), float(parts[1])
    except ValueError as exc:
        raise OptionError("storm_motion", raw, "预设名或 U,V") from exc


def parse_nominal_time(text: str | None) -> dt.datetime | None:
    if text is None:
        return None
    try:
        return dt.datetime.strptime(text, DATETIME_FORMAT)
    except ValueError as exc:
        raise OptionError("datetime", text, DATETIME_FORMAT) from exc


def build_display(values: Mapping[str, str]) -> DisplayConfig:
    try:
        return DisplayConfig(
            wind_unit=_choice(values, "wind_unit", ("m/s", "kt", "km/h"), "m/s"),
            height_unit=_choice(values, "height_unit", ("m", "ft"), "m"),
            barb_preset=_choice(values, "barb", ("ms_20_4_2", "kt_50_10_5"), "ms_20_4_2"),
            lang=_choice(values, "lang", ("zh", "en"), "zh"),
            dpi=_int(values, "dpi", 150),
            figure_format=_choice(values, "format", ("png", "svg", "pdf"), DEFAULT_FIGURE_FORMAT),
            skewt_top_hpa=_float_or(values, "skewt_top_hpa", 100.0),
            hodograph_top_km=_float_or(values, "hodograph_top_km", 12.0),
            parcel_for_skewt=_choice(values, "parcel", ("sb", "ml", "mu"), "sb"),
            show_wetbulb=_bool(values, "show_wetbulb", False),
            show_frostpoint=_bool(values, "show_frostpoint", False),
            show_corfidi=_bool(values, "show_corfidi", False),
            show_critical_angle=_bool(values, "show_critical_angle", False),
        )
    except OptionError:
        raise
    except ValueError as exc:
        bad = next((key for key in ("dpi", "skewt_top_hpa", "hodograph_top_km") if key in str(exc)), "display")
        raise OptionError(bad, str(values.get(bad, "")), str(exc)) from exc


def build_analysis(values: Mapping[str, str]) -> AnalysisOptions:
    motion, user_u, user_v = _storm_motion(values)
    try:
        return AnalysisOptions(
            virtual_correction=_bool(values, "virtual_correction", True),
            ml_depth_hpa=_float_or(values, "ml_depth", 100.0),
            mu_depth_hpa=_float_or(values, "mu_depth", 300.0),
            pwat_top_hpa=_float(values, "pwat_top"),
            storm_motion=motion,
            storm_motion_u=user_u,
            storm_motion_v=user_v,
        )
    except OptionError:
        raise
    except ValueError as exc:
        raise OptionError("storm_motion", values.get("storm_motion", ""), str(exc)) from exc


def parse_request_options(values: Mapping[str, object]) -> RequestOptions:
    clean = {key: str(value) for key, value in values.items() if value is not None}
    return RequestOptions(
        display=build_display(clean),
        analysis=build_analysis(clean),
        station_id=_pick(clean, "station_id"),
        nominal_time_utc=parse_nominal_time(_pick(clean, "nominal_time_utc")),
        station_name=_pick(clean, "station_name"),
        elev_m=_float(clean, "elev_m"),
        provided=frozenset(key for key, value in clean.items() if value.strip()),
    )
