"""core.analyze：组装 AnalysisResult（03 第 4.3、5 节）。"""

from __future__ import annotations

import math

from aircloumn_analyze.core import parcels as parcels_mod
from aircloumn_analyze.core import thermo_indices, winter
from aircloumn_analyze.core.model import Sounding, Warning
from aircloumn_analyze.core.options import AnalysisOptions
from aircloumn_analyze.core.result import AnalysisResult, Value, not_applicable, ok, unavailable

PARCEL_ORDER = ("sb", "ml", "mu")


def analyze(sounding: Sounding, options: AnalysisOptions | None = None) -> AnalysisResult:
    """入口函数（03 第 4.3 节）：纯计算，不做 IO。"""
    opts = options if options is not None else AnalysisOptions()
    warnings: list[Warning] = list(sounding.warnings)
    parcel_results = {
        "sb": parcels_mod.lift_parcel(sounding, parcels_mod.surface_parcel(sounding), opts, warnings),
        "ml": parcels_mod.lift_parcel(sounding, parcels_mod.mixed_parcel(sounding, opts.ml_depth_hpa), opts, warnings),
        "mu": parcels_mod.lift_parcel(sounding, parcels_mod.most_unstable_parcel(sounding, opts.mu_depth_hpa), opts, warnings),
    }
    return AnalysisResult(
        source=_source(sounding),
        ground={"elev_m": sounding.ground.elev_m, "source": sounding.ground.source, "note": sounding.ground.note},
        profile_stats=_profile_stats(sounding),
        levels=_levels(sounding, parcel_results["sb"]),
        parcels={name: _parcel_values(result) for name, result in parcel_results.items()},
        indices=_indices(sounding, opts),
        options=opts.to_dict(),
        warnings=tuple(warnings),
    )


def _iso(value) -> str | None:
    return None if value is None else value.replace(microsecond=0).isoformat() + "Z"


def _source(s: Sounding) -> dict[str, object]:
    return {
        "kind": s.source_kind,
        "station_id": s.station_id,
        "station_name": s.station_name,
        "src": s.src,
        "nominal_time_utc": _iso(s.nominal_time_utc),
        "launch_time_utc": _iso(s.launch_time_utc),
    }


def _profile_stats(s: Sounding) -> dict[str, object]:
    return {
        "n_levels": len(s),
        "p_surface_hpa": s.p_surface_hpa,
        "p_top_hpa": s.p_top_hpa,
        "z_top_m_msl": s.z_top_m_msl,
        "granularity": s.granularity,
    }


def _levels(s: Sounding, sb: parcels_mod.ParcelResult | None) -> dict[str, dict[str, Value]]:
    levels: dict[str, dict[str, Value]] = {
        "surface": {
            "pressure_hpa": ok(s.pressure_hpa[0], "hPa"),
            "temperature_c": ok(s.temperature_c[0], "degC"),
            "dewpoint_c": _value(s.dewpoint_c[0], "degC"),
            "wind_dir_deg": _value(s.wind_dir_deg[0], "deg"),
            "wind_speed_ms": _value(s.wind_speed_ms[0], "m/s"),
        },
        "lcl": _unavailable_level() if sb is None else _level_group(s, sb.lcl_p, sb.lcl_z_agl),
        "lfc": _unavailable_level() if sb is None else _optional_level(s, sb.lfc_p, sb.lfc_z_agl),
        "el": _unavailable_level() if sb is None else _optional_level(s, sb.el_p, sb.el_z_agl),
    }
    p_ccl, t_ccl, t_conv = thermo_indices.ccl_and_convective_temperature(s)
    levels["ccl"] = {"pressure_hpa": _value(p_ccl, "hPa"), "temperature_c": _value(t_ccl, "degC")}
    levels["convective_temperature"] = {"temperature_c": _value(t_conv, "degC")}
    temp_levels = winter.temperature_levels(s)
    for name, level in temp_levels.items():
        levels[name] = _winter_group(level)
    levels["wbz"] = _winter_group(winter.wet_bulb_zero(s))
    depth = winter.hail_zone_depth(temp_levels)
    levels["hail_zone"] = {"depth_m": _value(depth, "m")}
    nose = winter.warm_nose(s, temp_levels["hgt_0c"])
    levels["warm_nose"] = {
        "present": ok(1.0 if nose is not None else 0.0, "1"),
        "top_pressure_hpa": _value(nose.top_pressure_hpa if nose else None, "hPa"),
        "top_height_m_agl": _value(nose.top_height_m_agl if nose else None, "m"),
        "max_temperature_c": _value(nose.max_temperature_c if nose else None, "degC"),
    }
    return levels


