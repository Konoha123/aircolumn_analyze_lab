"""core.wind：平均风、深层剪切、Bunkers/Corfidi 风暴运动、SRH、有效入流层、EBWD、SRW、临界角（02 第 3.5 节；指标定义对照 §5）。"""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from aircloumn_analyze.core import parcels as parcels_mod
from aircloumn_analyze.core import thermo
from aircloumn_analyze.core.model import Sounding
from aircloumn_analyze.core.options import AnalysisOptions

EIL_CANDIDATE_STEP_HPA = 2.0
EIL_SEARCH_DEPTH_HPA = 600.0
CRITICAL_ANGLE_TOP_M = 500.0


@dataclass(frozen=True)
class Vector:
    """风矢量：u、v（m/s）与其大小、风向（来向，°）。"""

    u: float
    v: float

    @property
    def magnitude(self) -> float:
        return math.hypot(self.u, self.v)

    @property
    def direction(self) -> float:
        return math.degrees(math.atan2(-self.u, -self.v)) % 360.0


@dataclass(frozen=True)
class EffectiveInflowLayer:
    bottom_pressure_hpa: float
    top_pressure_hpa: float
    bottom_height_m_agl: float
    top_height_m_agl: float


@dataclass(frozen=True)
class StormMotion:
    rm: Vector
    lm: Vector
    mean_0_6km: Vector


def wind_at_height(s: Sounding, height_agl_m: float) -> Vector | None:
    """AGL 高度处的风（ln p 插值）；低于最低层取最低层，高于资料顶层返回 None。"""
    if height_agl_m > s.height_agl_m[-1]:
        return None
    if height_agl_m <= s.height_agl_m[0]:
        return Vector(float(s.u[0]), float(s.v[0]))
    p = thermo.height_agl_to_pressure(s, height_agl_m)
    return Vector(thermo.interp_logp(s.pressure_hpa, s.u, p), thermo.interp_logp(s.pressure_hpa, s.v, p))


def _layer_grid(s: Sounding, p_bottom: float, p_top: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray] | None:
    """层次 [p_top, p_bottom] 内的气压网格（含插值端点）及对应 u、v、高度。"""
    if p_top >= p_bottom:
        return None
    inside = (s.pressure_hpa < p_bottom) & (s.pressure_hpa > p_top)
    p = np.concatenate([[p_bottom], s.pressure_hpa[inside], [p_top]])
    u = np.concatenate([[thermo.interp_logp(s.pressure_hpa, s.u, p_bottom)], s.u[inside], [thermo.interp_logp(s.pressure_hpa, s.u, p_top)]])
    v = np.concatenate([[thermo.interp_logp(s.pressure_hpa, s.v, p_bottom)], s.v[inside], [thermo.interp_logp(s.pressure_hpa, s.v, p_top)]])
    z = np.concatenate([[thermo.height_at_pressure(s, p_bottom)], s.height_m[inside], [thermo.height_at_pressure(s, p_top)]])
    if not (np.isfinite(u).all() and np.isfinite(v).all()):
        return None
    return p, u, v, z


def mean_wind(s: Sounding, bottom_agl_m: float, top_agl_m: float, weighted: str = "npw") -> Vector | None:
    """层内平均风：`npw` = ∫A dp / ∫dp；`pw` = ∫A p dp / ∫p dp（指标定义对照 §5）。"""
    top = wind_at_height(s, top_agl_m)
    if top is None:
        return None
    p_bottom = s.p_surface_hpa if bottom_agl_m <= s.height_agl_m[0] else thermo.height_agl_to_pressure(s, bottom_agl_m)
    p_top = thermo.height_agl_to_pressure(s, top_agl_m)
    grid = _layer_grid(s, p_bottom, p_top)
    if grid is None:
        return None
    p, u, v, _ = grid
    weights = p if weighted == "pw" else np.ones_like(p)
    denom = np.trapezoid(weights, p)
    if abs(denom) < 1e-12:
        return None
    return Vector(float(np.trapezoid(u * weights, p) / denom), float(np.trapezoid(v * weights, p) / denom))


