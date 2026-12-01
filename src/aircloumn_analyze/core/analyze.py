"""core.analyze：组装 AnalysisResult（03 第 4.3、5 节）。"""

from __future__ import annotations

import math

import numpy as np

from aircloumn_analyze.core import parcels as parcels_mod
from aircloumn_analyze.core import thermo_indices, wind as wind_mod, winter
from aircloumn_analyze.core.model import Sounding, Warning
from aircloumn_analyze.core.options import AnalysisOptions
from aircloumn_analyze.core.result import (
    AnalysisResult,
    CclValues,
    EffectiveInflowLayerValues,
    GroundInfo,
    Indices,
    LevelValues,
    Levels,
    ParcelValues,
    Parcels,
    ProfileStats,
    SourceInfo,
    SrhValues,
    SurfaceValues,
    Value,
    VectorValues,
    WarmNoseValues,
    Wind,
    not_applicable,
    ok,
    optional,
    unavailable,
)


def analyze(sounding: Sounding, options: AnalysisOptions | None = None) -> AnalysisResult:
    """入口函数（03 第 4.3 节）：纯计算，不做 IO。"""
    opts = options if options is not None else AnalysisOptions()
    warnings: list[Warning] = list(sounding.warnings)
    sb = parcels_mod.lift_parcel(sounding, parcels_mod.surface_parcel(sounding), opts, warnings)
    ml = parcels_mod.lift_parcel(sounding, parcels_mod.mixed_parcel(sounding, opts.ml_depth_hpa), opts, warnings)
    mu = parcels_mod.lift_parcel(sounding, parcels_mod.most_unstable_parcel(sounding, opts.mu_depth_hpa), opts, warnings)
    return AnalysisResult(
        source=_source(sounding),
        ground=GroundInfo(elev_m=sounding.ground.elev_m, source=sounding.ground.source, note=sounding.ground.note),
        profile_stats=ProfileStats(
            n_levels=len(sounding),
            p_surface_hpa=sounding.p_surface_hpa,
            p_top_hpa=sounding.p_top_hpa,
            z_top_m_msl=sounding.z_top_m_msl,
            granularity=sounding.granularity,
        ),
        levels=_levels(sounding, sb),
        parcels=Parcels(sb=_parcel_values(sb), ml=_parcel_values(ml), mu=_parcel_values(mu)),
        indices=_indices(sounding, opts),
        wind=_wind(sounding, opts, mu, warnings),
        options=opts,
        warnings=tuple(warnings),
    )


def _source(sounding: Sounding) -> SourceInfo:
    """03 第 5 节：站点坐标取 Sounding.station_lat/lon，缺失时以清洗后首行经纬度兜底（DEC-42）。"""
    return SourceInfo(
        kind=sounding.source_kind,
        station_id=sounding.station_id,
        station_name=sounding.station_name,
        src=sounding.src,
        lat=sounding.station_lat if sounding.station_lat is not None else _first_level(sounding.lat),
        lon=sounding.station_lon if sounding.station_lon is not None else _first_level(sounding.lon),
        nominal_time_utc=sounding.nominal_time_utc,
        launch_time_utc=sounding.launch_time_utc,
    )


def _first_level(values: np.ndarray) -> float | None:
    value = float(values[0]) if values.size else math.nan
    return value if math.isfinite(value) else None


def _value(value: float | None, unit: str) -> Value:
    if value is None or not math.isfinite(value):
        return unavailable(unit)
    return ok(value, unit)


def _level_values(pressure: float | None, z_msl: float | None, z_agl: float | None, missing: Value) -> LevelValues:
    if pressure is None or z_msl is None or z_agl is None:
        return LevelValues(missing, missing, missing)
    return LevelValues(ok(pressure, "hPa"), ok(z_msl, "m"), ok(z_agl, "m"))


def _parcel_level(s: Sounding, pressure: float | None, z_agl: float | None) -> LevelValues:
    z_msl = z_agl + s.ground.elev_m if (z_agl is not None and math.isfinite(z_agl)) else None
    return _level_values(pressure, z_msl, z_agl if z_msl is not None else None, not_applicable("m"))


