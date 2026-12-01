"""core.wind：平均风、剪切、Bunkers/Corfidi、SRH、有效入流层、EBWD、SRW、临界角（02 第 3.5 节）。"""

from __future__ import annotations

from dataclasses import replace
import math

import numpy as np
import pytest
from metpy.units import units
import metpy.calc as mpcalc

from tests.conftest import make_sounding, truncate_sounding
from aircloumn_analyze.core import thermo, wind
from aircloumn_analyze.core.model import Sounding
from aircloumn_analyze.core.options import AnalysisOptions

OPTIONS = AnalysisOptions()
V = wind.Vector


def _profile(z_km: list[float], u: list[float], v: list[float]) -> Sounding:
    """p = 1000 − 100·z_km：气压随高度线性，便于手算。"""
    p = [1000.0 - 100.0 * k for k in z_km]
    t = [20.0 - 6.5 * k for k in z_km]
    td = [x - 5.0 for x in t]
    speed = [math.hypot(a, b) for a, b in zip(u, v, strict=True)]
    wdir = [math.degrees(math.atan2(-a, -b)) % 360.0 for a, b in zip(u, v, strict=True)]
    return make_sounding(p, t, td, height_m=[k * 1000.0 for k in z_km], wind_speed=speed, wind_dir=wdir)


def test_wind_at_height() -> None:
    s = _profile([0, 1, 2, 3, 4, 5, 6], [0, 2, 4, 6, 8, 10, 12], [0] * 7)
    assert _tuple(wind.wind_at_height(s, 0.0)) == pytest.approx((0.0, 0.0), abs=1e-9)
    assert _tuple(wind.wind_at_height(s, -5.0)) == pytest.approx((0.0, 0.0), abs=1e-9)
    assert _tuple(wind.wind_at_height(s, 2500.0)) == pytest.approx((5.0, 0.0))
    assert _tuple(wind.wind_at_height(s, 6000.0)) == pytest.approx((12.0, 0.0))
    assert wind.wind_at_height(s, 6001.0) is None
    assert V(0.0, -2.0).direction == 0.0 and V(-2.0, 0.0).direction == 90.0
    assert V(0.0, 2.0).direction == 180.0 and V(2.0, 0.0).direction == 270.0


def _tuple(vector: wind.Vector | None) -> tuple[float, float]:
    assert vector is not None
    return vector.u, vector.v


def test_mean_wind_npw_and_pw() -> None:
    z = [k / 10 for k in range(61)]
    s = _profile(z, [2.0 * k for k in z], [0.0] * 61)
    npw = wind.mean_wind(s, 0.0, 6000.0, "npw")
    pw = wind.mean_wind(s, 0.0, 6000.0, "pw")
    assert npw is not None and pw is not None
    assert npw.u == pytest.approx(6.0) and npw.v == pytest.approx(0.0)
    p = np.linspace(1000.0, 400.0, 20001)
    u = 12.0 * (1000.0 - p) / 600.0
    assert pw.u == pytest.approx(np.trapezoid(u * p, p) / np.trapezoid(p, p), abs=1e-3)
    assert pw.u < npw.u
    assert wind.mean_wind(s, 0.0, 7000.0) is None
    assert wind.mean_wind_pressure(s, 1000.0, 300.0) is None
    assert wind.mean_wind_pressure(s, 1000.0, 400.0) is not None


def test_bulk_shear_close_to_metpy(sounding_48839, sounding_45004) -> None:
    """与 MetPy 对齐层次基准（MetPy 以最低层为深度起点）后，差异应来自 6 km 处风分量的插值方式。"""
    for s in (sounding_48839, sounding_45004):
        ours = wind.bulk_shear(s, 0.0, 6000.0)
        assert ours is not None
        relative_height = (s.height_agl_m - s.height_agl_m[0]) * units("m")
        u, v = mpcalc.bulk_shear(thermo.pressure(s), s.u * units("m/s"), s.v * units("m/s"), height=relative_height, depth=(6000.0 - s.height_agl_m[0]) * units("m"))
        assert ours.u == pytest.approx(float(np.asarray(u.to("m/s").m).ravel()[0]), abs=0.3)
        assert ours.v == pytest.approx(float(np.asarray(v.to("m/s").m).ravel()[0]), abs=0.3)
        assert ours.magnitude == pytest.approx(math.hypot(ours.u, ours.v))


