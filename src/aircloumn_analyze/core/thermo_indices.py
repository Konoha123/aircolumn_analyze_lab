"""core.thermo_indices：稳定度与湿度指数（02 第 3.4 节；指标定义对照 §4）。"""

from __future__ import annotations

import numpy as np
from metpy.units import units
import metpy.calc as mpcalc
from pint import DimensionalityError as PintDimensionalityError

from aircloumn_analyze.core import thermo
from aircloumn_analyze.core.model import Sounding


def _scalar(quantity, unit: str) -> float:
    try:
        magnitude = quantity.to(unit).m
    except PintDimensionalityError:
        magnitude = quantity.m
    return float(np.asarray(magnitude).ravel()[0])


def _optional(quantity, unit: str) -> float | None:
    value = _scalar(quantity, unit)
    return value if np.isfinite(value) else None


def showalter_index(s: Sounding) -> float | None:
    """肖尔特指数（K）：850→500 hPa。"""
    if not thermo.has_level(s, 850.0, 500.0) or not _dewpoint_available(s, 850.0):
        return None
    return _optional(mpcalc.showalter_index(thermo.pressure(s), thermo.temperature(s), thermo.dewpoint(s)), "K")


def k_index(s: Sounding) -> float | None:
    """K 指数（℃）。"""
    if not thermo.has_level(s, 850.0, 700.0, 500.0) or not _dewpoint_available(s, 850.0, 700.0):
        return None
    return _optional(mpcalc.k_index(thermo.pressure(s), thermo.temperature(s), thermo.dewpoint(s)), "degC")


def vertical_totals(s: Sounding) -> float | None:
    if not thermo.has_level(s, 850.0, 500.0):
        return None
    return _optional(mpcalc.vertical_totals(thermo.pressure(s), thermo.temperature(s)), "degC")


def cross_totals(s: Sounding) -> float | None:
    if not thermo.has_level(s, 850.0, 500.0) or not _dewpoint_available(s, 850.0):
        return None
    return _optional(mpcalc.cross_totals(thermo.pressure(s), thermo.temperature(s), thermo.dewpoint(s)), "degC")


def total_totals(s: Sounding) -> float | None:
    vt, ct = vertical_totals(s), cross_totals(s)
    return None if vt is None or ct is None else vt + ct


def sweat_index(s: Sounding) -> float | None:
    """强天气威胁指数（Miller 1972）；850/500 hPa 风缺测时不可用。"""
    if not thermo.has_level(s, 850.0, 500.0) or not _dewpoint_available(s, 850.0):
        return None
    for level in (850.0, 500.0):
        for field in ("wind_speed_ms", "wind_dir_deg"):
            if not np.isfinite(thermo.interp_logp(s.pressure_hpa, getattr(s, field), level)):
                return None
    speed = s.wind_speed_ms * units("m/s")
    direction = s.wind_dir_deg * units("deg")
    value = mpcalc.sweat_index(thermo.pressure(s), thermo.temperature(s), thermo.dewpoint(s), speed, direction)
    return _optional(value, "")


def precipitable_water(s: Sounding, top_hpa: float | None = None) -> float | None:
    """可降水量（mm）：地面至 top_hpa（默认资料顶层）；层内露点缺测时不可用；top_hpa 不低于地面气压时不可用。"""
    if top_hpa is not None and top_hpa >= s.p_surface_hpa:
        return None
    top = s.p_top_hpa if top_hpa is None else max(top_hpa, s.p_top_hpa)
    layer = (s.pressure_hpa >= top - 1e-9) & (s.pressure_hpa <= s.p_surface_hpa + 1e-9)
    if not np.all(np.isfinite(s.dewpoint_c[layer])):
        return None
    value = mpcalc.precipitable_water(thermo.pressure(s)[layer], thermo.dewpoint(s)[layer], top=top * units.hPa)
    return _optional(value, "mm")


def _dewpoint_available(s: Sounding, *levels_hpa: float) -> bool:
    return all(np.isfinite(thermo.interp_logp(s.pressure_hpa, s.dewpoint_c, level)) for level in levels_hpa)


def downdraft_cape(s: Sounding) -> tuple[float | None, float | None]:
    """DCAPE（J/kg）及其下沉源气压（hPa）：MetPy 定义（700–500 hPa 间 θe 最低处）。"""
    if not thermo.has_level(s, 700.0, 500.0) or not np.all(np.isfinite(s.dewpoint_c)):
        return None, None
    dcape, down_pressure, _ = mpcalc.downdraft_cape(thermo.pressure(s), thermo.temperature(s), thermo.dewpoint(s))
    source = float(np.asarray(down_pressure.to("hPa").m).ravel()[-1])
    return _optional(dcape, "J/kg"), source


def ccl_and_convective_temperature(s: Sounding) -> tuple[float | None, float | None, float | None]:
    """CCL 气压（hPa）、CCL 温度（℃）、对流温度（℃）：MetPy ccl(which='top')。"""
    if not np.isfinite(s.dewpoint_c[0]):
        return None, None, None
    p_ccl, t_ccl, t_conv = mpcalc.ccl(thermo.pressure(s), thermo.temperature(s), thermo.dewpoint(s))
    values = [_scalar(p_ccl, "hPa"), _scalar(t_ccl, "degC"), _scalar(t_conv, "degC")]
    if not np.all(np.isfinite(values)):
        return None, None, None
    return values[0], values[1], values[2]
