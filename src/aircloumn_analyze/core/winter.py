"""core.winter：0/−10/−20 ℃ 层高度、WBZ、暖鼻、冰雹区（02 第 6 节；指标定义对照 §6）。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from aircloumn_analyze.core import thermo
from aircloumn_analyze.core.model import Sounding


@dataclass(frozen=True)
class Level:
    """一个特征层次：气压（hPa）、MSL 高度、AGL 高度（米）。"""

    pressure_hpa: float
    height_m_msl: float
    height_m_agl: float


@dataclass(frozen=True)
class WarmNose:
    """暖鼻：最低 0 ℃ 层之上的 > 0 ℃ 层。"""

    top_pressure_hpa: float
    top_height_m_msl: float
    top_height_m_agl: float
    max_temperature_c: float


def _level(s: Sounding, pressure: float) -> Level:
    z = thermo.height_at_pressure(s, pressure)
    return Level(pressure, z, z - s.ground.elev_m)


def first_crossing(s: Sounding, values: np.ndarray, target: float) -> Level | None:
    """自地面向上首次出现/穿越 target 的层次（ln p 上线性插值）；不存在返回 None。"""
    values = np.asarray(values, dtype=np.float64)
    valid = np.isfinite(values)
    diff = np.where(valid, values - target, np.nan)
    for i in range(len(s)):
        if valid[i] and diff[i] == 0:
            return _level(s, float(s.pressure_hpa[i]))
        if i + 1 < len(s) and valid[i] and valid[i + 1] and diff[i] * diff[i + 1] < 0:
            fraction = diff[i] / (diff[i] - diff[i + 1])
            ln_p = np.log(s.pressure_hpa[i]) + fraction * (np.log(s.pressure_hpa[i + 1]) - np.log(s.pressure_hpa[i]))
            return _level(s, float(np.exp(ln_p)))
    return None


def temperature_levels(s: Sounding) -> dict[str, Level | None]:
    return {
        "hgt_0c": first_crossing(s, s.temperature_c, 0.0),
        "hgt_m10c": first_crossing(s, s.temperature_c, -10.0),
        "hgt_m20c": first_crossing(s, s.temperature_c, -20.0),
    }


def wet_bulb_zero(s: Sounding) -> Level | None:
    """湿球 0 ℃ 层：自地面向上逐层计算湿球温度直到首次穿越（避免对整条廓线求解湿绝热 ODE）。"""
    tw_lower = thermo.wet_bulb_at(s, 0)
    if np.isfinite(tw_lower) and tw_lower == 0.0:
        return _level(s, float(s.pressure_hpa[0]))
    for i in range(1, len(s)):
        tw_upper = thermo.wet_bulb_at(s, i)
        if np.isfinite(tw_lower) and np.isfinite(tw_upper) and tw_lower * tw_upper <= 0.0 and not (tw_lower == 0.0 and tw_upper == 0.0):
            fraction = tw_lower / (tw_lower - tw_upper)
            ln_p = np.log(s.pressure_hpa[i - 1]) + fraction * (np.log(s.pressure_hpa[i]) - np.log(s.pressure_hpa[i - 1]))
            return _level(s, float(np.exp(ln_p)))
        tw_lower = tw_upper
        if s.temperature_c[i] < -10.0:
            return None
    return None


def warm_nose(s: Sounding, freezing: Level | None) -> WarmNose | None:
    """在最低 0 ℃ 层之上寻找 T > 0 的层；存在则给出其顶层（再次降到 0 ℃ 处）与最大温度。"""
    if freezing is None:
        return None
    above = s.pressure_hpa < freezing.pressure_hpa
    t_above = s.temperature_c[above]
    p_above = s.pressure_hpa[above]
    warm = np.flatnonzero(np.isfinite(t_above) & (t_above > 0.0))
    if warm.size == 0:
        return None
    first = int(warm[0])
    last = first
    for i in range(first + 1, len(t_above)):
        if np.isfinite(t_above[i]) and t_above[i] > 0.0:
            last = i
        elif np.isfinite(t_above[i]) and t_above[i] <= 0.0:
            break
    if last + 1 < len(p_above):
        bottom_index = int(np.flatnonzero(above)[0])
        i = bottom_index + last
        ln_p = _crossing_between(s.temperature_c[i], s.temperature_c[i + 1], s.pressure_hpa[i], s.pressure_hpa[i + 1])
        top = _level(s, float(np.exp(ln_p)))
    else:
        top = _level(s, float(p_above[last]))
    return WarmNose(
        top_pressure_hpa=top.pressure_hpa,
        top_height_m_msl=top.height_m_msl,
        top_height_m_agl=top.height_m_agl,
        max_temperature_c=float(np.max(t_above[first : last + 1])),
    )


def hail_zone_depth(levels: dict[str, Level | None]) -> float | None:
    zero, minus20 = levels["hgt_0c"], levels["hgt_m20c"]
    if zero is None or minus20 is None:
        return None
    return minus20.height_m_msl - zero.height_m_msl


def _crossing_between(t_lower: float, t_upper: float, p_lower: float, p_upper: float) -> float:
    fraction = t_lower / (t_lower - t_upper)
    return np.log(p_lower) + fraction * (np.log(p_upper) - np.log(p_lower))
