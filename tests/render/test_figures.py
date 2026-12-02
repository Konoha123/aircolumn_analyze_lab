"""render.figures：四类图的渲染、导出与字体（02 第 4 节；04 第 8 节）。"""

from __future__ import annotations

import warnings

import matplotlib.figure
import matplotlib.pyplot as plt
import pytest

from aircloumn_analyze.core.analyze import analyze
from aircloumn_analyze.core.result import FIGURE_IDS
from aircloumn_analyze.render import figure_to_bytes, render_figure
from aircloumn_analyze.render.common import font_family
from aircloumn_analyze.render.style import DisplayConfig, resolve_font

SAMPLES = ("sounding_48839", "sounding_45004")


@pytest.fixture(scope="module")
def results(request):
    return {name: analyze(request.getfixturevalue(name)) for name in SAMPLES}


@pytest.mark.parametrize("figure_id", FIGURE_IDS)
@pytest.mark.parametrize("sample", SAMPLES)
def test_render_and_export(sample, figure_id, request, results) -> None:
    s = request.getfixturevalue(sample)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        fig = render_figure(figure_id, s, results[sample], DisplayConfig(dpi=72))
        png = figure_to_bytes(fig, "png")
        svg = figure_to_bytes(fig, "svg")
        pdf = figure_to_bytes(fig, "pdf")
        plt.close(fig)
    assert isinstance(fig, matplotlib.figure.Figure)
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 1000
    assert svg.lstrip().startswith((b"<?xml", b"<svg"))
    assert pdf.startswith(b"%PDF")
    glyph_warnings = [str(w.message) for w in caught if "Glyph" in str(w.message) or "missing from font" in str(w.message)]
    assert glyph_warnings == []


def test_unknown_figure_id(sounding_48839, results) -> None:
    with pytest.raises(KeyError):
        render_figure("nope", sounding_48839, results["sounding_48839"])


def test_render_without_cjk_font_has_no_glyph_warnings(force_font, sounding_48839, results) -> None:
    """04 §8 / DEC-55：强制无 CJK 字体时四张图的标签全部回退英文，不出现字形告警。"""
    force_font("DejaVu Sans", False)
    texts: list[str] = []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for figure_id in FIGURE_IDS:
            fig = render_figure(figure_id, sounding_48839, results["sounding_48839"], DisplayConfig(lang="zh"))
            try:
                assert len(figure_to_bytes(fig, "png")) > 1000
                texts.append(fig.get_suptitle())
                texts.extend(ax.get_title() for ax in fig.axes)
                texts.extend(f"{ax.get_xlabel()} {ax.get_ylabel()}" for ax in fig.axes)
                texts.extend(text.get_text() for ax in fig.axes for text in ax.texts)
            finally:
                plt.close(fig)
    assert [str(w.message) for w in caught if "Glyph" in str(w.message) or "missing from font" in str(w.message)] == []
    assert not [text for text in texts if any("\u4e00" <= char <= "\u9fff" for char in text)]


def test_invalid_format(sounding_48839, results) -> None:
    fig = render_figure("skewt", sounding_48839, results["sounding_48839"])
    try:
        with pytest.raises(ValueError):
            figure_to_bytes(fig, "gif")
    finally:
        plt.close(fig)


@pytest.mark.parametrize(
    "config",
    [
        DisplayConfig(lang="en"),
        DisplayConfig(wind_unit="kt", height_unit="ft"),
        DisplayConfig(show_wetbulb=True, show_frostpoint=True, parcel_for_skewt="mu"),
        DisplayConfig(show_corfidi=True, show_critical_angle=True),
        DisplayConfig(barb_preset="kt_50_10_5", skewt_top_hpa=300.0, hodograph_top_km=6.0),
    ],
)
def test_display_options_render(config: DisplayConfig, sounding_48839, results) -> None:
    for figure_id in FIGURE_IDS:
        fig = render_figure(figure_id, sounding_48839, results["sounding_48839"], config)
        try:
            assert len(figure_to_bytes(fig, "png")) > 1000
        finally:
            plt.close(fig)


def test_texts_use_resolved_font(sounding_48839, results) -> None:
    fig = render_figure("skewt", sounding_48839, results["sounding_48839"])
    try:
        family = font_family()
        texts = [t for ax in fig.axes for t in ax.texts] + [ax.title for ax in fig.axes] + [ax.xaxis.label for ax in fig.axes] + [ax.yaxis.label for ax in fig.axes]
        assert texts
        for text in texts:
            assert family in text.get_fontfamily()
    finally:
        plt.close(fig)


def test_skewt_axes_limits(sounding_45004, results) -> None:
    fig = render_figure("skewt", sounding_45004, results["sounding_45004"], DisplayConfig(skewt_top_hpa=250.0))
    try:
        ax = fig.axes[0]
        assert ax.get_ylim() == (1050.0, 250.0)
        assert ax.get_xlim()[1] > 50.0
    finally:
        plt.close(fig)


def test_hodograph_extent_follows_top_km(sounding_45004, results) -> None:
    for top_km, expected in ((12.0, 12000.0), (6.0, 6000.0)):
        fig = render_figure("wind_profile", sounding_45004, results["sounding_45004"], DisplayConfig(hodograph_top_km=top_km))
        try:
            assert fig.axes[0].get_ylim()[1] == expected
        finally:
            plt.close(fig)


def test_indices_table_rows(sounding_45004, results) -> None:
    fig = render_figure("indices_table", sounding_45004, results["sounding_45004"])
    try:
        table = fig.axes[0].tables[0]
        cells = table.get_celld()
        nrows = max(row for (row, _) in cells)
        assert nrows >= 50
        values = [cells[(row, 2)].get_text().get_text() for row in range(1, nrows + 1)]
        assert "—" in values
        assert resolve_font().family
    finally:
        plt.close(fig)
