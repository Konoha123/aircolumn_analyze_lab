"""api.presenters：AnalysisResult → 响应模型的逐字段显式映射（03 第 5、9 节；06 第 1 节；AGENTS.md 第 13 节；DEC-41）。

不经过 `to_dict()` 等 `dict[str, JSONValue]` 中转：每个嵌套模型一个函数、只用关键字参数，字段增删改名由 pyright 与
`tests/api/test_presenters.py` 的字段对等测试共同把关。
"""

from __future__ import annotations

from aircloumn_analyze.api.schemas import (
    AnalyzeOut,
    CclOut,
    EffectiveInflowLayerOut,
    FigureOut,
    GroundOut,
    IndicesOut,
    LevelOut,
    LevelsOut,
    OptionsOut,
    ParcelOut,
    ParcelsOut,
    ProfileStatsOut,
    SourceOut,
    SrhOut,
    SurfaceOut,
    ValueOut,
    VectorOut,
    WarmNoseOut,
    WarningOut,
    WindOut,
)
from aircloumn_analyze.core.model import Warning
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
    iso_utc,
)


def value_out(value: Value) -> ValueOut:
    return ValueOut(value=value.value, unit=value.unit, status=value.status)


def vector_out(vector: VectorValues) -> VectorOut:
    return VectorOut(
        u=value_out(vector.u),
        v=value_out(vector.v),
        magnitude=value_out(vector.magnitude),
        direction=value_out(vector.direction),
    )


def srh_out(srh: SrhValues) -> SrhOut:
    return SrhOut(total=value_out(srh.total), positive=value_out(srh.positive), negative=value_out(srh.negative))


def source_out(source: SourceInfo) -> SourceOut:
    nominal = source.nominal_time_utc
    return SourceOut(
        kind=source.kind,
        station_id=source.station_id,
        station_name=source.station_name,
        src=source.src,
        lat=source.lat,
        lon=source.lon,
        nominal_time_utc=None if nominal is None else iso_utc(nominal),
        launch_time_utc=iso_utc(source.launch_time_utc),
    )


def ground_out(ground: GroundInfo) -> GroundOut:
    return GroundOut(elev_m=ground.elev_m, source=ground.source, note=ground.note)


def profile_stats_out(stats: ProfileStats) -> ProfileStatsOut:
    return ProfileStatsOut(
        n_levels=stats.n_levels,
        p_surface_hpa=stats.p_surface_hpa,
        p_top_hpa=stats.p_top_hpa,
        z_top_m_msl=stats.z_top_m_msl,
        granularity=stats.granularity,
    )


def level_out(level: LevelValues) -> LevelOut:
    return LevelOut(
        pressure_hpa=value_out(level.pressure_hpa),
        height_m_msl=value_out(level.height_m_msl),
        height_m_agl=value_out(level.height_m_agl),
    )


def ccl_out(ccl: CclValues) -> CclOut:
    return CclOut(pressure_hpa=value_out(ccl.pressure_hpa), temperature_c=value_out(ccl.temperature_c))


def warm_nose_out(nose: WarmNoseValues) -> WarmNoseOut:
    return WarmNoseOut(
        present=value_out(nose.present),
        top_pressure_hpa=value_out(nose.top_pressure_hpa),
        top_height_m_agl=value_out(nose.top_height_m_agl),
        max_temperature_c=value_out(nose.max_temperature_c),
    )


def surface_out(surface: SurfaceValues) -> SurfaceOut:
    return SurfaceOut(
        pressure_hpa=value_out(surface.pressure_hpa),
        temperature_c=value_out(surface.temperature_c),
        dewpoint_c=value_out(surface.dewpoint_c),
        wind_dir_deg=value_out(surface.wind_dir_deg),
        wind_speed_ms=value_out(surface.wind_speed_ms),
    )


def levels_out(levels: Levels) -> LevelsOut:
    return LevelsOut(
        surface=surface_out(levels.surface),
        lcl=level_out(levels.lcl),
        lfc=level_out(levels.lfc),
        el=level_out(levels.el),
        ccl=ccl_out(levels.ccl),
        convective_temperature=value_out(levels.convective_temperature),
        hgt_0c=level_out(levels.hgt_0c),
        hgt_m10c=level_out(levels.hgt_m10c),
        hgt_m20c=level_out(levels.hgt_m20c),
        wbz=level_out(levels.wbz),
        hail_zone_depth=value_out(levels.hail_zone_depth),
        warm_nose=warm_nose_out(levels.warm_nose),
    )