def _winter_level(level: winter.Level | None) -> LevelValues:
    if level is None:
        return LevelValues(not_applicable("hPa"), not_applicable("m"), not_applicable("m"))
    return LevelValues(ok(level.pressure_hpa, "hPa"), ok(level.height_m_msl, "m"), ok(level.height_m_agl, "m"))


def _levels(s: Sounding, sb: parcels_mod.ParcelResult | None) -> Levels:
    p_ccl, t_ccl, t_conv = thermo_indices.ccl_and_convective_temperature(s)
    temp_levels = winter.temperature_levels(s)
    nose = winter.warm_nose(s, temp_levels["hgt_0c"])
    if sb is None:
        lcl = lfc = _level_values(None, None, None, unavailable("m"))
    else:
        lcl = _parcel_level(s, sb.lcl_p, sb.lcl_z_agl if math.isfinite(sb.lcl_z_agl) else None)
        lfc = _parcel_level(s, sb.lfc_p, sb.lfc_z_agl)
    return Levels(
        surface=SurfaceValues(
            pressure_hpa=ok(s.pressure_hpa[0], "hPa"),
            temperature_c=ok(s.temperature_c[0], "degC"),
            dewpoint_c=_value(s.dewpoint_c[0], "degC"),
            wind_dir_deg=_value(s.wind_dir_deg[0], "deg"),
            wind_speed_ms=_value(s.wind_speed_ms[0], "m/s"),
        ),
        lcl=lcl,
        lfc=lfc,
        el=_parcel_level(s, sb.el_p, sb.el_z_agl) if sb else lfc,
        ccl=CclValues(_value(p_ccl, "hPa"), _value(t_ccl, "degC")),
        convective_temperature=_value(t_conv, "degC"),
        hgt_0c=_winter_level(temp_levels["hgt_0c"]),
        hgt_m10c=_winter_level(temp_levels["hgt_m10c"]),
        hgt_m20c=_winter_level(temp_levels["hgt_m20c"]),
        wbz=_winter_level(winter.wet_bulb_zero(s)),
        hail_zone_depth=_value(winter.hail_zone_depth(temp_levels), "m"),
        warm_nose=WarmNoseValues(
            present=ok(1.0 if nose is not None else 0.0, "1"),
            top_pressure_hpa=_value(nose.top_pressure_hpa if nose else None, "hPa"),
            top_height_m_agl=_value(nose.top_height_m_agl if nose else None, "m"),
            max_temperature_c=_value(nose.max_temperature_c if nose else None, "degC"),
        ),
    )


_PARCEL_UNITS = ("hPa", "degC", "degC", "K", "hPa", "m", "hPa", "m", "hPa", "m", "J/kg", "J/kg", "K")


def _parcel_values(r: parcels_mod.ParcelResult | None) -> ParcelValues:
    if r is None:
        return ParcelValues(*(unavailable(unit) for unit in _PARCEL_UNITS))
    return ParcelValues(
        p0=ok(r.parcel.pressure_hpa, "hPa"),
        t0=ok(r.parcel.temperature_c, "degC"),
        td0=_value(r.parcel.dewpoint_c, "degC"),
        theta_e=_value(r.parcel.theta_e_k, "K"),
        lcl_p=ok(r.lcl_p, "hPa"),
        lcl_z_agl=_value(r.lcl_z_agl, "m"),
        lfc_p=optional(r.lfc_p, "hPa"),
        lfc_z_agl=optional(r.lfc_z_agl, "m"),
        el_p=optional(r.el_p, "hPa"),
        el_z_agl=optional(r.el_z_agl, "m"),
        cape=ok(r.cape, "J/kg"),
        cin=ok(r.cin, "J/kg"),
        li=_value(r.li, "K"),
    )


def _indices(s: Sounding, opts: AnalysisOptions) -> Indices:
    dcape, dcape_source = thermo_indices.downdraft_cape(s)
    return Indices(
        showalter=_value(thermo_indices.showalter_index(s), "K"),
        k_index=_value(thermo_indices.k_index(s), "degC"),
        vertical_totals=_value(thermo_indices.vertical_totals(s), "degC"),
        cross_totals=_value(thermo_indices.cross_totals(s), "degC"),
        total_totals=_value(thermo_indices.total_totals(s), "degC"),
        sweat_index=_value(thermo_indices.sweat_index(s), "1"),
        pwat=_value(thermo_indices.precipitable_water(s, opts.pwat_top_hpa), "mm"),
        dcape=_value(dcape, "J/kg"),
        dcape_source_p=_value(dcape_source, "hPa"),
    )


