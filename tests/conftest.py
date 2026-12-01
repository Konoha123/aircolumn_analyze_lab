"""测试夹具与共享常量（04 第 3 节）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from aircloumn_analyze.io import load_sounding
from aircloumn_analyze.io.wyoming_csv import parse_wyoming_csv

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = REPO_ROOT / "docs" / "example_csv"
STATIONS_PATH = REPO_ROOT / "stations_meta" / "noaa_igra_v2" / "igra2-station-list.txt"


@pytest.fixture(scope="session")
def sample_48839_path() -> Path:
    return SAMPLE_DIR / "2026113000-48839.csv"


@pytest.fixture(scope="session")
def sample_45004_path() -> Path:
    return SAMPLE_DIR / "2026113000-45004.csv"


@pytest.fixture(scope="session")
def sample_45004_fm35_path() -> Path:
    return SAMPLE_DIR / "2026113000-45004-fm35.csv"


@pytest.fixture(scope="session")
def sounding_48839(sample_48839_path: Path):
    return load_sounding(sample_48839_path)


@pytest.fixture(scope="session")
def sounding_45004(sample_45004_path: Path):
    return load_sounding(sample_45004_path)


@pytest.fixture(scope="session")
def sounding_45004_fm35(sample_45004_fm35_path: Path):
    return load_sounding(sample_45004_fm35_path)


@pytest.fixture(scope="session")
def parsed_48839(sample_48839_path: Path):
    return parse_wyoming_csv(sample_48839_path.read_bytes(), station_lon=107.72, station_lat=20.13)


@pytest.fixture(scope="session")
def parsed_45004(sample_45004_path: Path):
    return parse_wyoming_csv(sample_45004_path.read_bytes(), station_lon=114.1728, station_lat=22.3119)


@pytest.fixture(scope="session")
def stations_text() -> str:
    return STATIONS_PATH.read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def stations_path() -> Path:
    return STATIONS_PATH