def parcel_out(parcel: ParcelValues) -> ParcelOut:
    return ParcelOut(
        p0=value_out(parcel.p0),
        t0=value_out(parcel.t0),
        td0=value_out(parcel.td0),
        theta_e=value_out(parcel.theta_e),
        lcl_p=value_out(parcel.lcl_p),
        lcl_z_agl=value_out(parcel.lcl_z_agl),
        lfc_p=value_out(parcel.lfc_p),
        lfc_z_agl=value_out(parcel.lfc_z_agl),
        el_p=value_out(parcel.el_p),
        el_z_agl=value_out(parcel.el_z_agl),
        cape=value_out(parcel.cape),
        cin=value_out(parcel.cin),
        li=value_out(parcel.li),
    )


def parcels_out(parcels: Parcels) -> ParcelsOut:
    return ParcelsOut(sb=parcel_out(parcels.sb), ml=parcel_out(parcels.ml), mu=parcel_out(parcels.mu))


def indices_out(indices: Indices) -> IndicesOut:
    return IndicesOut(
        showalter=value_out(indices.showalter),
        k_index=value_out(indices.k_index),
        vertical_totals=value_out(indices.vertical_totals),
        cross_totals=value_out(indices.cross_totals),
        total_totals=value_out(indices.total_totals),
        sweat_index=value_out(indices.sweat_index),
        pwat=value_out(indices.pwat),
        dcape=value_out(indices.dcape),
        dcape_source_p=value_out(indices.dcape_source_p),
    )


def effective_inflow_layer_out(eil: EffectiveInflowLayerValues) -> EffectiveInflowLayerOut:
    return EffectiveInflowLayerOut(
        bottom_pressure_hpa=value_out(eil.bottom_pressure_hpa),
        top_pressure_hpa=value_out(eil.top_pressure_hpa),
        bottom_height_m_agl=value_out(eil.bottom_height_m_agl),
        top_height_m_agl=value_out(eil.top_height_m_agl),
    )


def wind_out(wind: Wind) -> WindOut:
    return WindOut(
        bulk_shear_1km=vector_out(wind.bulk_shear_1km),
        bulk_shear_3km=vector_out(wind.bulk_shear_3km),
        bulk_shear_6km=vector_out(wind.bulk_shear_6km),
        bulk_shear_8km=vector_out(wind.bulk_shear_8km),
        mean_wind_0_6km=vector_out(wind.mean_wind_0_6km),
        storm_motion_rm=vector_out(wind.storm_motion_rm),
        storm_motion_lm=vector_out(wind.storm_motion_lm),
        corfidi_up=vector_out(wind.corfidi_up),
        corfidi_down=vector_out(wind.corfidi_down),
        srh_1km=srh_out(wind.srh_1km),
        srh_3km=srh_out(wind.srh_3km),
        effective_inflow_layer=effective_inflow_layer_out(wind.effective_inflow_layer),
        srh_effective=srh_out(wind.srh_effective),
        bulk_shear_effective=vector_out(wind.bulk_shear_effective),
        srw_1km=vector_out(wind.srw_1km),
        srw_2km=vector_out(wind.srw_2km),
        srw_6km=vector_out(wind.srw_6km),
        srw_8km=vector_out(wind.srw_8km),
        srw_effective=vector_out(wind.srw_effective),
        critical_angle=value_out(wind.critical_angle),
    )


def options_out(options: AnalysisOptions) -> OptionsOut:
    return OptionsOut(
        virtual_correction=options.virtual_correction,
        ml_depth_hpa=options.ml_depth_hpa,
        mu_depth_hpa=options.mu_depth_hpa,
        pwat_top_hpa=options.pwat_top_hpa,
        eil_cape_threshold=options.eil_cape_threshold,
        eil_cin_threshold=options.eil_cin_threshold,
        bunkers_deviation=options.bunkers_deviation,
        storm_motion=options.storm_motion,
        storm_motion_u=options.storm_motion_u,
        storm_motion_v=options.storm_motion_v,
        corfidi_low_top_km=options.corfidi_low_top_km,
        corfidi_cloud_top_hpa=options.corfidi_cloud_top_hpa,
        cin_top_hpa=options.cin_top_hpa,
    )


def warning_out(warning: Warning) -> WarningOut:
    return WarningOut(code=warning.code, message=warning.message, level_index=warning.level_index)


def analyze_out(result: AnalysisResult, figures: list[FigureOut]) -> AnalyzeOut:
    """06 第 2.2 节的响应体：03 第 5 节 JSON 视图的 API 形式，`figures` 为带 url 的对象列表（DEC-36）。"""
    return AnalyzeOut(
        schema_version=result.schema_version,
        source=source_out(result.source),
        ground=ground_out(result.ground),
        profile_stats=profile_stats_out(result.profile_stats),
        levels=levels_out(result.levels),
        parcels=parcels_out(result.parcels),
        indices=indices_out(result.indices),
        wind=wind_out(result.wind),
        figures=figures,
        options=options_out(result.options),
        warnings=[warning_out(warning) for warning in result.warnings],
    )
