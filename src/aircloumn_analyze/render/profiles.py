"""render.profiles：风廓线图（02 第 4.3 节）。"""

from __future__ import annotations

import matplotlib.figure
import matplotlib.pyplot as plt
import numpy as np

from aircloumn_analyze.core.model import Sounding
from aircloumn_analyze.core.result import AnalysisResult
from aircloumn_analyze.render import format as fmt
from aircloumn_analyze.render.common import build_title, effective_language
from aircloumn_analyze.render.style import HEIGHT_UNIT_FACTOR, WIND_UNIT_FACTOR, DisplayConfig, label

DIRECTION_TICKS = (0, 90, 180, 270, 360)
DIRECTION_LABELS = {"zh": ("北", "东", "南", "西", "北"), "en": ("N", "E", "S", "W", "N")}
AXES_MARGINS = {"top": 0.86, "bottom": 0.15}
TITLE_Y = 0.99
INDICES_ANCHOR = (0.9, 0.01)


def build_wind_profile(s: Sounding, result: AnalysisResult, display: DisplayConfig) -> matplotlib.figure.Figure:
    lang = effective_language(display)
    wind_factor = WIND_UNIT_FACTOR[display.wind_unit]
    height_factor = HEIGHT_UNIT_FACTOR[display.height_unit]
    top_m = min(display.hodograph_top_km * 1000.0, float(s.height_agl_m[-1]))
    mask = (s.height_agl_m <= top_m) & np.isfinite(s.wind_speed_ms)
    fig, ax = plt.subplots(figsize=(6, 8))
    fig.subplots_adjust(**AXES_MARGINS)
    ax.plot(s.wind_speed_ms[mask] * wind_factor, s.height_agl_m[mask] * height_factor, color="#1f77b4", linewidth=1.8, label=label(lang, "wind_speed"))
    ax2 = ax.twiny()
    dir_mask = mask & np.isfinite(s.wind_dir_deg)
    dir_idx = np.flatnonzero(dir_mask)
    if dir_idx.size > 150:
        dir_idx = dir_idx[np.linspace(0, dir_idx.size - 1, 150).astype(int)]
    ax2.scatter(s.wind_dir_deg[dir_idx], s.height_agl_m[dir_idx] * height_factor, s=5, color="#ff7f0e", alpha=0.8, label=label(lang, "wind_direction"))
    ax2.set_xlim(0.0, 360.0)
    ax2.set_xticks(DIRECTION_TICKS)
    ax2.set_xticklabels(DIRECTION_LABELS[lang], fontsize=9)
    ax2.set_xlabel(label(lang, "wind_direction") + " (°)", fontsize=9)
    ax.set_ylim(0.0, top_m * height_factor)
    ax.set_xlabel(f"{label(lang, 'wind_speed')} ({display.wind_unit})")
    ax.set_ylabel(f"{label(lang, 'height_agl')} ({display.height_unit})")
    ax.grid(True, color="#e5e5e5")
    wind = result.wind
    lines = [
        f"1 km {label(lang, 'bulk_shear')} {fmt.describe(wind.bulk_shear_1km.magnitude, '', fmt.KIND_WIND, display, 1)[0]} {display.wind_unit}",
        f"6 km {label(lang, 'bulk_shear')} {fmt.describe(wind.bulk_shear_6km.magnitude, '', fmt.KIND_WIND, display, 1)[0]} {display.wind_unit}",
        f"0–6 km {label(lang, 'mean_wind')} {fmt.describe(wind.mean_wind_0_6km.magnitude, '', fmt.KIND_WIND, display, 1)[0]} {display.wind_unit}",
    ]
    fig.text(
        INDICES_ANCHOR[0],
        INDICES_ANCHOR[1],
        "\n".join(lines),
        ha="right",
        va="bottom",
        fontsize=9,
        bbox={"facecolor": "white", "alpha": 0.75, "edgecolor": "#cccccc"},
    )
    fig.suptitle(build_title(s, display, label(lang, "wind_profile_title")), fontsize=10, y=TITLE_Y)
    return fig
