"""render.common：各图共用的标题、字体与取样工具。"""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from aircloumn_analyze.core import model, thermo
from aircloumn_analyze.core.model import Sounding
from aircloumn_analyze.core.result import AnalysisResult
from aircloumn_analyze.render.style import DisplayConfig, label, resolve_font

SOURCE_LABEL = {"BUFR": "BUFR", "FM35": "FM35", "FM36": "FM36"}
CJK_FONT_MISSING_CODE = "cjk_font_missing"
CJK_FONT_MISSING_MESSAGE = "中文字体缺失：图内标签已切换为英文（07 §7）"


def build_title(s: Sounding, display: DisplayConfig, figure_title: str) -> str:
    """02 第 4 节的两行标题：第一行 `<图名> · <站号> <站名>`，第二行 `名义 <时次> UTC · 施放 <时次> UTC · 来源 <…>`（DEC-44；名义时次缺失时省略该段）。标签与图名一样经 `effective_language()`：无 CJK 字体时回退英文，站名是数据、不翻译（DEC-55）。"""
    lang = effective_language(display)
    station = s.station_id or label(lang, "unknown_station")
    parts = []
    utc = label(lang, "utc")
    if s.nominal_time_utc is not None:
        parts.append(f"{label(lang, 'title_nominal')} {s.nominal_time_utc:%Y-%m-%d %H:%M} {utc}")
    parts.append(f"{label(lang, 'title_launch')} {s.launch_time_utc:%Y-%m-%d %H:%M} {utc}")
    source = s.src if s.src else label(lang, "source_upload")
    parts.append(f"{label(lang, 'title_source')} {SOURCE_LABEL.get(source, source)}")
    return f"{figure_title} · {station} {s.station_name}".strip() + "\n" + " · ".join(parts)


def font_family() -> str:
    resolution = resolve_font()
    return resolution.family


def effective_language(display: DisplayConfig) -> str:
    resolution = resolve_font()
    return display.lang if (display.lang == "en" or resolution.cjk_available) else "en"


def with_font_warning(result: AnalysisResult, display: DisplayConfig) -> AnalysisResult:
    """中文字体缺失且 `lang=zh` 时返回追加了 `cjk_font_missing` 的副本，否则原样返回；由 cli / api 层在 `analyze()` 之后调用（DEC-55）。"""
    if display.lang == "en" or resolve_font().cjk_available:
        return result
    if any(warning.code == CJK_FONT_MISSING_CODE for warning in result.warnings):
        return result
    return replace(result, warnings=(*result.warnings, model.Warning(CJK_FONT_MISSING_CODE, CJK_FONT_MISSING_MESSAGE)))


def parcel_profile_celsius(s: Sounding, result: AnalysisResult, choice: str) -> np.ndarray | None:
    """02 §4.1：Skew-T 上绘制的气块廓线（℃）；气块不可用时返回 None。"""
    group = result.parcels.by_name(choice)
    if group is None:
        return None
    p0, t0, td0 = group.p0.value, group.t0.value, group.td0.value
    if p0 is None or t0 is None or td0 is None:
        return None
    return thermo.parcel_profile(s, p0, t0, td0) - 273.15


def barb_levels(s: Sounding, top_hpa: float, max_count: int = 40) -> np.ndarray:
    """风羽层：coarse 逐层；highres 在 ln p 上等距抽取至多 max_count 层。"""
    inside = s.pressure_hpa >= top_hpa
    indices = np.flatnonzero(inside)
    if indices.size == 0:
        return indices
    if s.granularity == "coarse" or indices.size <= max_count:
        return indices
    targets = np.linspace(np.log(s.pressure_hpa[0]), np.log(s.pressure_hpa[indices[-1]]), max_count)
    picked = [int(indices[np.argmin(np.abs(np.log(s.pressure_hpa[indices]) - target))]) for target in targets]
    return np.unique(np.array(picked, dtype=int))


def wind_display_factor(display: DisplayConfig) -> float:
    from aircloumn_analyze.render.style import WIND_UNIT_FACTOR

    return WIND_UNIT_FACTOR[display.wind_unit]
