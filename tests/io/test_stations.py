"""io.stations：IGRAv2 站表解析、查找与地面基准（01 第 4–5 节）。"""

from __future__ import annotations

import numpy as np
import pytest

from aircloumn_analyze.core import model
from aircloumn_analyze.io.stations import StationInfo, lookup_station, parse_station_list, resolve_ground


def _line(igra_id: str, lat: str, lon: str, elev: str, name: str, fst: str = "2012", lst: str = "2026", nobs: str = "4689") -> str:
    return f"{igra_id:<11} {lat:>8} {lon:>9} {elev:>6}    {name:<30} {fst:<4} {lst:<4} {nobs:>6}"


MINI_LIST = "\n".join(
    [
        _line("VMM00048839", "20.1294", "107.7226", "7.0", "BACH LONG VI (RADIOSONDE)"),
        _line("HKM00045004", "22.3119", "114.1728", "64.8", "KOWLOON (45004-0)", "1949", "2026", "89067"),
        _line("AFM00040911", "36.7000", "67.2000", "-999.9", "MAZAR-I-SHARIF", "2010", "2014", "2179"),
        _line("VVM00012345", "-98.8888", "-998.8888", "-998.8", "MOBILE SHIP"),
        _line("USX00048839", "10.0000", "10.0000", "10.0", "X NETWORK SAME DIGITS"),
        " " * 72 + "1946 2025  70410",
        "",
    ]
)


def test_mini_list_applies_all_rules() -> None:
    table = parse_station_list(MINI_LIST)
    assert sorted(table) == ["45004", "48839"]
    assert table["45004"].elev_m == 64.8 and table["45004"].first_year == 1949 and table["45004"].n_obs == 89067
    assert table["45004"].igra_id == "HKM00045004" and table["45004"].name == "KOWLOON (45004-0)"
    assert table["48839"].lat == 20.1294 and table["48839"].lon == 107.7226


def test_lookup_targets_in_real_list(stations_text) -> None:
    table = parse_station_list(stations_text)
    assert table["45004"] == StationInfo("45004", "HKM00045004", "KOWLOON (45004-0)", 22.3119, 114.1728, 64.8, 1949, 2026, 89067)
    assert table["48839"].elev_m == 7.0 and table["48839"].name == "BACH LONG VI (RADIOSONDE)"
    assert all(info.igra_id[2] == "M" for info in table.values())
    assert "40911" not in table


def test_blank_row_and_non_ascii_names(stations_text) -> None:
    table = parse_station_list(stations_text)
    assert "13275" in table and "KOŠUTNJAK" in table["13275"].name
    assert "13388" in table and table["13388"].name == "NIŠ"
    assert len(stations_text.splitlines()) == 2932


def test_lookup_misses(stations_text, tmp_path) -> None:
    path = tmp_path / "list.txt"
    path.write_text(MINI_LIST, encoding="utf-8")
    assert lookup_station(None, path) is None
    assert lookup_station("00000", path) is None
    assert lookup_station("12", path) is None
    assert lookup_station("abcde", path) is None
    assert lookup_station("12345", path) is None
    assert lookup_station(" 45004 ", path) is not None


def test_resolve_ground_priority() -> None:
    station = StationInfo("48839", "VMM00048839", "BACH LONG VI", 20.1294, 107.7226, 7.0, 2012, 2026, 4689)
    override = resolve_ground(elev_override_m=12.5, station=station, profile_lowest_m=56.0)
    assert override == model.GroundDatum(12.5, "override", None)
    igra = resolve_ground(station=station, profile_lowest_m=56.0)
    assert igra.source == "igra_v2" and igra.elev_m == 7.0 and igra.note is not None and "49" in igra.note
    kowloon = StationInfo("45004", "HKM00045004", "KOWLOON", 22.3119, 114.1728, 64.8, 1949, 2026, 89067)
    assert resolve_ground(station=kowloon, profile_lowest_m=66.0).note is None
    lowest = resolve_ground(profile_lowest_m=56.0)
    assert lowest.source == "profile_lowest" and lowest.elev_m == 56.0 and lowest.note is not None
    with pytest.raises(model.DataValidationError):
        resolve_ground()


def test_lookup_returns_frozen_dataclass(stations_path) -> None:
    info = lookup_station("45004", stations_path)
    assert isinstance(info, StationInfo)
    with pytest.raises(AttributeError):
        info.elev_m = 1.0  # type: ignore[misc]
    assert np.isfinite(info.elev_m)
