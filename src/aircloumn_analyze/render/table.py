"""render.table：指标表成图（02 第 4.4 节）。"""

from __future__ import annotations

import matplotlib.figure
import matplotlib.pyplot as plt

from aircloumn_analyze.core.model import Sounding
from aircloumn_analyze.core.result import AnalysisResult, Value, ok
from aircloumn_analyze.render import format as fmt
from aircloumn_analyze.render.common import build_title, effective_language
from aircloumn_analyze.render.style import DisplayConfig, label

Row = tuple[str, str, str, str]


def build_indices_table(s: Sounding, result: AnalysisResult, display: DisplayConfig) -> matplotlib.figure.Figure:
    lang = effective_language(display)
    rows = _rows(s, result, display, lang)
    fig, ax = plt.subplots(figsize=(7.5, 1.6 + 0.24 * len(rows)))
    ax.axis("off")
    table = ax.table(
        cellText=rows,
        colLabels=[label(lang, "group"), label(lang, "index"), "", label(lang, "unit")],
        loc="upper center",
        cellLoc="left",
        colLoc="left",
        colWidths=[0.22, 0.33, 0.2, 0.25],
    )
    table.auto_set_font_size(False)
    table.set_fontsize(8.5)
    table.scale(1.0, 1.2)
    fig.suptitle(build_title(s, display, label(lang, "indices_title")), fontsize=10, y=0.995)
    fig.subplots_adjust(top=0.97, bottom=0.02)
    return fig


def _rows(s: Sounding, result: AnalysisResult, display: DisplayConfig, lang: str) -> list[Row]:
    def add(group: str, name: str, value: Value, suffix: str, kind: str, decimals: int) -> None:
        text, unit = fmt.describe(value, suffix, kind, display, decimals)
        rows.append((label(lang, group), name, text, unit))

    rows: list[Row] = []
    add("profile", label(lang, "n_levels"), ok(float(len(s)), ""), "", fmt.KIND_SAME, 0)
    rows.append((label(lang, "profile"), label(lang, "granularity"), s.granularity, ""))
    for parcel, key in (("sb", "parcel_sb"), ("ml", "parcel_ml"), ("mu", "parcel_mu")):
        group = result.parcels[parcel]
        add("thermodynamics", f"CAPE {label(lang, key)}", group["cape"], "J/kg", fmt.KIND_SAME, 0)
        add("thermodynamics", f"CIN {label(lang, key)}", group["cin"], "J/kg", fmt.KIND_SAME, 0)
        add("thermodynamics", f"LCL {label(lang, key)}", group["lcl_z_agl"], "", fmt.KIND_HEIGHT, 0)
        add("thermodynamics", f"LI {label(lang, key)}", group["li"], "K", fmt.KIND_SAME, 1)
    for key, name, suffix, decimals in (
        ("showalter", "Showalter", "K", 1), ("k_index", "K", "K", 1), ("vertical_totals", "VT", "K", 1), ("cross_totals", "CT", "K", 1),
        ("total_totals", "TT", "K", 1), ("sweat_index", "SWEAT", "", 1), ("pwat", "PWAT", "mm", 1), ("dcape", "DCAPE", "J/kg", 0),
    ):
        add("thermodynamics", name, result.indices[key], suffix, fmt.KIND_SAME, decimals)
    for key, name in (("lcl", "LCL"), ("lfc", "LFC"), ("el", "EL"), ("hgt_0c", "0 °C"), ("hgt_m10c", "−10 °C"), ("hgt_m20c", "−20 °C"), ("wbz", "WBZ")):
        add("levels", f"{name} hPa", result.levels[key]["pressure_hpa"], "", fmt.KIND_SAME, 0)
        add("levels", f"{name} AGL", result.levels[key]["height_m_agl"], "", fmt.KIND_HEIGHT, 0)
    add("levels", label(lang, "hail_zone"), result.levels["hail_zone"]["depth_m"], "", fmt.KIND_HEIGHT, 0)
    for km in ("1km", "3km", "6km", "8km"):
        add("wind_group", f"0–{km[:-2]} km {label(lang, 'bulk_shear')}", result.wind["bulk_shear_" + km]["magnitude"], "", fmt.KIND_WIND, 1)
    add("wind_group", f"0–6 km {label(lang, 'mean_wind')}", result.wind["mean_wind_0_6km"]["magnitude"], "", fmt.KIND_WIND, 1)
    add("wind_group", label(lang, "rm"), result.wind["storm_motion_rm"]["magnitude"], "", fmt.KIND_WIND, 1)
    add("wind_group", label(lang, "lm"), result.wind["storm_motion_lm"]["magnitude"], "", fmt.KIND_WIND, 1)
    for km in ("1km", "3km"):
        add("wind_group", f"0–{km[:-2]} km {label(lang, 'srh')}", result.wind["srh_" + km]["total"], "m²/s²", fmt.KIND_SAME, 0)
    add("wind_group", f"{label(lang, 'effective_inflow_layer')} {label(lang, 'srh')}", result.wind["srh_effective"]["total"], "m²/s²", fmt.KIND_SAME, 0)
    add("wind_group", f"{label(lang, 'effective_inflow_layer')} {label(lang, 'bulk_shear')}", result.wind["bulk_shear_effective"]["magnitude"], "", fmt.KIND_WIND, 1)
    for km in ("1km", "2km", "6km", "8km"):
        add("wind_group", f"0–{km[:-2]} km SRW", result.wind["srw_" + km]["magnitude"], "", fmt.KIND_WIND, 1)
    add("wind_group", label(lang, "critical_angle"), result.wind["critical_angle"], "°", fmt.KIND_SAME, 0)
    return rows
