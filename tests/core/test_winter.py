"""core.winter：0/−10/−20 ℃ 层、WBZ、暖鼻、冰雹区（指标定义对照 §6）。"""

from __future__ import annotations

import numpy as np
import pytest

from tests.conftest import make_sounding, need
from aircloumn_analyze.core import winter


def _ln_p_crossing(t_lower: float, t_upper: float, p_lower: float, p_upper: float, target: float = 0.0) -> float:
    fraction = (t_lower - target) / (t_lower - t_upper)
    return float(np.exp(np.log(p_lower) + fraction * (np.log(p_upper) - np.log(p_lower))))


def test_temperature_levels_48839(sounding_48839) -> None:
    levels = winter.temperature_levels(sounding_48839)
    zero, m10, m20 = levels["hgt_0c"], levels["hgt_m10c"], levels["hgt_m20c"]
    assert zero is not None and m10 is not None and m20 is not None
    assert zero.pressure_hpa == pytest.approx(_ln_p_crossing(5.6, -0.8, 647.0, 595.0), abs=0.2)
    assert zero.pressure_hpa == pytest.approx(601.3, abs=0.2) and zero.height_m_agl == pytest.approx(4441.4, abs=1.0)
    assert m10.pressure_hpa == pytest.approx(_ln_p_crossing(-8.5, -15.7, 467.0, 413.0, -10.0), abs=0.2)
    assert m20.pressure_hpa == pytest.approx(_ln_p_crossing(-17.9, -24.7, 400.0, 364.0, -20.0), abs=0.2)
    assert zero.height_m_msl - 7.0 == pytest.approx(zero.height_m_agl)
    assert zero.height_m_msl < m10.height_m_msl < m20.height_m_msl


def test_warm_nose_48839(sounding_48839) -> None:
    levels = winter.temperature_levels(sounding_48839)
    zero = levels["hgt_0c"]
    assert zero is not None
    nose = winter.warm_nose(sounding_48839, zero)
    assert nose is not None
    assert nose.max_temperature_c == pytest.approx(1.2)
    assert nose.top_pressure_hpa == pytest.approx(_ln_p_crossing(0.6, -0.3, 549.0, 540.0), abs=0.2)
    assert nose.top_pressure_hpa < zero.pressure_hpa


def test_no_warm_nose_45004(sounding_45004) -> None:
    levels = winter.temperature_levels(sounding_45004)
    zero = levels["hgt_0c"]
    assert zero is not None
    assert winter.warm_nose(sounding_45004, zero) is None


def test_hail_zone_and_wbz(sounding_48839, sounding_45004) -> None:
    for s in (sounding_48839, sounding_45004):
        levels = winter.temperature_levels(s)
        zero, m20 = levels["hgt_0c"], levels["hgt_m20c"]
        assert zero is not None and m20 is not None
        depth = winter.hail_zone_depth(levels)
        assert need(depth) == pytest.approx(m20.height_m_msl - zero.height_m_msl)
        wbz = winter.wet_bulb_zero(s)
        assert wbz is not None and wbz.height_m_msl < zero.height_m_msl
    assert winter.hail_zone_depth({"hgt_0c": None, "hgt_m20c": None}) is None
    assert winter.hail_zone_depth(winter.temperature_levels(sounding_48839)) == pytest.approx(3396.6, abs=1.0)


def test_missing_crossings_return_none() -> None:
    p = [1000.0, 800.0, 600.0]
    s = make_sounding(p, [20.0, 15.0, 10.0], [10.0, 5.0, 0.0])
    levels = winter.temperature_levels(s)
    assert all(level is None for level in levels.values())
    assert winter.warm_nose(s, None) is None


def test_exact_value_at_a_level_is_returned_directly() -> None:
    p = [1000.0, 700.0, 500.0]
    s = make_sounding(p, [5.0, 0.0, -5.0], [-5.0, -10.0, -15.0])
    level = winter.first_crossing(s, s.temperature_c, 0.0)
    assert level is not None and level.pressure_hpa == 700.0
    surface = winter.first_crossing(s, s.temperature_c, 5.0)
    assert surface is not None and surface.pressure_hpa == 1000.0 and surface.height_m_agl == 0.0
