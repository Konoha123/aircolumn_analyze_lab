"""core.parcels：气块、LCL/LFC/EL、CAPE/CIN、LI（02 第 3.3 节）。"""

from __future__ import annotations

import numpy as np
import pytest
import metpy.calc as mpcalc

from tests.conftest import make_sounding, truncate_sounding
from aircloumn_analyze.core import parcels, thermo
from aircloumn_analyze.core.model import Sounding, Warning
from aircloumn_analyze.core.options import AnalysisOptions

OPTIONS = AnalysisOptions()


def lift(s: Sounding, parcel: parcels.Parcel | None, options: AnalysisOptions = OPTIONS, warnings: list[Warning] | None = None) -> parcels.ParcelResult:
    result = parcels.lift_parcel(s, parcel, options, warnings if warnings is not None else [])
    assert result is not None
    return result


def lift_none(s: Sounding, parcel: parcels.Parcel | None, options: AnalysisOptions = OPTIONS, warnings: list[Warning] | None = None) -> parcels.ParcelResult | None:
    return parcels.lift_parcel(s, parcel, options, warnings if warnings is not None else [])


def test_surface_parcel_lcl_matches_bolton(sounding_48839) -> None:
    result = lift(sounding_48839, parcels.surface_parcel(sounding_48839))
    assert result.parcel.pressure_hpa == 1021.0 and result.parcel.temperature_c == 23.4 and result.parcel.dewpoint_c == 22.3
    assert result.lcl_p == pytest.approx(1004.6, abs=0.1)
    assert result.lcl_z_agl == pytest.approx(158.3 - 7.0, abs=0.5)
    assert result.parcel.theta_e_k == pytest.approx(343.11, abs=0.05)


def test_sb_cape_matches_metpy_cape_cin_with_virtual_correction(sounding_48839) -> None:
    s = sounding_48839
    ours = lift(s, parcels.surface_parcel(s))
    profile = mpcalc.parcel_profile(thermo.pressure(s), thermo.temperature(s)[0], thermo.dewpoint(s)[0])
    cape, _ = mpcalc.cape_cin(thermo.pressure(s), thermo.temperature(s), thermo.dewpoint(s), profile)
    assert ours.cape == pytest.approx(float(cape.to("J/kg").m), rel=0.02)
    assert ours.cape == pytest.approx(235.3, abs=2.0)
    assert ours.lfc_p == pytest.approx(501.9, abs=0.5) and ours.el_p == pytest.approx(326.9, abs=0.5)
    assert ours.cin == pytest.approx(-10.8, abs=0.5)
    assert not ours.el_above_top


def test_virtual_correction_option_changes_result(sounding_48839) -> None:
    s = sounding_48839
    corrected = lift(s, parcels.surface_parcel(s))
    plain = lift(s, parcels.surface_parcel(s), AnalysisOptions(virtual_correction=False))
    assert plain.cape == pytest.approx(398.8, abs=2.0)
    assert plain.cape > corrected.cape
    assert plain.li != corrected.li


def test_ml_and_mu_parcels_on_48839(sounding_48839) -> None:
    s = sounding_48839
    ml = parcels.mixed_parcel(s, 100.0)
    assert ml is not None
    assert (ml.pressure_hpa, ml.temperature_c, ml.dewpoint_c) == pytest.approx((1021.0, 25.34, 20.44), abs=0.02)
    mu = parcels.most_unstable_parcel(s, 300.0)
    assert mu is not None and mu == parcels.surface_parcel(s)
    result = lift(s, ml)
    assert result.cape == pytest.approx(120.5, abs=1.0) and result.cin == pytest.approx(-0.6, abs=0.2)
    assert result.lcl_p == pytest.approx(950.0, abs=0.5)


def test_mu_parcel_selects_max_thetae() -> None:
    p = [1000.0, 950.0, 900.0, 800.0]
    t = [10.0, 12.0, 8.0, 2.0]
    td = [-10.0, 12.0, -5.0, -10.0]
    s = make_sounding(p, t, td)
    mu = parcels.most_unstable_parcel(s, 300.0)
    assert mu is not None and mu.pressure_hpa == 950.0 and mu.temperature_c == 12.0
    mu40 = parcels.most_unstable_parcel(s, 40.0)
    assert mu40 is not None and mu40.pressure_hpa == 1000.0


def test_stable_profile_has_no_lfc_and_negative_cin() -> None:
    p = [1000.0, 900.0, 800.0, 700.0, 600.0, 500.0]
    t = [10.0] * 6
    td = [-10.0] * 6
    s = make_sounding(p, t, td)
    result = lift(s, parcels.surface_parcel(s))
    assert result.lfc_p is None and result.el_p is None
    assert result.cape == 0.0
    assert result.cin < 0.0
    assert result.li is not None and result.li > 0.0


def test_cin_without_lfc_ignores_layers_above_cin_top() -> None:
    p = [1000.0, 900.0, 800.0, 700.0, 600.0, 500.0, 300.0, 200.0]
    t = [10.0, 10.0, 10.0, 10.0, 10.0, -20.0, -50.0, -60.0]
    td = [-10.0] * 8
    s = make_sounding(p, t, td)
    full = lift(s, parcels.surface_parcel(s))
    shallow = lift(s, parcels.surface_parcel(s), AnalysisOptions(cin_top_hpa=1000.0))
    assert full.cin < 0.0
    assert shallow.cin == pytest.approx(0.0, abs=1e-9)
    assert lift(s, parcels.surface_parcel(s), AnalysisOptions(cin_top_hpa=700.0)).cin > full.cin


def test_el_above_top_is_flagged() -> None:
    p = [1000.0, 900.0, 800.0, 700.0, 600.0, 500.0]
    t = [30.0, 20.0, 10.0, 0.0, -10.0, -20.0]
    td = [25.0, 15.0, 5.0, -5.0, -15.0, -25.0]
    s = make_sounding(p, t, td, height_m=[0.0, 1000.0, 2000.0, 3000.0, 4000.0, 5000.0])
    warnings: list[Warning] = []
    result = lift(s, parcels.surface_parcel(s), warnings=warnings)
    assert result.el_above_top and result.el_p == 500.0
    assert result.cape > 0.0
    assert [w.code for w in warnings] == ["el_above_top"]


def test_li_unavailable_when_profile_shallow(sounding_48839) -> None:
    shallow = truncate_sounding(sounding_48839, 600.0)
    result = lift(shallow, parcels.surface_parcel(shallow))
    assert result.li is None


def test_parcel_properties(sounding_48839, sounding_45004, sounding_45004_fm35) -> None:
    for s in (sounding_48839, sounding_45004, sounding_45004_fm35):
        for parcel in (parcels.surface_parcel(s), parcels.mixed_parcel(s, 100.0), parcels.most_unstable_parcel(s, 300.0)):
            assert parcel is not None
            r = lift(s, parcel)
            assert r.cape >= 0.0 and r.cin <= 0.0
            assert r.lcl_p <= parcel.pressure_hpa
            if r.lfc_p is not None:
                assert r.lfc_p <= r.lcl_p and r.el_p is not None and r.el_p <= r.lfc_p
            assert np.isfinite(r.parcel.theta_e_k)


def test_parcel_unavailable_when_dewpoint_missing(sounding_48839) -> None:
    from dataclasses import replace

    s = replace(sounding_48839, dewpoint_c=np.full_like(sounding_48839.dewpoint_c, np.nan))
    assert parcels.surface_parcel(s) is None
    assert parcels.mixed_parcel(s, 100.0) is None
    assert parcels.most_unstable_parcel(s, 300.0) is None
    assert lift_none(s, None) is None
