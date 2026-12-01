"""api.schemas：响应模型，逐字段显式声明（03 第 5 节；06 第 2 节；AGENTS.md 第 13 节）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ValueOut(BaseModel):
    """一个带单位与状态的量；status ∈ ok | unavailable | not_applicable。"""

    model_config = ConfigDict(extra="forbid")

    value: float | None
    unit: str
    status: str


class SourceOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    station_id: str | None
    station_name: str | None
    src: str | None
    lat: float | None
    lon: float | None
    nominal_time_utc: str | None
    launch_time_utc: str


class GroundOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    elev_m: float
    source: str
    note: str | None


class ProfileStatsOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    n_levels: int
    p_surface_hpa: float
    p_top_hpa: float
    z_top_m_msl: float
    granularity: str


class SurfaceOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pressure_hpa: ValueOut
    temperature_c: ValueOut
    dewpoint_c: ValueOut
    wind_dir_deg: ValueOut
    wind_speed_ms: ValueOut


class LevelOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pressure_hpa: ValueOut
    height_m_msl: ValueOut
    height_m_agl: ValueOut


class CclOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pressure_hpa: ValueOut
    temperature_c: ValueOut


class WarmNoseOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    present: ValueOut
    top_pressure_hpa: ValueOut
    top_height_m_agl: ValueOut
    max_temperature_c: ValueOut


class LevelsOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    surface: SurfaceOut
    lcl: LevelOut
    lfc: LevelOut
    el: LevelOut
    ccl: CclOut
    convective_temperature: ValueOut
    hgt_0c: LevelOut
    hgt_m10c: LevelOut
    hgt_m20c: LevelOut
    wbz: LevelOut
    hail_zone_depth: ValueOut
    warm_nose: WarmNoseOut


class ParcelOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    p0: ValueOut
    t0: ValueOut
    td0: ValueOut
    theta_e: ValueOut
    lcl_p: ValueOut
    lcl_z_agl: ValueOut
    lfc_p: ValueOut
    lfc_z_agl: ValueOut
    el_p: ValueOut
    el_z_agl: ValueOut
    cape: ValueOut
    cin: ValueOut
    li: ValueOut


class ParcelsOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sb: ParcelOut
    ml: ParcelOut
    mu: ParcelOut


class IndicesOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    showalter: ValueOut
    k_index: ValueOut
    vertical_totals: ValueOut
    cross_totals: ValueOut
    total_totals: ValueOut
    sweat_index: ValueOut
    pwat: ValueOut
    dcape: ValueOut
    dcape_source_p: ValueOut


class VectorOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    u: ValueOut
    v: ValueOut
    magnitude: ValueOut
    direction: ValueOut


class SrhOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: ValueOut
    positive: ValueOut
    negative: ValueOut


class EffectiveInflowLayerOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bottom_pressure_hpa: ValueOut
    top_pressure_hpa: ValueOut
    bottom_height_m_agl: ValueOut
    top_height_m_agl: ValueOut


class WindOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bulk_shear_1km: VectorOut
    bulk_shear_3km: VectorOut
    bulk_shear_6km: VectorOut
    bulk_shear_8km: VectorOut
    mean_wind_0_6km: VectorOut
    storm_motion_rm: VectorOut
    storm_motion_lm: VectorOut
    corfidi_up: VectorOut
    corfidi_down: VectorOut
    srh_1km: SrhOut
    srh_3km: SrhOut
    effective_inflow_layer: EffectiveInflowLayerOut
    srh_effective: SrhOut
    bulk_shear_effective: VectorOut
    srw_1km: VectorOut
    srw_2km: VectorOut
    srw_6km: VectorOut
    srw_8km: VectorOut
    srw_effective: VectorOut
    critical_angle: ValueOut


class OptionsOut(BaseModel):
    """与 core.options.AnalysisOptions 的字段一一对应。"""

    model_config = ConfigDict(extra="forbid")

    virtual_correction: bool
    ml_depth_hpa: float
    mu_depth_hpa: float
    pwat_top_hpa: float | None
    eil_cape_threshold: float
    eil_cin_threshold: float
    bunkers_deviation: float
    storm_motion: str
    storm_motion_u: float | None
    storm_motion_v: float | None
    corfidi_low_top_km: float
    corfidi_cloud_top_hpa: float
    cin_top_hpa: float


class WarningOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    level_index: int | None


class FigureOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    url: str
    format: str


class AnalyzeOut(BaseModel):
    """POST /api/analyze 与 GET /api/soundings/{station_id} 的响应（03 第 5 节 + figures 对象列表）。"""

    model_config = ConfigDict(extra="forbid")

    schema_version: str
    source: SourceOut
    ground: GroundOut
    profile_stats: ProfileStatsOut
    levels: LevelsOut
    parcels: ParcelsOut
    indices: IndicesOut
    wind: WindOut
    figures: list[FigureOut]
    options: OptionsOut
    warnings: list[WarningOut]


class StationOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    station_id: str
    name: str
    lat: float
    lon: float
    src: str


class StationBaseOut(BaseModel):
    """比对快照与实时列表时用到的字段（`src` 逐时次变化，不计入）。"""

    model_config = ConfigDict(extra="forbid")

    name: str
    lat: float
    lon: float


class StationChangedOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    station_id: str
    snapshot: StationBaseOut
    live: StationBaseOut


class StationSnapshotOut(BaseModel):
    """GET /api/stations/snapshot（06 第 2.7 节）：离线快照，按唯一站号、station_id 升序。"""

    model_config = ConfigDict(extra="forbid")

    snapshot_datetime: str | None
    station_count: int
    stations: list[StationOut]


class SnapshotCheckOut(BaseModel):
    """GET /api/stations/snapshot/check（06 第 2.7 节）：added = 实时有快照无；missing = 快照有实时无（可能缺报）；changed = 站名/经纬度不同。"""

    model_config = ConfigDict(extra="forbid")

    snapshot_datetime: str | None
    live_datetime: str
    snapshot_count: int
    live_count: int
    added: list[StationOut]
    missing: list[StationOut]
    changed: list[StationChangedOut]


class HealthOut(BaseModel):
    status: str
    version: str


class ErrorDetailOut(BaseModel):
    code: str
    message: str
    details: list[str]


class ErrorOut(BaseModel):
    error: ErrorDetailOut