def mean_wind_pressure(s: Sounding, bottom_hpa: float, top_hpa: float) -> Vector | None:
    """按气压区间 [top_hpa, bottom_hpa] 的非气压加权平均风。"""
    if top_hpa >= bottom_hpa or top_hpa < s.p_top_hpa:
        return None
    grid = _layer_grid(s, min(bottom_hpa, s.p_surface_hpa), top_hpa)
    if grid is None:
        return None
    p, u, v, _ = grid
    denom = np.trapezoid(np.ones_like(p), p)
    if abs(denom) < 1e-12:
        return None
    return Vector(float(np.trapezoid(u, p) / denom), float(np.trapezoid(v, p) / denom))


def bulk_shear(s: Sounding, bottom_agl_m: float, top_agl_m: float) -> Vector | None:
    """深层矢量差剪切：层顶风减层底风。"""
    top = wind_at_height(s, top_agl_m)
    bottom = wind_at_height(s, bottom_agl_m)
    if top is None or bottom is None:
        return None
    return Vector(top.u - bottom.u, top.v - bottom.v)


def bunkers_storm_motion(s: Sounding, deviation: float = 7.5) -> StormMotion | None:
    """SHARPpy `non_parcel_bunkers_motion`（ID 方法）：0–6 km 非气压加权平均风 ± 偏离量，方向垂直于地面–6 km 剪切矢量。"""
    mean = mean_wind(s, 0.0, 6000.0, "npw")
    shear = bulk_shear(s, 0.0, 6000.0)
    if mean is None or shear is None or shear.magnitude == 0.0:
        return None
    scale = deviation / shear.magnitude
    offset = Vector(shear.v * scale, -shear.u * scale)
    return StormMotion(rm=Vector(mean.u + offset.u, mean.v + offset.v), lm=Vector(mean.u - offset.u, mean.v - offset.v), mean_0_6km=mean)


def corfidi_vectors(s: Sounding, low_top_km: float = 1.5, cloud_top_hpa: float = 300.0) -> tuple[Vector, Vector] | None:
    """SHARPpy `corfidi_mcs_motion`：云层平均风（地面或 850 → cloud_top_hPa）；低层 = 地面 → low_top_km。"""
    cloud_base = s.p_surface_hpa if s.p_surface_hpa < 850.0 else 850.0
    cloud = mean_wind_pressure(s, cloud_base, cloud_top_hpa)
    low = mean_wind(s, 0.0, low_top_km * 1000.0, "npw")
    if cloud is None or low is None:
        return None
    up = Vector(cloud.u - low.u, cloud.v - low.v)
    return up, Vector(cloud.u + up.u, cloud.v + up.v)


def storm_relative_helicity(s: Sounding, lower_agl_m: float, upper_agl_m: float, motion: Vector) -> tuple[float, float, float] | None:
    """SHARPpy `helicity`：Σ[(u_{k+1}−c_u)(v_k−c_v) − (u_k−c_u)(v_{k+1}−c_v)]，返回（合计，正部，负部）。"""
    top = wind_at_height(s, upper_agl_m)
    if top is None:
        return None
    p_lower = s.p_surface_hpa if lower_agl_m <= s.height_agl_m[0] else thermo.height_agl_to_pressure(s, lower_agl_m)
    grid = _layer_grid(s, p_lower, thermo.height_agl_to_pressure(s, upper_agl_m))
    if grid is None:
        return None
    _, u, v, _ = grid
    sru = u - motion.u
    srv = v - motion.v
    layers = (sru[1:] * srv[:-1]) - (sru[:-1] * srv[1:])
    positive = float(layers[layers > 0].sum())
    negative = float(layers[layers < 0].sum())
    return positive + negative, positive, negative


