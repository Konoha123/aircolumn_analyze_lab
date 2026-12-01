"""夹具完整性：样本与站表的 sha256 必须与 01 登记值一致。"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
STATIONS_PATH = REPO_ROOT / "stations_meta" / "noaa_igra_v2" / "igra2-station-list.txt"

EXPECTED_SHA256 = {
    "docs/example_csv/2026113000-45004.csv": "41b49aa6960df594a001ca3cf7345737037538b6faf1f73675887e1faf174a63",
    "docs/example_csv/2026113000-48839.csv": "d030a100fb64611ddd9e98630e002499e71fe702e10707e1ee47d402b52ca4fa",
    "docs/example_csv/2026113000-45004-fm35.csv": "946fb0c86f2531b0f715273fbbafbbc9f290eaaf9b276fd67f79cd8ddb7214db",
    "stations_meta/noaa_igra_v2/igra2-station-list.txt": "3e84385051958397c979443a3250f2a35969907b14c3a9d336e6593f31a6b809",
    "stations_meta/noaa_igra_v2/igra2-list-format.txt": "96c0573250fd3657f245d185c89526e387a94e35241baca11082e103b6d2463c",
    "stations_meta/noaa_igra_v2/igra2-country-list.txt": "7d4a90b1eda1f7d602b201c06b4dbd9d6a424676b46d9a5f3dd31df9245ad261",
    "stations_meta/noaa_igra_v2/status.txt": "e6f96f267dc01c9a2ed9de153c95f9aa2ad47b5e6d7d3a916747e939bf1d729b",
    "stations_meta/wyoming/wyoming-stations.json": "d98a8f5056df24a3ff53a0feb133f2981565fc42159bcbe68ab7346609c9beac",
}


@pytest.mark.parametrize("relative", sorted(EXPECTED_SHA256))
def test_fixture_sha256(relative: str) -> None:
    digest = hashlib.sha256((REPO_ROOT / relative).read_bytes()).hexdigest()
    assert digest == EXPECTED_SHA256[relative]


def test_default_station_list_points_to_vendored_file() -> None:
    from aircloumn_analyze.io.stations import DEFAULT_STATION_LIST

    assert DEFAULT_STATION_LIST == STATIONS_PATH


def test_default_wyoming_snapshot_points_to_vendored_file() -> None:
    from aircloumn_analyze.io.stations import DEFAULT_WYOMING_SNAPSHOT

    assert DEFAULT_WYOMING_SNAPSHOT == REPO_ROOT / "stations_meta" / "wyoming" / "wyoming-stations.json"
