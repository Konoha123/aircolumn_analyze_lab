"""core.thermo_indices：稳定度与湿度指数（02 第 3.4 节；金标容差见 04 第 5 节）。"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from tests.conftest import load_reference, need, truncate_sounding
from aircloumn_analyze.core import thermo, thermo_indices

REFERENCE_48839 = load_reference("48839")
REFERENCE_45004 = load_reference("45004")


@pytest.mark.parametrize(
    ("sounding", "reference"),
    [("sounding_48839", REFERENCE_48839), ("sounding_45004", REFERENCE_45004)],
)
def test_parcel_independent_indices_match_wyoming(sounding, reference, request) -> None:
    s = request.getfixturevalue(sounding)
    assert abs(need(thermo_indices.showalter_index(s)) - reference["SHOW"]) <= 0.5
    assert abs(need(thermo_indices.k_index(s)) - reference["KINX"]) <= 0.5
    assert abs(need(thermo_indices.vertical_totals(s)) - reference["VTOT"]) <= 0.5
    assert abs(need(thermo_indices.cross_totals(s)) - reference["CTOT"]) <= 0.5
    assert abs(need(thermo_indices.total_totals(s)) - reference["TOTL"]) <= 0.5
    assert abs(need(thermo_indices.sweat_index(s)) - reference["SWET"]) <= 10.0
    assert abs(need(thermo_indices.precipitable_water(s)) - reference["PWAT"]) <= max(1.0, 0.05 * reference["PWAT"])
    dcape, source = thermo_indices.downdraft_cape(s)
    assert abs(need(dcape) - reference["DCAPE"]) <= max(20.0, 0.10 * reference["DCAPE"])
    assert 500.0 <= need(source) <= 700.0


def test_k_index_formula_by_hand(sounding_48839) -> None:
    s = sounding_48839
    t850, t700, t500 = (thermo.state_at_pressure(s, p)["temperature_c"] for p in (850.0, 700.0, 500.0))
    td850, td700 = (thermo.state_at_pressure(s, p)["dewpoint_c"] for p in (850.0, 700.0))
    assert need(thermo_indices.k_index(s)) == pytest.approx((t850 - t500) + td850 - (t700 - td700), abs=0.05)
    assert need(thermo_indices.total_totals(s)) == pytest.approx(need(thermo_indices.vertical_totals(s)) + need(thermo_indices.cross_totals(s)))


def test_shallow_profile_indices_unavailable(sounding_48839) -> None:
    shallow = truncate_sounding(sounding_48839, 700.0)
    assert thermo_indices.showalter_index(shallow) is None
    assert thermo_indices.k_index(shallow) is None
    assert thermo_indices.vertical_totals(shallow) is None
    assert thermo_indices.cross_totals(shallow) is None
    assert thermo_indices.total_totals(shallow) is None
    assert thermo_indices.sweat_index(shallow) is None
    assert thermo_indices.downdraft_cape(shallow) == (None, None)
    assert thermo_indices.precipitable_water(shallow) is not None
    assert need(thermo_indices.precipitable_water(shallow)) < need(thermo_indices.precipitable_water(sounding_48839))


def test_pwat_top_option(sounding_48839) -> None:
    whole = need(thermo_indices.precipitable_water(sounding_48839))
    to400 = need(thermo_indices.precipitable_water(sounding_48839, top_hpa=400.0))
    assert 0.9 * whole < to400 < whole
    assert thermo_indices.precipitable_water(sounding_48839, top_hpa=5.0) == pytest.approx(whole)
    assert thermo_indices.precipitable_water(sounding_48839, top_hpa=1500.0) is None


def test_sweat_unavailable_without_wind_at_850(sounding_48839) -> None:
    assert need(thermo_indices.sweat_index(sounding_48839)) == pytest.approx(278.1, abs=0.1)
    near850 = int(np.argmin(np.abs(sounding_48839.pressure_hpa - 850.0)))
    speed = sounding_48839.wind_speed_ms.copy()
    speed[near850] = float("nan")
    assert thermo_indices.sweat_index(replace(sounding_48839, wind_speed_ms=speed)) is None


def test_dcape_and_source(sounding_48839) -> None:
    dcape, source = thermo_indices.downdraft_cape(sounding_48839)
    assert need(dcape) == pytest.approx(962.3, abs=1.0) and need(source) == pytest.approx(573.0, abs=0.5)


def test_ccl_and_convective_temperature(sounding_48839) -> None:
    p_ccl, t_ccl, t_conv = thermo_indices.ccl_and_convective_temperature(sounding_48839)
    assert (need(p_ccl), need(t_ccl), need(t_conv)) == pytest.approx((979.0, 21.6, 25.2), abs=0.2)
    assert need(t_conv) > sounding_48839.temperature_c[0]


def test_dewpoint_missing_makes_humidity_indices_unavailable(sounding_48839) -> None:
    s = replace(sounding_48839, dewpoint_c=np.full_like(sounding_48839.dewpoint_c, np.nan))
    assert thermo_indices.precipitable_water(s) is None
    assert thermo_indices.downdraft_cape(s) == (None, None)
    assert thermo_indices.ccl_and_convective_temperature(s) == (None, None, None)
    assert thermo_indices.k_index(s) is None
    assert thermo_indices.showalter_index(s) is None
    assert thermo_indices.vertical_totals(s) is not None
