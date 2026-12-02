"""测试夹具、合成廓线工具与容差常量（04 第 3、5 节）。"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from aircloumn_analyze.core import model
from aircloumn_analyze.io import load_sounding
from aircloumn_analyze.io.wyoming_csv import parse_wyoming_csv

def pytest_addoption(parser) -> None:
    parser.addoption("--regenerate-baselines", action="store_true", default=False, help="重新生成视觉回归基线（需人工目检后提交）")


REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = REPO_ROOT / "docs" / "example_csv"
STATIONS_PATH = REPO_ROOT / "stations_meta" / "noaa_igra_v2" / "igra2-station-list.txt"
REFERENCE_DIR = REPO_ROOT / "docs" / "reference_values"

TOLERANCES = {
    "pressure_hpa": 2.0,
    "temperature_c": 0.5,
    "height_m": 30.0,
    "energy_rel": 0.10,
    "energy_abs": 20.0,
    "index": 0.5,
    "sweat": 10.0,
    "pwat_rel": 0.05,
    "pwat_abs": 1.0,
    "wind": 0.5,
    "direction": 5.0,
    "srh_rel": 0.10,
    "srh_abs": 20.0,
    "critical_angle": 5.0,
}

_ARRAY_FIELDS = (
    "time_utc", "lon", "lat", "pressure_hpa", "height_m", "temperature_c", "dewpoint_c", "frostpoint_c",
    "rh", "rh_ice", "mixing_ratio_gpkg", "wind_dir_deg", "wind_speed_ms", "u", "v", "height_agl_m",
)


def within_energy(value: float, reference: float) -> bool:
    tol = max(TOLERANCES["energy_abs"], TOLERANCES["energy_rel"] * abs(reference))
    return abs(value - reference) <= tol


def within_pwat(value: float, reference: float) -> bool:
    return abs(value - reference) <= max(TOLERANCES["pwat_abs"], TOLERANCES["pwat_rel"] * abs(reference))


def json_view(result: model.Sounding | object) -> dict:
    """AnalysisResult 的 JSON 视图（供断言 JSON 形状；业务代码用属性访问）。"""
    return json.loads(result.to_json())  # type: ignore[attr-defined]


def need(value: float | None) -> float:
    """断言可选值存在并收窄类型（供 pyright）。"""
    assert value is not None
    return value


def load_reference(station_id: str) -> dict[str, float]:
    data = json.loads((REFERENCE_DIR / f"2026113000-{station_id}.indices.json").read_text(encoding="utf-8"))
    return {code: entry["value"] for code, entry in data["indices"].items()}


def truncate_sounding(sounding: model.Sounding, top_hpa: float) -> model.Sounding:
    """只保留气压 ≥ top_hpa 各层的副本（浅廓线）。"""
    keep = sounding.pressure_hpa >= top_hpa
    return replace(sounding, **{name: getattr(sounding, name)[keep] for name in _ARRAY_FIELDS})


def make_sounding(
    pressure_hpa: list[float],
    temperature_c: list[float],
    dewpoint_c: list[float],
    height_m: list[float] | None = None,
    wind_speed: list[float] | None = None,
    wind_dir: list[float] | None = None,
) -> model.Sounding:
    """在内存中构造解析廓线（等温、干绝热、常风等）。"""
    p = np.asarray(pressure_hpa, dtype=np.float64)
    t = np.asarray(temperature_c, dtype=np.float64)
    td = np.asarray(dewpoint_c, dtype=np.float64)
    z = np.asarray(height_m, dtype=np.float64) if height_m is not None else 8000.0 * (1.0 - (p / 1000.0) ** 0.19)
    spd = np.asarray(wind_speed, dtype=np.float64) if wind_speed is not None else np.full(p.shape, 5.0)
    wdir = np.asarray(wind_dir, dtype=np.float64) if wind_dir is not None else np.full(p.shape, 270.0)
    u, v = model.derive_uv(wdir, spd)
    ground = model.GroundDatum(elev_m=float(z[0]), source="profile_lowest", note=None)
    return model.Sounding(
        time_utc=np.full(p.shape, np.datetime64("2026-01-01T00:00:00", "s")),
        lon=np.full(p.shape, 0.0),
        lat=np.full(p.shape, 0.0),
        pressure_hpa=p,
        height_m=z,
        temperature_c=t,
        dewpoint_c=td,
        frostpoint_c=td.copy(),
        rh=np.full(p.shape, np.nan),
        rh_ice=np.full(p.shape, np.nan),
        mixing_ratio_gpkg=np.full(p.shape, np.nan),
        wind_dir_deg=wdir,
        wind_speed_ms=spd,
        u=u,
        v=v,
        height_agl_m=z - ground.elev_m,
        ground=ground,
        granularity="coarse",
        station_id=None,
        station_name=None,
        nominal_time_utc=None,
        source_kind="upload",
        src=None,
        warnings=(),
    )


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


@pytest.fixture
def force_font(monkeypatch: pytest.MonkeyPatch):
    """强制字体探测结果：同时替换 render 包与 render.common 各自绑定的 resolve_font（DEC-55 的回退路径在两处被调用）。"""

    def _apply(family: str, cjk_available: bool) -> None:
        from aircloumn_analyze import render
        from aircloumn_analyze.render import common
        from aircloumn_analyze.render.style import FontResolution

        resolution = FontResolution(family=family, cjk_available=cjk_available)
        monkeypatch.setattr(render, "resolve_font", lambda: resolution)
        monkeypatch.setattr(common, "resolve_font", lambda: resolution)

    return _apply
