"""core.thermo：派生量与垂直插值（指标定义对照 §1–2；插值一律在 ln p 上线性）。"""

from __future__ import annotations

import numpy as np
from metpy.units import units
import metpy.calc as mpcalc

from aircloumn_analyze.core.model import Sounding

G = 9.80665


def pressure(s: Sounding):
    return s.pressure_hpa * units.hPa


def temperature(s: Sounding):
    return s.temperature_c * units.degC


def dewpoint(s: Sounding):
    return s.dewpoint_c * units.degC


def _magnitudes(quantity, unit: str) -> np.ndarray:
    return np.asarray(quantity.to(unit).m, dtype=np.float64)


def mixing_ratio(s: Sounding) -> np.ndarray:
    """混合比（kg/kg），由 T/Td 重新计算（01 第 3.6 节）。"""
    q = mpcalc.specific_humidity_from_dewpoint(pressure(s), dewpoint(s))
    return _magnitudes(mpcalc.mixing_ratio_from_specific_humidity(q), "")


def specific_humidity(s: Sounding) -> np.ndarray:
    return _magnitudes(mpcalc.specific_humidity_from_dewpoint(pressure(s), dewpoint(s)), "")


def potential_temperature(s: Sounding) -> np.ndarray:
    return _magnitudes(mpcalc.potential_temperature(pressure(s), temperature(s)), "K")


def equivalent_potential_temperature(s: Sounding) -> np.ndarray:
    return _magnitudes(mpcalc.equivalent_potential_temperature(pressure(s), temperature(s), dewpoint(s)), "K")


def virtual_temperature(s: Sounding) -> np.ndarray:
    """环境虚温（K）；露点缺测处为 NaN。"""
    return _magnitudes(mpcalc.virtual_temperature_from_dewpoint(pressure(s), temperature(s), dewpoint(s)), "K")


def wet_bulb_temperature(s: Sounding) -> np.ndarray:
    """湿球温度（℃），Normand 规则；露点缺测处为 NaN。"""
    result = np.full(len(s), np.nan)
    valid = np.isfinite(s.dewpoint_c)
    if valid.any():
        computed = mpcalc.wet_bulb_temperature(pressure(s)[valid], temperature(s)[valid], dewpoint(s)[valid])
        result[valid] = _magnitudes(computed, "degC")
    return result


def wet_bulb_at(s: Sounding, index: int) -> float:
    """单个层次的湿球温度（℃）；露点缺测返回 NaN。"""
    if not np.isfinite(s.dewpoint_c[index]):
        return float("nan")
    value = mpcalc.wet_bulb_temperature(
        float(s.pressure_hpa[index]) * units.hPa,
        float(s.temperature_c[index]) * units.degC,
        float(s.dewpoint_c[index]) * units.degC,
    )
    return float(value.to("degC").m)


def parcel_profile(s: Sounding, p0: float, t0: float, td0: float) -> np.ndarray:
    """气块抬升廓线（K）：干绝热到 LCL，其后湿绝热（MetPy parcel_profile）。"""
    profile = mpcalc.parcel_profile(pressure(s), t0 * units.degC, td0 * units.degC)
    return _magnitudes(profile, "K")


def parcel_virtual_temperature(s: Sounding, parcel_t_k: np.ndarray) -> np.ndarray:
    """气块虚温（K），按气块温度对应的饱和混合比（指标定义对照 §1）。"""
    parcel_t = parcel_t_k * units.K
    mixing = mpcalc.saturation_mixing_ratio(pressure(s), parcel_t)
    return _magnitudes(mpcalc.virtual_temperature(parcel_t, mixing), "K")


def lcl(p0: float, t0: float, td0: float) -> tuple[float, float]:
    """LCL 的气压（hPa）与温度（℃）。"""
    p_lcl, t_lcl = mpcalc.lcl(p0 * units.hPa, t0 * units.degC, td0 * units.degC)
    return float(p_lcl.to("hPa").m), float(t_lcl.to("degC").m)


def interp_logp(pressure_hpa: np.ndarray, values: np.ndarray, target_hpa: float) -> float:
    """在 ln p 上线性插值到目标气压；`pressure_hpa` 可为任意顺序。"""
    order = np.argsort(pressure_hpa)
    x = np.log(pressure_hpa[order])
    y = values[order]
    return float(np.interp(np.log(target_hpa), x, y))


def height_at_pressure(s: Sounding, target_hpa: float) -> float:
    return interp_logp(s.pressure_hpa, s.height_m, target_hpa)


def pressure_at_height(s: Sounding, height_m: float) -> float:
    """高度（MSL，米）→ 气压：ln p 随高度线性。"""
    return float(np.exp(np.interp(height_m, s.height_m, np.log(s.pressure_hpa))))


def height_agl_to_pressure(s: Sounding, height_agl_m: float) -> float:
    return pressure_at_height(s, height_agl_m + s.ground.elev_m)


def pressure_to_height_agl(s: Sounding, target_hpa: float) -> float:
    return height_at_pressure(s, target_hpa) - s.ground.elev_m


def has_level(s: Sounding, *levels_hpa: float) -> bool:
    """资料是否覆盖这些气压层（顶层气压 ≤ 各层 且 地面气压 ≥ 各层）。"""
    return all(s.p_top_hpa <= level <= s.p_surface_hpa for level in levels_hpa)


def state_at_pressure(s: Sounding, target_hpa: float) -> dict[str, float]:
    """目标气压处的各量（ln p 线性插值）。"""
    if not has_level(s, target_hpa):
        raise ValueError(f"气压 {target_hpa} hPa 超出资料范围 {s.p_top_hpa}–{s.p_surface_hpa} hPa")
    return {
        "pressure_hpa": target_hpa,
        "height_m": height_at_pressure(s, target_hpa),
        "temperature_c": interp_logp(s.pressure_hpa, s.temperature_c, target_hpa),
        "dewpoint_c": interp_logp(s.pressure_hpa, s.dewpoint_c, target_hpa),
        "u": interp_logp(s.pressure_hpa, s.u, target_hpa),
        "v": interp_logp(s.pressure_hpa, s.v, target_hpa),
        "wind_dir_deg": interp_logp(s.pressure_hpa, s.wind_dir_deg, target_hpa),
        "wind_speed_ms": interp_logp(s.pressure_hpa, s.wind_speed_ms, target_hpa),
    }
