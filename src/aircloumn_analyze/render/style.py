"""render.style：DisplayConfig、字体探测、单位换算与格式化、标签文案（02 第 6 节）。"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Literal

WindUnit = Literal["m/s", "kt", "km/h"]
HeightUnit = Literal["m", "ft"]
Lang = Literal["zh", "en"]
FigureFormat = Literal["png", "svg", "pdf"]
ParcelChoice = Literal["sb", "ml", "mu"]

WIND_UNIT_FACTOR: dict[str, float] = {"m/s": 1.0, "kt": 1.9438444924406046, "km/h": 3.6}
HEIGHT_UNIT_FACTOR: dict[str, float] = {"m": 1.0, "ft": 3.280839895013123}
BARB_PRESETS: dict[str, tuple[float, float, float, str]] = {
    "ms_20_4_2": (20.0, 4.0, 2.0, "m/s"),
    "kt_50_10_5": (50.0, 10.0, 5.0, "kt"),
}
WIND_LABEL: dict[str, str] = {"m/s": "m/s", "kt": "kt", "km/h": "km/h"}

CJK_FONT_CANDIDATES: tuple[str, ...] = (
    "Noto Sans CJK SC",
    "Droid Sans Fallback",
    "AR PL UMing CN",
    "Microsoft YaHei",
    "PingFang SC",
    "SimHei",
    "Hiragino Sans GB",
    "SimSun",
)
LATIN_FONT_CANDIDATES: tuple[str, ...] = ("DejaVu Sans", "Liberation Sans", "Noto Sans")

LABELS: dict[str, dict[str, str]] = {
    "zh": {
        "title_source": "来源",
        "title_nominal": "名义",
        "title_launch": "施放",
        "skewt_title": "温度对数压力图",
        "hodograph_title": "风速矢端图",
        "wind_profile_title": "风廓线",
        "indices_title": "指标表",
        "temperature": "温度", "dewpoint": "露点", "wetbulb": "湿球", "frostpoint": "霜点",
        "parcel": "气块", "lcl": "LCL", "lfc": "LFC", "el": "EL",
        "effective_inflow_layer": "有效入流层",
        "cape": "对流有效位能", "cin": "对流抑制", "lcl_agl": "LCL 离地高度", "li": "抬升指数",
        "k_index": "K 指数", "total_totals": "总总量", "pwat": "可降水量", "sweat_index": "SWEAT",
        "showalter": "肖尔特指数", "dcape": "DCAPE", "srh": "风暴相对螺旋度", "bulk_shear": "深层剪切",
        "storm_motion": "风暴运动", "critical_angle": "临界角", "mean_wind": "平均风",
        "wind_speed": "风速", "wind_direction": "风向", "height_agl": "离地高度",
        "parcel_sb": "地表气块", "parcel_ml": "混合层气块", "parcel_mu": "最不稳定气块",
        "rm": "RM 右移", "lm": "LM 左移", "mean_wind_short": "MW 平均风",
        "pressure": "气压", "height": "高度", "unit": "单位", "index": "指标", "group": "分组",
        "n_levels": "层数", "granularity": "粒度",
        "thermodynamics": "热力学", "wind_group": "风场", "levels": "层次", "profile": "廓线",
        "not_available": "—", "utc": "UTC", "unknown_station": "未知站点", "source_upload": "上传",
        "zero_isotherm": "0 ℃", "m10_isotherm": "−10 ℃", "m20_isotherm": "−20 ℃", "wbz": "WBZ",
        "hail_zone": "冰雹区厚度",
    },
    "en": {
        "title_source": "src",
        "title_nominal": "nominal",
        "title_launch": "launch",
        "skewt_title": "Skew-T log-P",
        "hodograph_title": "Hodograph",
        "wind_profile_title": "Wind profile",
        "indices_title": "Indices",
        "temperature": "Temperature", "dewpoint": "Dew point", "wetbulb": "Wet bulb", "frostpoint": "Frost point",
        "parcel": "Parcel", "lcl": "LCL", "lfc": "LFC", "el": "EL",
        "effective_inflow_layer": "Effective inflow layer",
        "cape": "CAPE", "cin": "CIN", "lcl_agl": "LCL AGL", "li": "Lifted index",
        "k_index": "K index", "total_totals": "Total totals", "pwat": "PWAT", "sweat_index": "SWEAT",
        "showalter": "Showalter", "dcape": "DCAPE", "srh": "SRH", "bulk_shear": "Bulk shear",
        "storm_motion": "Storm motion", "critical_angle": "Critical angle", "mean_wind": "Mean wind",
        "wind_speed": "Wind speed", "wind_direction": "Wind direction", "height_agl": "Height AGL",
        "parcel_sb": "Surface-based", "parcel_ml": "Mixed layer", "parcel_mu": "Most unstable",
        "rm": "RM", "lm": "LM", "mean_wind_short": "MW",
        "pressure": "Pressure", "height": "Height", "unit": "Unit", "index": "Index", "group": "Group",
        "n_levels": "Levels", "granularity": "Granularity",
        "thermodynamics": "Thermodynamics", "wind_group": "Wind", "levels": "Levels", "profile": "Profile",
        "not_available": "—", "utc": "UTC", "unknown_station": "Unknown station", "source_upload": "upload",
        "zero_isotherm": "0 °C", "m10_isotherm": "−10 °C", "m20_isotherm": "−20 °C", "wbz": "WBZ",
        "hail_zone": "Hail zone depth",
    },
}


@dataclass(frozen=True)
class DisplayConfig:
    """显示选项（02 第 6 节）；所有默认值与 02 一致。"""

    wind_unit: WindUnit = "m/s"
    height_unit: HeightUnit = "m"
    barb_preset: str = "ms_20_4_2"
    lang: Lang = "zh"
    dpi: int = 150
    figure_format: FigureFormat = "png"
    skewt_top_hpa: float = 100.0
    hodograph_top_km: float = 12.0
    parcel_for_skewt: ParcelChoice = "sb"
    show_wetbulb: bool = False
    show_frostpoint: bool = False
    show_corfidi: bool = False
    show_critical_angle: bool = False
    show_srw_circles: bool = False

    def __post_init__(self) -> None:
        if self.wind_unit not in WIND_UNIT_FACTOR:
            raise ValueError(f"wind_unit 必须是 {tuple(WIND_UNIT_FACTOR)} 之一")
        if self.height_unit not in HEIGHT_UNIT_FACTOR:
            raise ValueError(f"height_unit 必须是 {tuple(HEIGHT_UNIT_FACTOR)} 之一")
        if self.barb_preset not in BARB_PRESETS:
            raise ValueError(f"barb_preset 必须是 {tuple(BARB_PRESETS)} 之一")
        if self.lang not in LABELS:
            raise ValueError("lang 必须是 'zh' 或 'en'")
        if self.figure_format not in ("png", "svg", "pdf"):
            raise ValueError("figure_format 必须是 png/svg/pdf")
        if self.parcel_for_skewt not in ("sb", "ml", "mu"):
            raise ValueError("parcel_for_skewt 必须是 sb/ml/mu")
        if self.dpi <= 0 or self.skewt_top_hpa <= 0 or self.hodograph_top_km <= 0:
            raise ValueError("dpi、skewt_top_hpa、hodograph_top_km 必须为正")

    @property
    def barb(self) -> tuple[float, float, float, str]:
        return BARB_PRESETS[self.barb_preset]

    def to_dict(self) -> dict[str, object]:
        return {
            "wind_unit": self.wind_unit,
            "height_unit": self.height_unit,
            "barb_preset": self.barb_preset,
            "lang": self.lang,
            "dpi": self.dpi,
            "figure_format": self.figure_format,
            "skewt_top_hpa": self.skewt_top_hpa,
            "hodograph_top_km": self.hodograph_top_km,
            "parcel_for_skewt": self.parcel_for_skewt,
            "show_wetbulb": self.show_wetbulb,
            "show_frostpoint": self.show_frostpoint,
            "show_corfidi": self.show_corfidi,
            "show_critical_angle": self.show_critical_angle,
            "show_srw_circles": self.show_srw_circles,
        }

    def with_language(self, lang: Lang) -> DisplayConfig:
        return replace(self, lang=lang)


@dataclass(frozen=True)
class FontResolution:
    family: str
    cjk_available: bool


def wind_to_display(value_mps: float, unit: str) -> float:
    return value_mps * WIND_UNIT_FACTOR[unit]


def wind_from_display(value: float, unit: str) -> float:
    return value / WIND_UNIT_FACTOR[unit]


def height_to_display(value_m: float, unit: str) -> float:
    return value_m * HEIGHT_UNIT_FACTOR[unit]


def format_value(value: float | None, decimals: int, status: str = "ok", not_available: str = "—") -> str:
    if status != "ok" or value is None:
        return not_available
    return f"{value:.{decimals}f}"


def display_decimals(wind_unit: str) -> int:
    return 1


def height_decimals(height_unit: str) -> int:
    return 0 if height_unit == "m" else 0


def label(lang: str, key: str) -> str:
    table = LABELS.get(lang, LABELS["en"])
    return table.get(key, LABELS["en"].get(key, key))


@lru_cache(maxsize=1)
def resolve_font() -> FontResolution:
    """07 第 7 节的探测顺序：单一跨平台有序列表（Linux 三款在前，Ubuntu 渲染不变；DEC-55），取第一个可找到的族；均缺失时回退拉丁字体。"""
    from matplotlib import font_manager

    for name in CJK_FONT_CANDIDATES:
        try:
            path = font_manager.findfont(name, fallback_to_default=False)
        except (ValueError, KeyError):
            continue
        if path:
            return FontResolution(family=name, cjk_available=True)
    for name in LATIN_FONT_CANDIDATES:
        try:
            path = font_manager.findfont(name, fallback_to_default=False)
        except (ValueError, KeyError):
            continue
        if path:
            return FontResolution(family=name, cjk_available=False)
    return FontResolution(family="sans-serif", cjk_available=False)