def test_bunkers_geometry() -> None:
    s = _profile([0, 1, 2, 3, 4, 5, 6], [0, 2, 4, 6, 8, 10, 12], [10, 8, 6, 4, 2, 0, -2])
    result = wind.bunkers_storm_motion(s, 7.5)
    assert result is not None
    mean, rm, lm = result.mean_0_6km, result.rm, result.lm
    assert (mean.u, mean.v) == pytest.approx((6.0, 4.0))
    assert (rm.u + lm.u, rm.v + lm.v) == pytest.approx((2 * mean.u, 2 * mean.v))
    assert math.hypot(rm.u - mean.u, rm.v - mean.v) == pytest.approx(7.5)
    shear = wind.bulk_shear(s, 0.0, 6000.0)
    assert shear is not None
    offset = (rm.u - mean.u, rm.v - mean.v)
    cross = shear.u * offset[1] - shear.v * offset[0]
    assert cross < 0
    stronger = wind.bunkers_storm_motion(s, 5.0)
    assert stronger is not None and stronger.rm.magnitude != rm.magnitude
    calm = _profile([0, 1, 2, 3, 4, 5, 6], [3.0] * 7, [0.0] * 7)
    assert wind.bunkers_storm_motion(calm) is None


def test_corfidi_vectors() -> None:
    s = _profile([0, 0.5, 0.6, 2, 4, 6, 8], [0, 0, 10, 10, 10, 10, 10], [-5, -5, 0, 0, 0, 0, 0])
    assert wind.corfidi_vectors(s, 0.5, 150.0) is None
    result = wind.corfidi_vectors(s, 0.5, 400.0)
    assert result is not None
    up, down = result
    low = wind.mean_wind(s, 0.0, 500.0, "npw")
    cloud = wind.mean_wind_pressure(s, 850.0, 400.0)
    assert low is not None and cloud is not None
    assert (up.u, up.v) == pytest.approx((cloud.u - low.u, cloud.v - low.v))
    assert (down.u, down.v) == pytest.approx((cloud.u + up.u, cloud.v + up.v))
    assert cloud.u == pytest.approx(10.0) and low.u == pytest.approx(0.0)
    elevated = _profile([1.6, 2, 4, 6], [0, 10, 10, 10], [-5, 0, 0, 0])
    from_surface = wind.corfidi_vectors(elevated, 0.5, 400.0)
    assert from_surface is not None
    low_e = wind.mean_wind(elevated, 0.0, 500.0, "npw")
    cloud_e = wind.mean_wind_pressure(elevated, 840.0, 400.0)
    assert low_e is not None and cloud_e is not None
    assert (from_surface[0].u, from_surface[0].v) == pytest.approx((cloud_e.u - low_e.u, cloud_e.v - low_e.v))


@pytest.mark.parametrize(
    ("u", "v", "motion", "expected"),
    [
        ([0, -10, -10], [-10, 0, 0], (0.0, 0.0), (100.0, 100.0, 0.0)),
        ([0, -10, -10], [-10, 0, 0], (-5.0, 0.0), (50.0, 50.0, 0.0)),
        ([0, -10, -10], [-10, 0, -10], (0.0, 0.0), (0.0, 100.0, -100.0)),
    ],
)
def test_storm_relative_helicity_by_hand(u, v, motion, expected) -> None:
    s = _profile([0, 1, 2], u, v)
    assert wind.storm_relative_helicity(s, 0.0, 2000.0, V(*motion)) == pytest.approx(expected)


def test_srh_invariant_under_uniform_translation() -> None:
    s = _profile([0, 1, 2], [0, -10, -10], [-10, 0, -5])
    base = wind.storm_relative_helicity(s, 0.0, 2000.0, V(1.0, 2.0))
    shifted = replace(s, u=s.u + 4.0, v=s.v - 3.0)
    assert wind.storm_relative_helicity(shifted, 0.0, 2000.0, V(5.0, -1.0)) == pytest.approx(base)
    assert wind.storm_relative_helicity(s, 0.0, 2500.0, V(0.0, 0.0)) is None
    broken = replace(s, u=np.array([0.0, np.nan, -10.0]), v=s.v)
    assert wind.storm_relative_helicity(broken, 0.0, 2000.0, V(0.0, 0.0)) is None


