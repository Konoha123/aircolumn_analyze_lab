"""render.style / render.format / render.common：显示配置、单位换算、文案与取样工具（02 第 6 节）。"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import pytest

from aircloumn_analyze.core.analyze import analyze
from aircloumn_analyze.core.result import ok, unavailable
from aircloumn_analyze.render import format as fmt, style
from aircloumn_analyze.render.common import barb_levels, build_title, effective_language, parcel_profile_celsius, with_font_warning
from aircloumn_analyze.render.style import (
    BARB_PRESETS,
    CJK_FONT_CANDIDATES,
    LABELS,
    DisplayConfig,
    format_value,
    height_to_display,
    label,
    resolve_font,
    wind_to_display,
)


def test_unit_conversion() -> None:
    assert wind_to_display(10.0, "m/s") == pytest.approx(10.0)
    assert wind_to_display(10.0, "kt") == pytest.approx(19.4384, abs=1e-3)
    assert wind_to_display(10.0, "km/h") == pytest.approx(36.0)
    assert height_to_display(1000.0, "ft") == pytest.approx(3280.84, abs=0.01)
    assert height_to_display(1000.0, "m") == 1000.0


def test_display_config_defaults_and_validation() -> None:
    config = DisplayConfig()
    assert (config.wind_unit, config.height_unit, config.barb_preset, config.lang) == ("m/s", "m", "ms_20_4_2", "zh")
    assert config.barb == (20.0, 4.0, 2.0, "m/s")
    assert BARB_PRESETS["kt_50_10_5"] == (50.0, 10.0, 5.0, "kt")
    assert config.to_dict()["parcel_for_skewt"] == "sb"
    assert config.with_language("en").lang == "en"
    invalid: list[dict[str, Any]] = [
        {"wind_unit": "mph"}, {"height_unit": "km"}, {"barb_preset": "x"}, {"lang": "fr"}, {"figure_format": "gif"},
        {"parcel_for_skewt": "xx"}, {"dpi": 0}, {"skewt_top_hpa": -1}, {"hodograph_top_km": 0},
    ]
    for kwargs in invalid:
        with pytest.raises(ValueError):
            DisplayConfig(**kwargs)


def test_format_value_and_describe() -> None:
    assert format_value(3.14159, 1) == "3.1"
    assert format_value(None, 1) == "—"
    assert format_value(2.0, 1, status="unavailable") == "—"
    display = DisplayConfig(wind_unit="kt", height_unit="ft", lang="en")
    assert fmt.describe(ok(10.0, "m/s"), "", fmt.KIND_WIND, display, 1) == ("19.4", "kt")
    assert fmt.describe(ok(1000.0, "m"), "", fmt.KIND_HEIGHT, display, 0) == ("3281", "ft")
    assert fmt.describe(ok(235.3, "J/kg"), "J/kg", fmt.KIND_SAME, display, 0) == ("235", "J/kg")
    assert fmt.describe(unavailable("m/s"), "", fmt.KIND_WIND, display, 1) == ("—", "")


def test_labels() -> None:
    assert set(LABELS["zh"]) == set(LABELS["en"])
    assert label("zh", "skewt_title") == "温度对数压力图"
    assert label("en", "skewt_title") == "Skew-T log-P"
    assert label("zh", "no_such_key") == "no_such_key"


def test_resolve_font_returns_family() -> None:
    resolution = resolve_font()
    assert resolution.family and isinstance(resolution.cjk_available, bool)


def test_cjk_font_candidates_are_cross_platform_with_linux_first() -> None:
    """07 §7 / DEC-55：单一跨平台有序列表，Linux 三款保持在前（Ubuntu 渲染不变）。"""
    assert CJK_FONT_CANDIDATES[:3] == ("Noto Sans CJK SC", "Droid Sans Fallback", "AR PL UMing CN")
    assert CJK_FONT_CANDIDATES[3:] == ("Microsoft YaHei", "PingFang SC", "SimHei", "Hiragino Sans GB", "SimSun")
    assert len(set(CJK_FONT_CANDIDATES)) == len(CJK_FONT_CANDIDATES)


def test_build_title(sounding_48839) -> None:
    title = build_title(sounding_48839, DisplayConfig(), "T")
    assert title == "T · 48839 BACH LONG VI (RADIOSONDE)\n名义 2026-11-30 00:00 UTC · 施放 2026-11-29 23:46 UTC · 来源 上传"
    english = build_title(sounding_48839, DisplayConfig(lang="en"), "T")
    assert english == "T · 48839 BACH LONG VI (RADIOSONDE)\nnominal 2026-11-30 00:00 UTC · launch 2026-11-29 23:46 UTC · src upload"
    no_nominal = build_title(replace(sounding_48839, nominal_time_utc=None), DisplayConfig(), "T")
    assert no_nominal == "T · 48839 BACH LONG VI (RADIOSONDE)\n施放 2026-11-29 23:46 UTC · 来源 上传"
    assert "src BUFR" in build_title(replace(sounding_48839, src="BUFR", source_kind="wyoming"), DisplayConfig(lang="en"), "T")
    assert effective_language(DisplayConfig(lang="en")) == "en"
    assert effective_language(DisplayConfig(lang="zh")) in ("zh", "en")


def test_build_title_falls_back_to_english_without_cjk_font(force_font, sounding_48839) -> None:
    """DEC-55：无 CJK 字体时标题两行的标签与图名一样回退英文（站名是数据，不翻译）。"""
    force_font("DejaVu Sans", False)
    assert effective_language(DisplayConfig()) == "en"
    assert build_title(sounding_48839, DisplayConfig(), "T") == "T · 48839 BACH LONG VI (RADIOSONDE)\nnominal 2026-11-30 00:00 UTC · launch 2026-11-29 23:46 UTC · src upload"
    assert build_title(sounding_48839, DisplayConfig(), label(effective_language(DisplayConfig()), "skewt_title")).startswith("Skew-T log-P · 48839")
    force_font(style.resolve_font().family, True)
    assert effective_language(DisplayConfig()) == "zh"
    assert "名义" in build_title(sounding_48839, DisplayConfig(), "T")


def test_with_font_warning(force_font, sounding_48839) -> None:
    """DEC-55：无 CJK 字体且 lang=zh 时追加 cjk_font_missing；其余情形原样返回；重复调用不叠加。"""
    result = analyze(sounding_48839)
    force_font(style.resolve_font().family, True)
    assert with_font_warning(result, DisplayConfig()) is result
    force_font("DejaVu Sans", False)
    assert with_font_warning(result, DisplayConfig(lang="en")) is result
    enriched = with_font_warning(result, DisplayConfig())
    assert enriched.warnings[:-1] == result.warnings
    last = enriched.warnings[-1]
    assert last.code == "cjk_font_missing" and last.level_index is None and last.message
    assert with_font_warning(enriched, DisplayConfig()) is enriched
    assert '"cjk_font_missing"' in enriched.to_json()


def test_barb_levels(sounding_48839, sounding_45004) -> None:
    coarse = barb_levels(sounding_48839, 100.0)
    assert coarse.size == int(np.count_nonzero(sounding_48839.pressure_hpa >= 100.0))
    fine = barb_levels(sounding_45004, 100.0)
    assert fine.size <= 40 and np.unique(fine).size == fine.size
    assert sounding_45004.pressure_hpa[fine].min() >= 100.0
    assert barb_levels(sounding_48839, 1000.0).size >= 1


def test_parcel_profile_for_display(sounding_48839) -> None:
    from aircloumn_analyze.core.analyze import analyze

    result = analyze(sounding_48839)
    sb = parcel_profile_celsius(sounding_48839, result, "sb")
    assert sb is not None and sb[0] == pytest.approx(23.4)
    assert parcel_profile_celsius(sounding_48839, result, "ml") is not None
    assert parcel_profile_celsius(sounding_48839, result, "unknown") is None
