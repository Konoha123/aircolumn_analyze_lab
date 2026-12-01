"""render.skewt：温度对数压力图（02 第 4.1 节）。"""

from __future__ import annotations

import numpy as np
from metpy.plots import SkewT
from metpy.units import units
import matplotlib.figure
import matplotlib.pyplot as plt

from aircloumn_analyze.core import thermo
from aircloumn_analyze.core.model import Sounding
from aircloumn_analyze.core.result import AnalysisResult
from aircloumn_analyze.render import format as fmt
from aircloumn_analyze.render.common import barb_levels, build_title, effective_language, parcel_profile_celsius
from aircloumn_analyze.render.style import DisplayConfig, label, resolve_font

COLORS = {
    "temperature": "#d62728",
    "dewpoint": "#2ca02c",
    "wetbulb": "#17becf",
    "frostpoint": "#1f77b4",
    "parcel": "#000000",
    "cape": "#ff9896",
    "cin": "#aec7e8",
    "dry_adiabat": "#e6550d",
    "moist_adiabat": "#2ca02c",
    "mixing_line": "#1f77b4",
    "level": "#555555",
    "eil": "#9467bd",
}

MIXING_RATIOS_GKG = (0.4, 1.0, 2.0, 4.0, 6.0, 10.0, 15.0, 20.0, 25.0, 30.0, 35.0, 40.0)


def build_skewt(s: Sounding, result: AnalysisResult, display: DisplayConfig) -> matplotlib.figure.Figure:
    lang = effective_language(display)
    fig = plt.figure(figsize=(9, 9))
    skew = SkewT(fig, rotation=45)
    ax = skew.ax
    ax.set_ylim(1050.0, display.skewt_top_hpa)
    ax.set_xlim(-45.0, 62.0)
    _draw_background(skew)
    pressure = thermo.pressure(s)
    temperature = thermo.temperature(s)
    dewpoint = thermo.dewpoint(s)

    skew.plot(pressure, temperature, color=COLORS["temperature"], linewidth=2.0, label=label(lang, "temperature"))
    skew.plot(pressure, dewpoint, color=COLORS["dewpoint"], linewidth=2.0, label=label(lang, "dewpoint"))
    if display.show_wetbulb:
        skew.plot(pressure, _tw_profile(s), color=COLORS["wetbulb"], linewidth=1.2, label=label(lang, "wetbulb"))
    if display.show_frostpoint:
        skew.plot(pressure, s.frostpoint_c * units.degC, color=COLORS["frostpoint"], linewidth=1.0, linestyle="--", label=label(lang, "frostpoint"))

    parcel = parcel_profile_celsius(s, result, display.parcel_for_skewt)
    if parcel is not None:
        parcel_q = parcel * units.degC
        skew.shade_cin(pressure, temperature, parcel_q, dewpoint, color=COLORS["cin"], alpha=0.7)
        skew.shade_cape(pressure, temperature, parcel_q, color=COLORS["cape"], alpha=0.7)
        skew.plot(pressure, parcel_q, color=COLORS["parcel"], linestyle="--", linewidth=1.5, label=label(lang, "parcel_" + display.parcel_for_skewt))

    _draw_levels(ax, s, result, display, lang)
    _draw_barbs(skew, s, display)
    _draw_indices_box(ax, result, display, lang)
    ax.set_xlabel(f"{label(lang, 'temperature')} (°C)")
    ax.set_ylabel(f"{label(lang, 'pressure')} (hPa)")
    ax.set_title(build_title(s, display, label(lang, "skewt_title")), fontsize=11)
    ax.legend(loc="lower left", fontsize=8, framealpha=0.7)
    return fig


def _tw_profile(s: Sounding):
    values = thermo.wet_bulb_temperature(s)
    return np.where(np.isfinite(values), values, np.nan) * units.degC


def _draw_background(skew: SkewT) -> None:
    skew.plot_dry_adiabats(t0=np.arange(233.0, 553.0, 10.0) * units.K, alpha=0.25, color=COLORS["dry_adiabat"], linewidth=0.7)
    skew.plot_moist_adiabats(t0=np.arange(233.0, 400.0, 4.0) * units.K, alpha=0.35, color=COLORS["moist_adiabat"], linewidth=0.7)
    skew.plot_mixing_lines(mixing_ratio=np.array(MIXING_RATIOS_GKG) * units("g/kg"), alpha=0.45, color=COLORS["mixing_line"], linestyle="--", linewidth=0.7)


