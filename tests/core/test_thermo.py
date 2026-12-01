"""core.thermo：派生量与插值（指标定义对照 §1–2）。"""

from __future__ import annotations

import numpy as np
import pytest

from tests.conftest import make_sounding
from aircloumn_analyze.core import thermo


def test_interp_logp_exact_at_levels_and_midpoint(sounding_48839) -> None:
    s = sounding_48839
    p = s.pressure_hpa
    t = s.temperature_c
    assert thermo.interp_logp(p, t, float(p[10])) == pytest.approx(float(t[10]))
    mid = float(np.sqrt(p[10] * p[11]))
    expected = float(t[10] + (np.log(mid) - np.log(p[10])) / (np.log(p[11]) - np.log(p[10])) * (t[11] - t[10]))
    assert thermo.interp_logp(p, t, mid) == pytest.approx(expected)
    assert thermo.interp_logp(p[::-1], t[::-1], mid) == pytest.approx(expected)


def test_state_at_pressure_out_of_range_raises(sounding_48839) -> None:
    with pytest.raises(ValueError, match="超出资料范围"):
        thermo.state_at_pressure(sounding_48839, 2000.0)
    with pytest.raises(ValueError):
        thermo.state_at_pressure(sounding_48839, 1.0)


def test_height_pressure_roundtrip(sounding_45004) -> None:
    s = sounding_45004
    for p in (1000.0, 700.0, 500.0, 100.0, 20.0):
        assert thermo.pressure_at_height(s, thermo.height_at_pressure(s, p)) == pytest.approx(p, rel=1e-6)
    assert thermo.height_agl_to_pressure(s, 0.0) == pytest.approx(s.p_surface_hpa)
    assert thermo.pressure_to_height_agl(s, s.p_surface_hpa) == pytest.approx(66.0 - 64.8)
    assert thermo.has_level(s, 850.0, 500.0)
    assert not thermo.has_level(s, 5.0)


def test_potential_temperature_constant_on_dry_adiabat() -> None:
    p = np.linspace(1000.0, 500.0, 50)
    t_k = 293.15 * (p / 1000.0) ** 0.285714
    t_c = t_k - 273.15
    s = make_sounding(list(p), list(t_c), list(t_c - 30.0))
    theta = thermo.potential_temperature(s)
    assert np.allclose(theta, 293.15, atol=0.05)


def test_wet_bulb_equals_temperature_when_saturated() -> None:
    p = np.linspace(1000.0, 600.0, 20)
    t = 15.0 - 6.5 * (1000.0 - p) / 100.0
    s = make_sounding(list(p), list(t), list(t))
    assert np.allclose(thermo.wet_bulb_temperature(s), t, atol=0.05)


def test_virtual_temperature_dry_equals_temperature_and_moist_larger() -> None:
    p = np.linspace(1000.0, 800.0, 10)
    t = np.full(p.shape, 10.0)
    dry = make_sounding(list(p), list(t), list(t - 60.0))
    moist = make_sounding(list(p), list(t), list(t))
    assert np.allclose(thermo.virtual_temperature(dry), t + 273.15, atol=0.05)
    assert np.all(thermo.virtual_temperature(moist) > thermo.virtual_temperature(dry) + 0.5)


def test_wet_bulb_nan_where_dewpoint_missing(sounding_48839) -> None:
    from dataclasses import replace

    td = sounding_48839.dewpoint_c.copy()
    td[[3, 4]] = np.nan
    s = replace(sounding_48839, dewpoint_c=td)
    tw = thermo.wet_bulb_temperature(s)
    assert np.isnan(tw[[3, 4]]).all() and np.isfinite(tw[[2, 5]]).all()


def test_parcel_profile_starts_at_parcel_temperature(sounding_48839) -> None:
    s = sounding_48839
    profile = thermo.parcel_profile(s, s.pressure_hpa[0], s.temperature_c[0], s.dewpoint_c[0])
    assert profile[0] == pytest.approx(s.temperature_c[0] + 273.15)
    assert np.all(np.diff(profile) < 0)


def test_lcl_matches_bolton_closed_form() -> None:
    p_lcl, t_lcl = thermo.lcl(1021.0, 23.4, 22.3)
    assert p_lcl == pytest.approx(1004.6, abs=0.1) and t_lcl == pytest.approx(22.03, abs=0.02)
