"""render：绘图层。只依赖 core；在导入 pyplot 之前设置 Agg 后端（03 第 7 节）。"""

from __future__ import annotations

import io
import warnings
from typing import Callable

import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.figure  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

plt.ioff()

warnings.filterwarnings("ignore", message="The interval_contains function was deprecated", category=matplotlib.MatplotlibDeprecationWarning)
warnings.filterwarnings("ignore", message="Saturation mixing ratio is undefined", category=UserWarning)

from aircloumn_analyze.core.model import Sounding  # noqa: E402
from aircloumn_analyze.core.result import FIGURE_IDS, AnalysisResult  # noqa: E402
from aircloumn_analyze.render.hodograph import build_hodograph  # noqa: E402
from aircloumn_analyze.render.profiles import build_wind_profile  # noqa: E402
from aircloumn_analyze.render.skewt import build_skewt  # noqa: E402
from aircloumn_analyze.render.style import DisplayConfig, resolve_font  # noqa: E402
from aircloumn_analyze.render.table import build_indices_table  # noqa: E402
from aircloumn_analyze.render.common import with_font_warning  # noqa: E402

__all__ = ["FIGURE_IDS", "build_hodograph", "build_indices_table", "build_skewt", "build_wind_profile", "figure_to_bytes", "render_figure", "with_font_warning"]

Builder = Callable[[Sounding, AnalysisResult, DisplayConfig], matplotlib.figure.Figure]

BUILDERS: dict[str, Builder] = {
    "skewt": build_skewt,
    "hodograph": build_hodograph,
    "wind_profile": build_wind_profile,
    "indices_table": build_indices_table,
}


def render_figure(figure_id: str, sounding: Sounding, result: AnalysisResult, display: DisplayConfig | None = None) -> matplotlib.figure.Figure:
    """按 figure_id 出图；调用方负责 plt.close(fig)。"""
    if figure_id not in BUILDERS:
        raise KeyError(f"未知的 figure_id {figure_id!r}，可选：{tuple(BUILDERS)}")
    config = display if display is not None else DisplayConfig()
    family = resolve_font().family
    with matplotlib.rc_context({"font.family": [family, "DejaVu Sans"], "axes.unicode_minus": False}):
        return BUILDERS[figure_id](sounding, result, config)


def figure_to_bytes(fig: matplotlib.figure.Figure, fmt: str = "png") -> bytes:
    if fmt not in ("png", "svg", "pdf"):
        raise ValueError("fmt 必须是 png/svg/pdf")
    buffer = io.BytesIO()
    fig.savefig(buffer, format=fmt, dpi=fig.dpi)
    return buffer.getvalue()