def _draw_levels(ax, s: Sounding, result: AnalysisResult, display: DisplayConfig, lang: str) -> None:
    """层次标注使用 y 轴变换（x 为坐标轴分数），避免 Skew-T 的斜交变换把文字推出坐标区。"""
    transform = ax.get_yaxis_transform()
    right = 0.915
    levels = result.levels
    for level, text_key in ((levels.lcl, "lcl"), (levels.lfc, "lfc"), (levels.el, "el"), (levels.wbz, "wbz")):
        if level.pressure_hpa.status != "ok" or level.height_m_agl.status != "ok":
            continue
        assert level.pressure_hpa.value is not None and level.height_m_agl.value is not None
        agl = fmt.describe(level.height_m_agl, "", fmt.KIND_HEIGHT, display, 0)[0]
        ax.axhline(level.pressure_hpa.value, color=COLORS["level"], linewidth=0.8, linestyle=":")
        box = {"facecolor": "white", "alpha": 0.7, "edgecolor": "none", "pad": 1.0}
        ax.text(right, level.pressure_hpa.value, f"{label(lang, text_key)} {level.pressure_hpa.value:.0f} hPa / {agl} {display.height_unit}", transform=transform, ha="right", va="bottom", fontsize=8, color=COLORS["level"], bbox=box)
    for level, text_key in ((levels.hgt_0c, "zero_isotherm"), (levels.hgt_m10c, "m10_isotherm"), (levels.hgt_m20c, "m20_isotherm")):
        if level.pressure_hpa.status != "ok" or level.height_m_agl.status != "ok":
            continue
        assert level.pressure_hpa.value is not None and level.height_m_agl.value is not None
        agl = fmt.describe(level.height_m_agl, "", fmt.KIND_HEIGHT, display, 0)[0]
        ax.axhline(level.pressure_hpa.value, color=COLORS["level"], linewidth=0.5, linestyle="--")
        ax.text(0.015, level.pressure_hpa.value, f"{label(lang, text_key)} {agl} {display.height_unit}", transform=transform, ha="left", va="bottom", fontsize=7.5, color=COLORS["level"], bbox={"facecolor": "white", "alpha": 0.7, "edgecolor": "none", "pad": 1.0})
    eil = result.wind.effective_inflow_layer
    if eil.bottom_pressure_hpa.status == "ok" and eil.top_pressure_hpa.status == "ok":
        assert eil.bottom_pressure_hpa.value is not None and eil.top_pressure_hpa.value is not None
        bottom, top = eil.bottom_pressure_hpa.value, eil.top_pressure_hpa.value
        ax.plot([0.935, 0.935], [bottom, top], transform=transform, color=COLORS["eil"], linewidth=5, solid_capstyle="butt")
        ax.text(0.95, 0.5 * (bottom + top), label(lang, "effective_inflow_layer"), transform=transform, ha="center", va="center", rotation=90, fontsize=7, color=COLORS["eil"], clip_on=True)


def _draw_barbs(skew: SkewT, s: Sounding, display: DisplayConfig) -> None:
    flag, full, half, barb_unit = display.barb
    indices = barb_levels(s, 100.0 if display.skewt_top_hpa >= 100.0 else display.skewt_top_hpa)
    indices = [int(i) for i in indices if np.isfinite(s.u[i]) and np.isfinite(s.v[i])]
    if not indices:
        return
    idx = np.array(indices)
    factor = 1.0 if barb_unit == "m/s" else (1.0 / 0.514444)
    skew.plot_barbs(
        s.pressure_hpa[idx] * units.hPa,
        s.u[idx] * factor * units(barb_unit),
        s.v[idx] * factor * units(barb_unit),
        xloc=0.965,
        barb_increments={"half": half, "full": full, "flag": flag},
        length=6,
        linewidth=0.7,
        pivot="middle",
    )


def _draw_indices_box(ax, result: AnalysisResult, display: DisplayConfig, lang: str) -> None:
    lines = []
    for parcel in ("sb", "ml", "mu"):
        group = getattr(result.parcels, parcel)
        cape = fmt.describe(group.cape, "", fmt.KIND_SAME, display, 0)[0]
        cin_text = label(lang, "not_available") if group.cin.value is None else f"{abs(group.cin.value):.0f}"
        lcl = fmt.describe(group.lcl_z_agl, "", fmt.KIND_HEIGHT, display, 0)[0]
        lines.append(f"{parcel.upper():<4s} {label(lang, 'parcel_' + parcel)}  CAPE {cape:>5s}  CIN {cin_text:>4s} J/kg  LCL {lcl:>5s} {display.height_unit}")
    li = fmt.describe(result.parcels.sb.li, "", fmt.KIND_SAME, display, 1)[0]
    k = fmt.describe(result.indices.k_index, "", fmt.KIND_SAME, display, 1)[0]
    tt = fmt.describe(result.indices.total_totals, "", fmt.KIND_SAME, display, 1)[0]
    pwat = fmt.describe(result.indices.pwat, "", fmt.KIND_SAME, display, 1)[0]
    lines.append(f"{label(lang, 'li')} {li}  K {k}  TT {tt}  PWAT {pwat} mm")
    shear = fmt.describe(result.wind.bulk_shear_6km.magnitude, "", fmt.KIND_WIND, display, 1)[0]
    srh = fmt.describe(result.wind.srh_1km.total, "", fmt.KIND_SAME, display, 0)[0]
    lines.append(f"6 km {label(lang, 'bulk_shear')} {shear} {display.wind_unit}   1 km SRH {srh} m²/s²")
    ax.text(
        0.015,
        0.985,
        "\n".join(lines),
        transform=ax.transAxes,
        ha="left",
        va="top",
        fontsize=8.5,
        family=[resolve_font().family, "DejaVu Sans Mono"],
        bbox={"facecolor": "white", "alpha": 0.8, "edgecolor": "#cccccc", "boxstyle": "round,pad=0.3"},
    )