def _vector(vector: wind_mod.Vector | None) -> VectorValues:
    if vector is None:
        return VectorValues(unavailable("m/s"), unavailable("m/s"), unavailable("m/s"), unavailable("deg"))
    return VectorValues(ok(vector.u, "m/s"), ok(vector.v, "m/s"), ok(vector.magnitude, "m/s"), ok(vector.direction, "deg"))


def _srh(values: tuple[float, float, float] | None) -> SrhValues:
    if values is None:
        return SrhValues(unavailable("m2/s2"), unavailable("m2/s2"), unavailable("m2/s2"))
    return SrhValues(ok(values[0], "m2/s2"), ok(values[1], "m2/s2"), ok(values[2], "m2/s2"))


def _eil(eil: wind_mod.EffectiveInflowLayer | None) -> EffectiveInflowLayerValues:
    return EffectiveInflowLayerValues(
        bottom_pressure_hpa=optional(eil.bottom_pressure_hpa if eil else None, "hPa"),
        top_pressure_hpa=optional(eil.top_pressure_hpa if eil else None, "hPa"),
        bottom_height_m_agl=optional(eil.bottom_height_m_agl if eil else None, "m"),
        top_height_m_agl=optional(eil.top_height_m_agl if eil else None, "m"),
    )


def _wind(s: Sounding, opts: AnalysisOptions, mu: parcels_mod.ParcelResult | None, warnings: list[Warning]) -> Wind:
    motion = wind_mod.resolve_storm_motion(s, opts)
    bunkers = wind_mod.bunkers_storm_motion(s, opts.bunkers_deviation)
    corfidi = wind_mod.corfidi_vectors(s, opts.corfidi_low_top_km, opts.corfidi_cloud_top_hpa)
    eil = wind_mod.effective_inflow_layer(s, opts, warnings)
    srh_effective = wind_mod.storm_relative_helicity(s, eil.bottom_height_m_agl, eil.top_height_m_agl, motion) if (eil and motion) else None
    el_agl = mu.el_z_agl if mu else None
    mean_effective = None
    if eil is not None:
        mean_effective = wind_mod.mean_wind(s, eil.bottom_height_m_agl, eil.top_height_m_agl, "pw")

    def shear(km: float) -> VectorValues:
        return _vector(wind_mod.bulk_shear(s, 0.0, km * 1000.0))

    def srh(km: float) -> SrhValues:
        return _srh(wind_mod.storm_relative_helicity(s, 0.0, km * 1000.0, motion) if motion else None)

    def srw(km: float) -> VectorValues:
        return _vector(wind_mod.storm_relative_wind(wind_mod.mean_wind(s, 0.0, km * 1000.0, "pw"), motion))

    return Wind(
        bulk_shear_1km=shear(1.0),
        bulk_shear_3km=shear(3.0),
        bulk_shear_6km=shear(6.0),
        bulk_shear_8km=shear(8.0),
        mean_wind_0_6km=_vector(wind_mod.mean_wind(s, 0.0, 6000.0, "npw")),
        storm_motion_rm=_vector(bunkers.rm if bunkers else None),
        storm_motion_lm=_vector(bunkers.lm if bunkers else None),
        corfidi_up=_vector(corfidi[0] if corfidi else None),
        corfidi_down=_vector(corfidi[1] if corfidi else None),
        srh_1km=srh(1.0),
        srh_3km=srh(3.0),
        effective_inflow_layer=_eil(eil),
        srh_effective=_srh(srh_effective),
        bulk_shear_effective=_vector(wind_mod.effective_bulk_shear(s, eil, el_agl)),
        srw_1km=srw(1.0),
        srw_2km=srw(2.0),
        srw_6km=srw(6.0),
        srw_8km=srw(8.0),
        srw_effective=_vector(wind_mod.storm_relative_wind(mean_effective, motion)),
        critical_angle=_value(wind_mod.critical_angle(s, motion) if motion else None, "deg"),
    )