def _level_group(s: Sounding, pressure: float, z_agl: float) -> dict[str, Value]:
    z_msl = z_agl + s.ground.elev_m
    return {"pressure_hpa": ok(pressure, "hPa"), "height_m_msl": ok(z_msl, "m"), "height_m_agl": ok(z_agl, "m")}


def _unavailable_level() -> dict[str, Value]:
    return {key: unavailable(unit) for key, unit in (("pressure_hpa", "hPa"), ("height_m_msl", "m"), ("height_m_agl", "m"))}


def _optional_level(s: Sounding, pressure: float | None, z_agl: float | None) -> dict[str, Value]:
    if pressure is None or z_agl is None:
        return {key: not_applicable(unit) for key, unit in (("pressure_hpa", "hPa"), ("height_m_msl", "m"), ("height_m_agl", "m"))}
    return _level_group(s, pressure, z_agl)


def _winter_group(level: winter.Level | None) -> dict[str, Value]:
    if level is None:
        return {key: not_applicable(unit) for key, unit in (("pressure_hpa", "hPa"), ("height_m_msl", "m"), ("height_m_agl", "m"))}
    return {
        "pressure_hpa": ok(level.pressure_hpa, "hPa"),
        "height_m_msl": ok(level.height_m_msl, "m"),
        "height_m_agl": ok(level.height_m_agl, "m"),
    }


def _parcel_values(r: parcels_mod.ParcelResult | None) -> dict[str, Value]:
    if r is None:
        return {key: unavailable(unit) for key, unit in _PARCEL_UNITS.items()}
    return {
        "p0": ok(r.parcel.pressure_hpa, "hPa"),
        "t0": ok(r.parcel.temperature_c, "degC"),
        "td0": _value(r.parcel.dewpoint_c, "degC"),
        "theta_e": ok(r.parcel.theta_e_k, "K"),
        "lcl_p": ok(r.lcl_p, "hPa"),
        "lcl_z_agl": _value(r.lcl_z_agl, "m"),
        "lfc_p": _optional(r.lfc_p, "hPa"),
        "lfc_z_agl": _optional(r.lfc_z_agl, "m"),
        "el_p": _optional(r.el_p, "hPa"),
        "el_z_agl": _optional(r.el_z_agl, "m"),
        "cape": ok(r.cape, "J/kg"),
        "cin": ok(r.cin, "J/kg"),
        "li": _value(r.li, "K"),
    }


def _indices(s: Sounding, opts: AnalysisOptions) -> dict[str, Value]:
    dcape, dcape_source = thermo_indices.downdraft_cape(s)
    return {
        "showalter": _value(thermo_indices.showalter_index(s), "K"),
        "k_index": _value(thermo_indices.k_index(s), "degC"),
        "vertical_totals": _value(thermo_indices.vertical_totals(s), "degC"),
        "cross_totals": _value(thermo_indices.cross_totals(s), "degC"),
        "total_totals": _value(thermo_indices.total_totals(s), "degC"),
        "sweat_index": _value(thermo_indices.sweat_index(s), "1"),
        "pwat": _value(thermo_indices.precipitable_water(s, opts.pwat_top_hpa), "mm"),
        "dcape": _value(dcape, "J/kg"),
        "dcape_source_p": _value(dcape_source, "hPa"),
    }


_PARCEL_UNITS = {
    "p0": "hPa", "t0": "degC", "td0": "degC", "theta_e": "K", "lcl_p": "hPa", "lcl_z_agl": "m",
    "lfc_p": "hPa", "lfc_z_agl": "m", "el_p": "hPa", "el_z_agl": "m", "cape": "J/kg", "cin": "J/kg", "li": "K",
}


def _value(value: float | None, unit: str) -> Value:
    if value is None or not math.isfinite(value):
        return unavailable(unit)
    return ok(value, unit)


def _optional(value: float | None, unit: str) -> Value:
    return not_applicable(unit) if value is None else ok(value, unit)
