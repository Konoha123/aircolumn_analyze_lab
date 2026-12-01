"""io.stations：IGRAv2 站表解析、查找、Wyoming 快照与地面基准（01 第 4–5 节；DEC-42/43/48）。"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from aircloumn_analyze.core import model
from aircloumn_analyze.io.stations import (
    DEFAULT_WYOMING_SNAPSHOT,
    StationEntry,
    StationInfo,
    load_wyoming_snapshot,
    lookup_station,
    lookup_wyoming_station,
    parse_station_entries,
    parse_station_list,
    parse_wyoming_snapshot,
    resolve_ground,
)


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

SNAPSHOT_JSON = json.dumps(
    {
        "datetime": "2026-12-01 00:00:00",
        "read": 0,
        "stations": [
            {"stationid": "93417", "name": "Paraparaumu Aerodrome, New Zealand", "lat": -40.90372, "lon": 174.98443, "src": "BUFR"},
            {"stationid": "93417", "name": "Paraparaumu Aerodrome, New Zealand", "lat": -41.72925, "lon": 175.54705, "src": "BUFR"},
            {"stationid": "9ZT9", "name": "Ship 9Z", "lat": -63.2, "lon": -28.2, "src": "FM36"},
        ],
    }
).encode("utf-8")


def test_mini_list_applies_all_rules() -> None:
    table = parse_station_list(MINI_LIST)
    assert sorted(table) == ["40911", "45004", "48839"]
    assert table["45004"].elev_m == 64.8 and table["45004"].first_year == 1949 and table["45004"].n_obs == 89067
    assert table["45004"].igra_id == "HKM00045004" and table["45004"].name == "KOWLOON (45004-0)"
    assert table["48839"].lat == 20.1294 and table["48839"].lon == 107.7226
    assert table["40911"].elev_m is None and table["40911"].name == "MAZAR-I-SHARIF" and table["40911"].lat == 36.7
    assert "12345" not in table


def test_lookup_targets_in_real_list(stations_text) -> None:
    table = parse_station_list(stations_text)
    assert table["45004"] == StationInfo("45004", "HKM00045004", "KOWLOON (45004-0)", 22.3119, 114.1728, 64.8, 1949, 2026, 89067)
    assert table["48839"].elev_m == 7.0 and table["48839"].name == "BACH LONG VI (RADIOSONDE)"
    assert table["40911"].elev_m is None and table["40911"].lon == 67.2
    assert table["56187"] == StationInfo("56187", "CHM00056187", "WENJIANG (56187-0)", 30.75, 103.8667, None, 2004, 2026, 15782)
    assert all(info.igra_id[2] == "M" for info in table.values())
    assert all(info.elev_m is None or info.elev_m > -900 for info in table.values())
    assert sum(1 for info in table.values() if info.elev_m is None) == 128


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
    assert lookup_station("40911", path) is not None


def test_station_table_missing_or_unreadable_is_tolerated(tmp_path, caplog) -> None:
    missing = tmp_path / "nope.txt"
    with caplog.at_level("WARNING"):
        assert lookup_station("45004", missing) is None
    assert "IGRAv2 站表不可读" in caplog.text
    with pytest.raises(model.DataValidationError):
        resolve_ground(profile_lowest_m=None, station=lookup_station("45004", missing))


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


def test_resolve_ground_falls_through_when_elevation_missing() -> None:
    wenjiang = StationInfo("56187", "CHM00056187", "WENJIANG (56187-0)", 30.75, 103.8667, None, 2004, 2026, 15782)
    ground = resolve_ground(station=wenjiang, profile_lowest_m=540.0)
    assert ground == model.GroundDatum(540.0, "profile_lowest", "未找到台站海拔，以文件最低层位势高度作为地面基准")
    assert resolve_ground(elev_override_m=545.0, station=wenjiang, profile_lowest_m=540.0).source == "override"
    with pytest.raises(model.DataValidationError):
        resolve_ground(station=wenjiang)


def test_lookup_returns_frozen_dataclass(stations_path) -> None:
    info = lookup_station("45004", stations_path)
    assert isinstance(info, StationInfo) and info.elev_m is not None
    with pytest.raises(AttributeError):
        info.elev_m = 1.0  # type: ignore[misc]
    assert np.isfinite(info.elev_m)


def test_wyoming_snapshot_parse_and_lookup(tmp_path) -> None:
    path = tmp_path / "snapshot.json"
    path.write_bytes(SNAPSHOT_JSON)
    assert parse_wyoming_snapshot(SNAPSHOT_JSON) == parse_wyoming_snapshot(SNAPSHOT_JSON)
    snapshot = parse_wyoming_snapshot(SNAPSHOT_JSON)
    assert snapshot.datetime == "2026-12-01 00:00:00" and len(snapshot.stations) == 3
    assert len(snapshot.by_id()) == 2 and snapshot.by_id()["93417"].lat == -40.90372
    assert parse_station_entries(SNAPSHOT_JSON) == list(snapshot.stations)
    assert lookup_wyoming_station("93417", path) == StationEntry("93417", "Paraparaumu Aerodrome, New Zealand", -40.90372, 174.98443, "BUFR")
    assert lookup_wyoming_station(" 9ZT9 ", path) == StationEntry("9ZT9", "Ship 9Z", -63.2, -28.2, "FM36")
    assert lookup_wyoming_station("00000", path) is None
    assert lookup_wyoming_station(None, path) is None
    assert load_wyoming_snapshot(path) == snapshot


def test_wyoming_snapshot_bad_or_missing_is_tolerated(tmp_path, caplog) -> None:
    for bad in (b"not json", b'{"stations": [{"stationid": "1"}]}', b'{"stations": "x"}', b"[1, 2]"):
        with pytest.raises(ValueError):
            parse_station_entries(bad)
    with caplog.at_level("WARNING"):
        assert lookup_wyoming_station("93417", tmp_path / "nope.json") is None
        broken = tmp_path / "broken.json"
        broken.write_bytes(b"not json")
        assert load_wyoming_snapshot(broken) is None
    assert caplog.text.count("Wyoming 站点快照不可用") == 2


def test_vendored_wyoming_snapshot() -> None:
    snapshot = load_wyoming_snapshot()
    assert snapshot is not None and snapshot.datetime == "2026-12-01 00:00:00"
    assert len(snapshot.stations) == 587 and len(snapshot.by_id()) == 585
    assert lookup_wyoming_station("56187") == StationEntry("56187", "Wenjiang, China", 30.75, 103.87, "BUFR")
    assert lookup_wyoming_station("93417") == StationEntry("93417", "Paraparaumu Aerodrome, New Zealand", -40.90372, 174.98443, "BUFR")
    assert lookup_wyoming_station("48839") == StationEntry("48839", "Bach Longvi, Vietnam", 20.13, 107.72, "FM35")
    assert Path(DEFAULT_WYOMING_SNAPSHOT).name == "wyoming-stations.json"