def effective_inflow_layer(s: Sounding, options: AnalysisOptions, warnings: list) -> EffectiveInflowLayer | None:
    """SHARPpy `effective_inflow_layer`：逐层抬升气块，CAPE ≥ 阈值且 CIN > 阈值的连续层；MU 气块不满足则不存在。"""
    cape_min = options.eil_cape_threshold
    cin_min = options.eil_cin_threshold
    mu = parcels_mod.most_unstable_parcel(s, options.mu_depth_hpa)
    mu_result = parcels_mod.lift_parcel(s, mu, options, warnings)
    if mu_result is None or mu_result.cape < cape_min or mu_result.cin <= cin_min:
        return None
    limit = s.p_surface_hpa - EIL_SEARCH_DEPTH_HPA
    candidates = [0]
    for i in range(1, len(s)):
        if s.pressure_hpa[i] < limit:
            break
        if s.pressure_hpa[candidates[-1]] - s.pressure_hpa[i] >= EIL_CANDIDATE_STEP_HPA:
            candidates.append(i)

    def passes(i: int) -> bool:
        result = parcels_mod.lift_parcel(s, parcels_mod.parcel_at(s, i), options, warnings)
        return result is not None and result.cape >= cape_min and result.cin > cin_min

    bottom_index = next((i for i in candidates if passes(i)), None)
    if bottom_index is None:
        return None
    top_index = bottom_index
    for i in candidates:
        if s.pressure_hpa[i] >= s.pressure_hpa[bottom_index]:
            continue
        if passes(i):
            top_index = i
        else:
            break
    if top_index == bottom_index:
        return None
    return EffectiveInflowLayer(
        bottom_pressure_hpa=float(s.pressure_hpa[bottom_index]),
        top_pressure_hpa=float(s.pressure_hpa[top_index]),
        bottom_height_m_agl=float(s.height_agl_m[bottom_index]),
        top_height_m_agl=float(s.height_agl_m[top_index]),
    )


def effective_bulk_shear(s: Sounding, eil: EffectiveInflowLayer | None, el_height_agl_m: float | None) -> Vector | None:
    """SHARPpy `ebwd`：入流层底 → 入流层底与 MU EL 高度中点的风矢量差。"""
    if eil is None or el_height_agl_m is None:
        return None
    midpoint = eil.bottom_height_m_agl + 0.5 * (el_height_agl_m - eil.bottom_height_m_agl)
    return bulk_shear(s, eil.bottom_height_m_agl, midpoint)


def storm_relative_wind(mean: Vector | None, motion: Vector | None) -> Vector | None:
    if mean is None or motion is None:
        return None
    return Vector(mean.u - motion.u, mean.v - motion.v)


def critical_angle(s: Sounding, motion: Vector) -> float | None:
    """MetPy `critical_angle`：0–500 m 剪切矢量与（风暴运动 − 地面风）的夹角（°）。"""
    shear = bulk_shear(s, 0.0, CRITICAL_ANGLE_TOP_M)
    if shear is None or shear.magnitude == 0.0:
        return None
    inflow = Vector(motion.u - float(s.u[0]), motion.v - float(s.v[0]))
    norm = inflow.magnitude
    if norm == 0.0 or not math.isfinite(norm):
        return None
    cosine = (shear.u * inflow.u + shear.v * inflow.v) / (shear.magnitude * norm)
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def resolve_storm_motion(s: Sounding, options: AnalysisOptions) -> Vector | None:
    """按 `options.storm_motion` 返回 SRH/SRW 所用的风暴运动矢量。"""
    choice = options.storm_motion
    if choice == "user":
        if options.storm_motion_u is None or options.storm_motion_v is None:
            return None
        return Vector(options.storm_motion_u, options.storm_motion_v)
    if choice in ("bunkers_rm", "bunkers_lm"):
        bunkers = bunkers_storm_motion(s, options.bunkers_deviation)
        if bunkers is None:
            return None
        return bunkers.rm if choice == "bunkers_rm" else bunkers.lm
    corfidi = corfidi_vectors(s, options.corfidi_low_top_km, options.corfidi_cloud_top_hpa)
    if corfidi is None:
        return None
    return corfidi[0] if choice == "corfidi_up" else corfidi[1]
