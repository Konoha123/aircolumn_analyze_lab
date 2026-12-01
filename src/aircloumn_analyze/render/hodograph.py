"""render.hodograph：风速矢端图（02 第 4.2 节）。"""

from __future__ import annotations

import math

import numpy as np
import matplotlib.figure
import matplotlib.pyplot as plt
from matplotlib.patches import Circle

from aircloumn_analyze.core import wind as wind_mod
from aircloumn_analyze.core.model import Sounding
from aircloumn_analyze.core.result import AnalysisResult
from aircloumn_analyze.render.common import build_title, effective_language
from aircloumn_analyze.render.style import WIND_UNIT_FACTOR, DisplayConfig, label

BANDS = ((0.0, 3000.0, "#d62728"), (3000.0, 6000.0, "#ff7f0e"), (6000.0, 9000.0, "#2ca02c"), (9000.0, 12000.0, "#1f77b4"))
BAND_LABELS_KM = (1.0, 3.0, 6.0, 9.0, 12.0)
RING_UNITS = (10.0, 5.0)


def build_hodograph(s: Sounding, result: AnalysisResult, display: DisplayConfig) -> matplotlib.figure.Figure:
    lang = effective_language(display)
    factor = WIND_UNIT_FACTOR[display.wind_unit]
    fig, ax = plt.subplots(figsize=(7, 7))
    top_m = min(display.hodograph_top_km * 1000.0, float(s.height_agl_m[-1]))
    heights = np.unique(np.concatenate([np.arange(0.0, top_m, 50.0), [top_m], [b for band in BANDS for b in band[:2] if b <= top_m]]))
    u = np.full(heights.shape, np.nan)
    v = np.full(heights.shape, np.nan)
    for i, z in enumerate(heights):
        vec = wind_mod.wind_at_height(s, float(z))
        if vec is not None and math.isfinite(vec.u) and math.isfinite(vec.v):
            u[i], v[i] = vec.u * factor, vec.v * factor
    for low, high, color in BANDS:
        mask = (heights >= low) & (heights <= high)
        if mask.sum() >= 2:
            ax.plot(u[mask], v[mask], color=color, linewidth=2.0)
    max_speed = float(np.nanmax(np.hypot(u, v))) if np.isfinite(u).any() else 0.0
    extent = _extent(max_speed, factor, display.wind_unit)
    _draw_rings(ax, extent, display.wind_unit)
    for km in BAND_LABELS_KM:
        if km * 1000.0 <= top_m:
            vec = wind_mod.wind_at_height(s, km * 1000.0)
            if vec is not None and math.isfinite(vec.u):
                x, y = vec.u * factor, vec.v * factor
                ax.plot(x, y, "o", color="black", markersize=3)
                ax.annotate(f"{km:g} km", (x, y), xytext=(-6, 6), textcoords="offset points", fontsize=8, ha="right")
    _draw_motions(ax, s, result, display, factor, lang)
    ax.set_xlim(-extent * 1.03, extent * 1.03)
    ax.set_ylim(-extent * 1.03, extent * 1.03)
    ax.set_aspect("equal")
    ax.set_xlabel(f"u ({display.wind_unit})")
    ax.set_ylabel(f"v ({display.wind_unit})")
    ax.set_title(build_title(s, display, label(lang, "hodograph_title")), fontsize=11)
    ax.grid(False)
    return fig


def _extent(max_speed: float, factor: float, unit: str) -> float:
    ring = _ring_size(max_speed, unit)
    return math.ceil((max_speed + 5.0 * factor) / ring) * ring


def _ring_size(max_speed: float, unit: str) -> float:
    base = RING_UNITS[0] if unit == "m/s" else RING_UNITS[0]
    return base if max_speed > 20.0 else RING_UNITS[1]


def _draw_rings(ax, extent: float, unit: str) -> None:
    ring = _ring_size(extent, unit)
    for radius in np.arange(ring, extent + ring / 2.0, ring):
        circle = Circle((0.0, 0.0), radius, fill=False, color="#bbbbbb", linewidth=0.6, linestyle="--")
        ax.add_patch(circle)
        ax.text(radius, 0.0, f"{radius:g}", fontsize=7, color="#888888", ha="center", va="bottom")
    ax.axhline(0.0, color="#dddddd", linewidth=0.6)
    ax.axvline(0.0, color="#dddddd", linewidth=0.6)


def _draw_motions(ax, s: Sounding, result: AnalysisResult, display: DisplayConfig, factor: float, lang: str) -> list:
    """风暴运动用图例而非逐点标注，避免与高度标签重叠。"""
    from matplotlib.lines import Line2D

    handles: list[Line2D] = []

    def point(group: dict, marker: str, color: str, text: str) -> None:
        u_value, v_value = group["u"].value, group["v"].value
        if u_value is None or v_value is None:
            return
        x, y = u_value * factor, v_value * factor
        line = ax.plot(x, y, marker=marker, color=color, markersize=8, markeredgewidth=1.5, linestyle="none", label=text)[0]
        handles.append(line)

    wind = result.wind
    point(wind["storm_motion_rm"], "x", "#d62728", label(lang, "rm"))
    point(wind["storm_motion_lm"], "x", "#1f77b4", label(lang, "lm"))
    point(wind["mean_wind_0_6km"], "o", "#000000", label(lang, "mean_wind_short"))
    if display.show_corfidi:
        point(wind["corfidi_up"], "^", "#9467bd", "Corfidi up")
        point(wind["corfidi_down"], "v", "#9467bd", "Corfidi down")
    if display.show_critical_angle:
        u0, v0 = float(s.u[0]) * factor, float(s.v[0]) * factor
        ax.plot([0.0, u0], [0.0, v0], color="#555555", linewidth=0.8, linestyle=":")
    if handles:
        ax.legend(handles=handles, loc="lower left", fontsize=8, framealpha=0.8)
    return handles
