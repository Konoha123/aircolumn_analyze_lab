"""render.format：把 AnalysisResult 中的量按 DisplayConfig 格式化为（文本，显示单位）。"""

from __future__ import annotations

from aircloumn_analyze.core.result import Value
from aircloumn_analyze.render.style import (
    HEIGHT_UNIT_FACTOR,
    WIND_UNIT_FACTOR,
    format_value,
    label,
)

KIND_WIND = "wind"
KIND_HEIGHT = "height"
KIND_SAME = "same"


def convert(value: float, kind: str, display) -> tuple[float, str]:
    """按量的种类换算到显示单位；`same` 表示原样。"""
    if kind == KIND_WIND:
        return value * WIND_UNIT_FACTOR[display.wind_unit], display.wind_unit
    if kind == KIND_HEIGHT:
        return value * HEIGHT_UNIT_FACTOR[display.height_unit], display.height_unit
    return value, ""


def describe(value: Value, unit_suffix: str, kind: str, display, decimals: int) -> tuple[str, str]:
    """返回（数值文本，带单位的单位文本）；非 ok 状态显示为“—”。"""
    if value.status != "ok" or value.value is None:
        return label(display.lang, "not_available"), ""
    shown, unit = convert(value.value, kind, display)
    return format_value(shown, decimals), f"{unit}{unit_suffix}" if unit else unit_suffix
