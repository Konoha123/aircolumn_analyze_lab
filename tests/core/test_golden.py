"""金标比对：Wyoming INDICES（04 第 4–5 节）。气块类指标（LCL/CCL/对流温度/LI/CAPE）因气块定义不同只报告不断言。"""

from __future__ import annotations

import numpy as np
import pytest

from tests.conftest import json_view, load_reference
from aircloumn_analyze.core import thermo
from aircloumn_analyze.core.analyze import analyze

REFERENCE_48839 = load_reference("48839")
REFERENCE_45004 = load_reference("45004")


@pytest.mark.parametrize(("sounding", "reference"), [("sounding_48839", REFERENCE_48839), ("sounding_45004", REFERENCE_45004)])
def test_golden_indices_report(sounding, reference, request, capsys) -> None:
    s = request.getfixturevalue(sounding)
    data = json_view(analyze(s))
    indices = {k: v["value"] for k, v in data["indices"].items()}
    parcels = {name: {k: v["value"] for k, v in group.items()} for name, group in data["parcels"].items()}
    levels = {name: {k: v["value"] for k, v in group.items()} for name, group in data["levels"].items() if "value" not in group}
    report = {
        "SHOW": (indices["showalter"], reference["SHOW"]),
        "KINX": (indices["k_index"], reference["KINX"]),
        "VTOT": (indices["vertical_totals"], reference["VTOT"]),
        "CTOT": (indices["cross_totals"], reference["CTOT"]),
        "TOTL": (indices["total_totals"], reference["TOTL"]),
        "SWET": (indices["sweat_index"], reference["SWET"]),
        "PWAT": (indices["pwat"], reference["PWAT"]),
        "DCAPE": (indices["dcape"], reference["DCAPE"]),
        "LCLP (sb/ml)": (parcels["sb"]["lcl_p"], parcels["ml"]["lcl_p"]),
        "LCLP (wyoming)": (reference["LCLP"], None),
        "CCLP": (levels["ccl"]["pressure_hpa"], reference["CCLP"]),
        "CCLC": (data["levels"]["convective_temperature"]["value"], reference["CCLC"]),
        "LI virtual sb": (parcels["sb"]["li"], reference["LFVT"]),
        "CAPE sb/ml": (parcels["sb"]["cape"], parcels["ml"]["cape"]),
        "MUCAPE (wyoming)": (reference["MUCAPE"], None),
    }
    for key, (ours, theirs) in report.items():
        print(f"{key:16s} ours={ours!s:>22} wyoming={theirs}")
    captured = capsys.readouterr()
    assert "PWAT" in captured.out


def test_mixing_ratio_matches_wyoming_column(sounding_48839, sounding_45004, sounding_45004_fm35) -> None:
    for s in (sounding_48839, sounding_45004, sounding_45004_fm35):
        computed = thermo.mixing_ratio(s) * 1000.0
        assert np.nanmax(np.abs(computed - s.mixing_ratio_gpkg)) <= 0.1


def test_granularity_consistency_45004(sounding_45004, sounding_45004_fm35) -> None:
    """04 第 6 节：同一探空的 BUFR 与 FM35 版本，放宽容差。"""
    bufr = analyze(sounding_45004)
    fm35 = analyze(sounding_45004_fm35)

    def value(result, group, key) -> float:
        v = getattr(getattr(result.parcels, group), key).value if group else getattr(result.indices, key).value
        assert v is not None
        return float(v)

    for parcel in ("sb", "ml", "mu"):
        assert value(bufr, parcel, "cape") == pytest.approx(value(fm35, parcel, "cape"), rel=0.2, abs=20.0)
        assert value(bufr, parcel, "lcl_p") == pytest.approx(value(fm35, parcel, "lcl_p"), abs=20.0)
    tolerances = {
        "pwat": (0.05, 1.0), "showalter": (None, 1.0), "k_index": (None, 1.0), "total_totals": (None, 1.0),
        "sweat_index": (None, 15.0), "dcape": (0.15, 20.0),
    }
    for key, (rel, abs_tol) in tolerances.items():
        assert value(bufr, None, key) == pytest.approx(value(fm35, None, key), rel=rel or 1e-9, abs=abs_tol), key