def test_effective_inflow_layer(sounding_48839, sounding_45004) -> None:
    eil = wind.effective_inflow_layer(sounding_48839, OPTIONS, [])
    assert eil is not None
    assert (eil.bottom_pressure_hpa, eil.top_pressure_hpa) == pytest.approx((1021.0, 1000.0))
    assert eil.bottom_height_m_agl == pytest.approx(49.0) and eil.top_height_m_agl == pytest.approx(180.0)
    assert wind.effective_inflow_layer(sounding_45004, OPTIONS, []) is None
    relaxed = wind.effective_inflow_layer(sounding_45004, AnalysisOptions(eil_cape_threshold=0.0, eil_cin_threshold=-1e9), [])
    assert relaxed is not None and relaxed.bottom_pressure_hpa == 1016.0 and relaxed.top_pressure_hpa < 1016.0


def test_effective_bulk_shear_uses_midpoint(sounding_48839, sounding_45004) -> None:
    from aircloumn_analyze.core import parcels

    s = sounding_48839
    eil = wind.effective_inflow_layer(s, OPTIONS, [])
    mu = parcels.lift_parcel(s, parcels.most_unstable_parcel(s, 300.0), OPTIONS, [])
    assert eil is not None and mu is not None and mu.el_z_agl is not None
    result = wind.effective_bulk_shear(s, eil, mu.el_z_agl)
    assert result is not None
    midpoint = eil.bottom_height_m_agl + 0.5 * (mu.el_z_agl - eil.bottom_height_m_agl)
    assert midpoint == pytest.approx(4572.9, abs=1.0)
    assert result.magnitude == pytest.approx(16.3, abs=0.1)
    assert wind.effective_bulk_shear(s, None, mu.el_z_agl) is None
    assert wind.effective_bulk_shear(s, eil, None) is None
    assert wind.effective_bulk_shear(sounding_45004, wind.effective_inflow_layer(sounding_45004, OPTIONS, []), None) is None


def test_critical_angle_geometry() -> None:
    s = _profile([0, 0.5, 1, 2], [0, 10, 10, 10], [0, 0, 0, 0])
    assert wind.critical_angle(s, V(0.0, 10.0)) == pytest.approx(90.0)
    assert wind.critical_angle(s, V(20.0, 0.0)) == pytest.approx(0.0, abs=1e-6)
    assert wind.critical_angle(s, V(-10.0, 0.0)) == pytest.approx(180.0)
    assert wind.critical_angle(s, V(0.0, 0.0)) is None
    calm = _profile([0, 0.5, 1, 2], [5.0] * 4, [0.0] * 4)
    assert wind.critical_angle(calm, V(0.0, 0.0)) is None


def test_resolve_storm_motion(sounding_48839) -> None:
    s = sounding_48839
    rm = wind.resolve_storm_motion(s, AnalysisOptions())
    lm = wind.resolve_storm_motion(s, AnalysisOptions(storm_motion="bunkers_lm"))
    up = wind.resolve_storm_motion(s, AnalysisOptions(storm_motion="corfidi_up"))
    user = wind.resolve_storm_motion(s, AnalysisOptions(storm_motion="user", storm_motion_u=1.0, storm_motion_v=-2.0))
    assert rm is not None and lm is not None and up is not None and user == V(1.0, -2.0)
    assert (rm.u, rm.v) != (lm.u, lm.v) and rm.magnitude == pytest.approx(4.2, abs=0.1)
    srh_user = wind.storm_relative_helicity(s, 0.0, 1000.0, V(0.0, 0.0))
    assert srh_user == wind.storm_relative_helicity(s, 0.0, 1000.0, need_vector(wind.resolve_storm_motion(s, AnalysisOptions(storm_motion="user", storm_motion_u=0.0, storm_motion_v=0.0))))


def need_vector(vector: wind.Vector | None) -> wind.Vector:
    assert vector is not None
    return vector


def test_layers_above_top_are_unavailable(sounding_48839) -> None:
    shallow = truncate_sounding(sounding_48839, 400.0)
    assert wind.bulk_shear(shallow, 0.0, 6000.0) is not None
    assert wind.bulk_shear(shallow, 0.0, 8000.0) is None
    assert wind.corfidi_vectors(shallow, 1.5, 300.0) is None
    assert wind.bunkers_storm_motion(shallow) is not None
    assert wind.mean_wind(shallow, 0.0, 8000.0) is None
