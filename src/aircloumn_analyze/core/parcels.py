"""core.parcels：气块、LCL/LFC/EL、CAPE/CIN、LI（02 第 3.3 节；指标定义对照 §3–4）。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from metpy.units import units
import metpy.calc as mpcalc

from aircloumn_analyze.core import thermo
from aircloumn_analyze.core.model import Sounding, Warning
from aircloumn_analyze.core.options import AnalysisOptions

LI_LEVEL_HPA = 500.0


@dataclass(frozen=True)
class Parcel:
    pressure_hpa: float
    temperature_c: float
    dewpoint_c: float
    theta_e_k: float


@dataclass(frozen=True)
class ParcelResult:
    parcel: Parcel
    lcl_p: float
    lcl_z_agl: float
    lfc_p: float | None
    lfc_z_agl: float | None
    el_p: float | None
    el_z_agl: float | None
    cape: float
    cin: float
    li: float | None
    el_above_top: bool


def _theta_e(p0: float, t0: float, td0: float) -> float:
    value = mpcalc.equivalent_potential_temperature(p0 * units.hPa, t0 * units.degC, td0 * units.degC)
    return float(value.to("K").m)


def surface_parcel(s: Sounding) -> Parcel | None:
    return parcel_at(s, 0)


def parcel_at(s: Sounding, index: int) -> Parcel | None:
    """露点缺测的层无法定义气块，返回 None。"""
    if not np.isfinite(s.dewpoint_c[index]):
        return None
    p0 = float(s.pressure_hpa[index])
    t0 = float(s.temperature_c[index])
    td0 = float(s.dewpoint_c[index])
    return Parcel(p0, t0, td0, _theta_e(p0, t0, td0))


def mixed_parcel(s: Sounding, depth_hpa: float) -> Parcel | None:
    """最低 depth_hPa 的质量加权平均气块（MetPy mixed_parcel）；层内露点缺测时不可用。"""
    if not np.all(np.isfinite(s.dewpoint_c[s.pressure_hpa >= s.p_surface_hpa - depth_hpa])):
        return None
    p, t, td = mpcalc.mixed_parcel(thermo.pressure(s), thermo.temperature(s), thermo.dewpoint(s), depth=depth_hpa * units.hPa)
    p0 = float(p.to("hPa").m)
    t0 = float(t.to("degC").m)
    td0 = float(td.to("degC").m)
    return Parcel(p0, t0, td0, _theta_e(p0, t0, td0))


def most_unstable_parcel(s: Sounding, depth_hpa: float) -> Parcel | None:
    """最低 depth_hPa 内 θe 最大处（并列取最低层）；全部露点缺测时不可用。"""
    theta_e = np.where(np.isfinite(s.dewpoint_c), thermo.equivalent_potential_temperature(s), np.nan)
    limit = s.p_surface_hpa - depth_hpa
    candidates = np.flatnonzero((s.pressure_hpa >= limit) & np.isfinite(theta_e) & np.isfinite(s.dewpoint_c))
    if candidates.size == 0:
        return None
    best = candidates[0]
    for i in candidates[1:]:
        if theta_e[i] > theta_e[best]:
            best = i
    return parcel_at(s, int(best))


def lift_parcel(s: Sounding, parcel: Parcel | None, options: AnalysisOptions, warnings: list[Warning]) -> ParcelResult | None:
    """抬升气块并计算 LCL/LFC/EL/CAPE/CIN/LI。CAPE/CIN 为自研的高度梯形积分，交叉点用 MetPy 的 LFC/EL。"""
    if parcel is None:
        return None
    virtual = options.virtual_correction
    pressure = s.pressure_hpa
    env_k = thermo.virtual_temperature(s) if virtual else s.temperature_c + 273.15
    parcel_k = thermo.parcel_profile(s, parcel.pressure_hpa, parcel.temperature_c, parcel.dewpoint_c)
    parcel_k = thermo.parcel_virtual_temperature(s, parcel_k) if virtual else parcel_k

    above = pressure <= parcel.pressure_hpa + 1e-9
    p_i = pressure[above]
    z_i = s.height_m[above]
    env_i = env_k[above]
    parcel_i = parcel_k[above]
    if not np.isclose(p_i[0], parcel.pressure_hpa):
        z0 = thermo.height_at_pressure(s, parcel.pressure_hpa)
        env0 = thermo.interp_logp(pressure, env_k, parcel.pressure_hpa)
        parcel0 = thermo.interp_logp(pressure, parcel_k, parcel.pressure_hpa)
        p_i = np.concatenate([[parcel.pressure_hpa], p_i])
        z_i = np.concatenate([[z0], z_i])
        env_i = np.concatenate([[env0], env_i])
        parcel_i = np.concatenate([[parcel0], parcel_i])
    if np.isnan(env_i).any():
        env_i = _fill_from_parcel(env_i, parcel_i)

    dewpoint_q = (s.dewpoint_c + 273.15)[above] * units.K
    pressure_q = p_i * units.hPa
    env_q = env_i * units.K
    parcel_q = parcel_i * units.K
    lfc_hpa = _crossing(mpcalc.lfc, pressure_q, env_q, dewpoint_q, parcel_q, "bottom")
    el_above_top = False
    lfc_out: float | None = None
    el_out: float | None = None
    cape = 0.0
    cin = _integrate_buoyancy(z_i, env_i, parcel_i, p_i, p_top=max(p_i[-1], options.cin_top_hpa), p_bottom=None, sign=-1)
    if lfc_hpa is not None:
        el_hpa = _crossing(mpcalc.el, pressure_q, env_q, dewpoint_q, parcel_q, "top")
        if el_hpa is None and parcel_i[-1] > env_i[-1]:
            el_hpa = float(p_i[-1])
            el_above_top = True
            warnings.append(Warning("el_above_top", f"气块在资料顶层 {el_hpa:g} hPa 仍为正浮力，EL 取资料顶层"))
        if el_hpa is not None:
            lfc_out, el_out = lfc_hpa, el_hpa
            cape = _integrate_buoyancy(z_i, env_i, parcel_i, p_i, p_top=el_hpa, p_bottom=lfc_hpa, sign=1)
            cin = _integrate_buoyancy(z_i, env_i, parcel_i, p_i, p_top=lfc_hpa, p_bottom=None, sign=-1)

    lcl_p, _ = thermo.lcl(parcel.pressure_hpa, parcel.temperature_c, parcel.dewpoint_c)
    lcl_z_agl = thermo.pressure_to_height_agl(s, lcl_p) if thermo.has_level(s, lcl_p) else float("nan")

    li = None
    if thermo.has_level(s, LI_LEVEL_HPA) and LI_LEVEL_HPA <= parcel.pressure_hpa:
        li = thermo.interp_logp(pressure, env_k, LI_LEVEL_HPA) - thermo.interp_logp(pressure, parcel_k, LI_LEVEL_HPA)

    return ParcelResult(
        parcel=parcel,
        lcl_p=lcl_p,
        lcl_z_agl=lcl_z_agl,
        lfc_p=lfc_out,
        lfc_z_agl=thermo.pressure_to_height_agl(s, lfc_out) if lfc_out is not None else None,
        el_p=el_out,
        el_z_agl=thermo.pressure_to_height_agl(s, el_out) if el_out is not None else None,
        cape=cape,
        cin=cin,
        li=li,
        el_above_top=el_above_top,
    )


def _crossing(func, pressure_q, env_q, dewpoint_q, parcel_q, which: str) -> float | None:
    value, _ = func(pressure_q, env_q, dewpoint_q, parcel_q, which=which)
    hpa = float(value.to("hPa").m)
    return hpa if np.isfinite(hpa) else None


def _fill_from_parcel(env: np.ndarray, parcel: np.ndarray) -> np.ndarray:
    filled = env.copy()
    missing = ~np.isfinite(filled)
    filled[missing] = parcel[missing]
    return filled


def _integrate_buoyancy(
    z: np.ndarray,
    env_k: np.ndarray,
    parcel_k: np.ndarray,
    p: np.ndarray,
    *,
    p_top: float,
    p_bottom: float | None,
    sign: int,
) -> float:
    """在 [p_top, p_bottom]（气压区间）内按高度做梯形积分，只累计 sign 指定方向的浮力层；交叉点按 ln p 插值插入。返回值带符号（CAPE ≥ 0，CIN ≤ 0）。"""
    bottom = float(p_bottom) if p_bottom is not None else float(p[0])
    top = float(p_top)
    p_grid = p[(p <= bottom + 1e-9) & (p >= top - 1e-9)]
    p_grid = np.concatenate([[bottom], p_grid, [top]])
    order = np.argsort(-p_grid, kind="stable")
    p_grid = p_grid[order]
    z_grid = np.interp(np.log(p_grid), np.log(p[::-1]), z[::-1])
    env_grid = np.array([thermo.interp_logp(p, env_k, value) for value in p_grid])
    parcel_grid = np.array([thermo.interp_logp(p, parcel_k, value) for value in p_grid])
    buoyancy = (parcel_grid - env_grid) / env_grid * thermo.G
    total = 0.0
    for i in range(len(p_grid) - 1):
        dz = z_grid[i + 1] - z_grid[i]
        mean_b = 0.5 * (buoyancy[i] + buoyancy[i + 1])
        if dz > 0 and sign * mean_b > 0:
            total += mean_b * dz
    return total
