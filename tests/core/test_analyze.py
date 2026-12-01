"""core.analyze / core.result：AnalysisResult 结构与状态（03 第 5 节；04 第 7 节）。"""

from __future__ import annotations

import json
from dataclasses import replace

import numpy as np
import pytest

from tests.conftest import truncate_sounding
from aircloumn_analyze.core.analyze import analyze
from aircloumn_analyze.core.options import AnalysisOptions
from aircloumn_analyze.core.result import FIGURE_IDS, SCHEMA_VERSION

STATUSES = {"ok", "unavailable", "not_applicable"}


def _iter_values(node, path="$"):
    if isinstance(node, dict):
        if set(node) == {"value", "unit", "status"}:
            yield path, node
        else:
            for key, child in node.items():
                yield from _iter_values(child, f"{path}.{key}")


def test_to_dict_structure(sounding_48839) -> None:
    data = analyze(sounding_48839).to_dict()
    assert data["schema_version"] == SCHEMA_VERSION
    assert list(data) == [
        "schema_version", "source", "ground", "profile_stats", "levels", "parcels", "indices", "wind", "figures", "options", "warnings",
    ]
    assert data["source"]["kind"] == "upload" and data["source"]["station_id"] == "48839"
    assert data["source"]["launch_time_utc"] == "2026-11-29T23:46:00Z"
    assert data["source"]["nominal_time_utc"] == "2026-11-30T00:00:00Z"
    assert data["ground"] == {"elev_m": 7.0, "source": "igra_v2", "note": data["ground"]["note"]}
    assert data["ground"]["note"] is not None
    assert data["profile_stats"] == {
        "n_levels": 113, "p_surface_hpa": 1021.0, "p_top_hpa": 6.7, "z_top_m_msl": 33505.0, "granularity": "coarse",
    }
    assert list(data["parcels"]) == ["sb", "ml", "mu"]
    assert data["parcels"]["sb"]["cape"] == {"value": pytest.approx(235.3, abs=1.0), "unit": "J/kg", "status": "ok"}
    assert data["parcels"]["sb"]["cin"]["value"] <= 0.0
    assert data["figures"] == list(FIGURE_IDS)
    assert data["wind"] == {}
    assert data["options"]["virtual_correction"] is True
    assert [w["code"] for w in data["warnings"]] == ["wind_missing"]
    for path, value in _iter_values(data):
        assert value["status"] in STATUSES, path
        assert isinstance(value["unit"], str), path
        if value["status"] == "ok":
            assert isinstance(value["value"], float) and np.isfinite(value["value"]), path
        else:
            assert value["value"] is None, path


def test_level_groups(sounding_48839) -> None:
    levels = analyze(sounding_48839).to_dict()["levels"]
    assert set(levels) == {
        "surface", "lcl", "lfc", "el", "ccl", "convective_temperature",
        "hgt_0c", "hgt_m10c", "hgt_m20c", "wbz", "hail_zone", "warm_nose",
    }
    assert levels["warm_nose"]["present"]["value"] == 1.0
    assert levels["hail_zone"]["depth_m"]["value"] == pytest.approx(3396.6, abs=1.0)
    assert levels["hgt_m20c"]["height_m_agl"]["value"] > levels["hgt_m10c"]["height_m_agl"]["value"]
    assert levels["lfc"]["pressure_hpa"]["status"] == "ok" and levels["el"]["pressure_hpa"]["status"] == "ok"


def test_deterministic_and_json_roundtrip(sounding_45004) -> None:
    first = analyze(sounding_45004)
    second = analyze(sounding_45004)
    assert first.to_dict() == second.to_dict()
    assert json.loads(first.to_json()) == first.to_dict()


def test_no_lfc_statuses(sounding_45004) -> None:
    parcels = analyze(sounding_45004).to_dict()["parcels"]
    for name in ("sb", "ml", "mu"):
        assert parcels[name]["lfc_p"]["status"] == "not_applicable"
        assert parcels[name]["el_p"]["status"] == "not_applicable"
        assert parcels[name]["lfc_p"]["value"] is None
        assert parcels[name]["cape"]["value"] == 0.0
        assert parcels[name]["cin"]["value"] < 0.0


def test_shallow_profile_statuses(sounding_48839) -> None:
    data = analyze(truncate_sounding(sounding_48839, 550.0)).to_dict()
    assert data["indices"]["showalter"]["status"] == "unavailable"
    assert data["indices"]["k_index"]["status"] == "unavailable"
    assert data["indices"]["dcape"]["status"] == "unavailable"
    assert data["indices"]["pwat"]["status"] == "ok"
    assert data["parcels"]["sb"]["li"]["status"] == "unavailable"
    assert data["levels"]["hgt_m20c"]["pressure_hpa"]["status"] == "not_applicable"
    assert data["levels"]["hgt_0c"]["pressure_hpa"]["status"] == "ok"


def test_dewpoint_missing_statuses(sounding_48839) -> None:
    s = replace(sounding_48839, dewpoint_c=np.full_like(sounding_48839.dewpoint_c, np.nan))
    data = analyze(s).to_dict()
    assert data["indices"]["pwat"]["status"] == "unavailable"
    assert data["indices"]["dcape"]["status"] == "unavailable"
    assert data["indices"]["vertical_totals"]["status"] == "ok"
    assert data["parcels"]["sb"]["lcl_p"]["status"] == "unavailable"
    assert data["parcels"]["sb"]["theta_e"]["status"] == "unavailable"
    assert data["levels"]["ccl"]["pressure_hpa"]["status"] == "unavailable"


def test_el_above_top_warning_in_result() -> None:
    from tests.conftest import make_sounding

    s = make_sounding(
        [1000.0, 900.0, 800.0, 700.0, 600.0, 500.0],
        [30.0, 20.0, 10.0, 0.0, -10.0, -20.0],
        [25.0, 15.0, 5.0, -5.0, -15.0, -25.0],
        height_m=[0.0, 1000.0, 2000.0, 3000.0, 4000.0, 5000.0],
    )
    data = analyze(s).to_dict()
    assert "el_above_top" in [w["code"] for w in data["warnings"]]
    assert data["parcels"]["sb"]["el_p"]["value"] == 500.0
    assert data["source"]["station_id"] is None and data["ground"]["source"] == "profile_lowest"


def test_options_validation_and_effect(sounding_48839) -> None:
    with pytest.raises(ValueError):
        AnalysisOptions(storm_motion="user")
    with pytest.raises(ValueError):
        AnalysisOptions(storm_motion="bogus")
    plain = analyze(sounding_48839, AnalysisOptions(virtual_correction=False)).to_dict()
    assert plain["options"]["virtual_correction"] is False
    assert plain["parcels"]["sb"]["cape"]["value"] == pytest.approx(398.8, abs=2.0)
    to400 = analyze(sounding_48839, AnalysisOptions(pwat_top_hpa=400.0)).to_dict()
    assert to400["indices"]["pwat"]["value"] < plain["indices"]["pwat"]["value"]
