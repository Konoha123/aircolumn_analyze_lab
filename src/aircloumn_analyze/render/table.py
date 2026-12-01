"""render.table：指标表成图（02 第 4.4 节）。"""

from __future__ import annotations

import matplotlib.figure
import matplotlib.pyplot as plt

from aircloumn_analyze.core.model import Sounding
from aircloumn_analyze.core.result import AnalysisResult, LevelValues, Value, ok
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

    def level(prefix: str, values: LevelValues) -> None:
        add("levels", f"{prefix} hPa", values.pressure_hpa, "", fmt.KIND_SAME, 0)
        add("levels", f"{prefix} AGL", values.height_m_agl, "", fmt.KIND_HEIGHT, 0)

    rows: list[Row] = []
    add("profile", label(lang, "n_levels"), ok(float(len(s)), ""), "", fmt.KIND_SAME, 0)
    rows.append((label(lang, "profile"), label(lang, "granularity"), s.granularity, ""))
    for parcel, key in (("sb", "parcel_sb"), ("ml", "parcel_ml"), ("mu", "parcel_mu")):
        group = getattr(result.parcels, parcel)
        add("thermodynamics", f"CAPE {label(lang, key)}", group.cape, "J/kg", fmt.KIND_SAME, 0)
        add("thermodynamics", f"CIN {label(lang, key)}", group.cin, "J/kg", fmt.KIND_SAME, 0)
        add("thermodynamics", f"LCL {label(lang, key)}", group.lcl_z_agl, "", fmt.KIND_HEIGHT, 0)
        add("thermodynamics", f"LI {label(lang, key)}", group.li, "K", fmt.KIND_SAME, 1)
    indices = result.indices
    for name, value, suffix, decimals in (
        ("Showalter", indices.showalter, "K", 1), ("K", indices.k_index, "K", 1), ("VT", indices.vertical_totals, "K", 1),
        ("CT", indices.cross_totals, "K", 1), ("TT", indices.total_totals, "K", 1), ("SWEAT", indices.sweat_index, "", 1),
        ("PWAT", indices.pwat, "mm", 1), ("DCAPE", indices.dcape, "J/kg", 0),
    ):
        add("thermodynamics", name, value, suffix, fmt.KIND_SAME, decimals)
    levels = result.levels
    for prefix, values in (("LCL", levels.lcl), ("LFC", levels.lfc), ("EL", levels.el), ("0 °C", levels.hgt_0c), ("−10 °C", levels.hgt_m10c), ("−20 °C", levels.hgt_m20c), ("WBZ", levels.wbz)):
        level(prefix, values)
    add("levels", label(lang, "hail_zone"), levels.hail_zone_depth, "", fmt.KIND_HEIGHT, 0)
    wind = result.wind
    for name, vector in (("0–1 km", wind.bulk_shear_1km), ("0–3 km", wind.bulk_shear_3km), ("0–6 km", wind.bulk_shear_6km), ("0–8 km", wind.bulk_shear_8km)):
        add("wind_group", f"{name} {label(lang, 'bulk_shear')}", vector.magnitude, "", fmt.KIND_WIND, 1)
    add("wind_group", f"0–6 km {label(lang, 'mean_wind')}", wind.mean_wind_0_6km.magnitude, "", fmt.KIND_WIND, 1)
    add("wind_group", label(lang, "rm"), wind.storm_motion_rm.magnitude, "", fmt.KIND_WIND, 1)
    add("wind_group", label(lang, "lm"), wind.storm_motion_lm.magnitude, "", fmt.KIND_WIND, 1)
    for name, values in (("0–1 km", wind.srh_1km), ("0–3 km", wind.srh_3km)):
        add("wind_group", f"{name} {label(lang, 'srh')}", values.total, "m²/s²", fmt.KIND_SAME, 0)
    add("wind_group", f"{label(lang, 'effective_inflow_layer')} {label(lang, 'srh')}", wind.srh_effective.total, "m²/s²", fmt.KIND_SAME, 0)
    add("wind_group", f"{label(lang, 'effective_inflow_layer')} {label(lang, 'bulk_shear')}", wind.bulk_shear_effective.magnitude, "", fmt.KIND_WIND, 1)
    for name, vector in (("0–1 km", wind.srw_1km), ("0–2 km", wind.srw_2km), ("0–6 km", wind.srw_6km), ("0–8 km", wind.srw_8km)):
        add("wind_group", f"{name} SRW", vector.magnitude, "", fmt.KIND_WIND, 1)
    add("wind_group", label(lang, "critical_angle"), wind.critical_angle, "°", fmt.KIND_SAME, 0)
    return rows
