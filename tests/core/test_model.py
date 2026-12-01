"""core.model：Sounding 不变量、u/v 派生、粒度判定、加载元数据（03 第 4 节）。"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

import numpy as np
import pytest

from tests._synthetic import make_sounding, read_rows
from aircloumn_analyze.core import model
from aircloumn_analyze.io import load_sounding


def test_sounding_invariants_48839(sounding_48839, sample_48839_path) -> None:
    s = sounding_48839
    assert len(s) == 113
    assert s.time_utc.dtype == np.dtype("datetime64[s]")
    assert s.launch_time_utc == datetime(2026, 11, 29, 23, 46)
    assert s.p_surface_hpa == 1021.0 and s.p_top_hpa == 6.7 and s.z_top_m_msl == 33505.0
    assert s.granularity == "coarse"
    assert s.station_id == "48839" and s.nominal_time_utc == datetime(2026, 11, 30)
    assert s.station_name == "BACH LONG VI (RADIOSONDE)"
    assert s.ground.source == "igra_v2" and s.ground.elev_m == 7.0 and s.ground.note is not None
    assert s.height_agl_m[0] == pytest.approx(56.0 - 7.0)
    assert np.array_equal(s.height_agl_m, s.height_m - s.ground.elev_m)
    assert s.source_kind == "upload" and s.src is None
    assert [w.code for w in s.warnings] == ["wind_missing"]
    assert sample_48839_path.name == "2026113000-48839.csv"


def test_sounding_45004_variants(sounding_45004, sounding_45004_fm35) -> None:
    assert len(sounding_45004) == 2488 and sounding_45004.granularity == "highres"
    assert sounding_45004.ground.source == "igra_v2" and sounding_45004.ground.elev_m == 64.8
    assert sounding_45004.ground.note is None
    assert sorted(w.code for w in sounding_45004.warnings) == ["duplicate_level_dropped", "lonlat_filled"]
    assert len(sounding_45004_fm35) == 106 and sounding_45004_fm35.granularity == "coarse"
    assert sounding_45004_fm35.station_id == "45004"


def test_ground_override_and_unknown_station(sample_48839_path, tmp_path) -> None:
    rows = read_rows(sample_48839_path)
    overridden = make_sounding(rows, station_id="48839", elev_override_m=56.0)
    assert overridden.ground == model.GroundDatum(56.0, "override", None)
    data = tmp_path / "sounding.csv"
    data.write_bytes(sample_48839_path.read_bytes())
    loaded = load_sounding(data)
    assert loaded.station_id is None and loaded.nominal_time_utc is None and loaded.station_name is None
    assert loaded.ground.source == "profile_lowest" and loaded.ground.elev_m == 56.0 and loaded.ground.note is not None
    assert loaded.height_agl_m[0] == 0.0


def test_explicit_metadata_overrides_filename(sample_48839_path) -> None:
    loaded = load_sounding(sample_48839_path, station_id="45004", nominal_time_utc=datetime(2026, 12, 1), station_name="自定义")
    assert loaded.station_id == "45004" and loaded.nominal_time_utc == datetime(2026, 12, 1)
    assert loaded.station_name == "自定义" and loaded.ground.elev_m == 64.8


def test_invalid_sounding_rejected(sounding_48839) -> None:
    pressure = sounding_48839.pressure_hpa.copy()
    pressure[5] = pressure[4]
    with pytest.raises(model.DataValidationError, match="pressure_hpa"):
        replace(sounding_48839, pressure_hpa=pressure)
    with pytest.raises(model.DataValidationError, match="形状"):
        replace(sounding_48839, temperature_c=sounding_48839.temperature_c[:-1])
    temps = sounding_48839.temperature_c.copy()
    temps[3] = np.nan
    with pytest.raises(model.DataValidationError, match="temperature_c"):
        replace(sounding_48839, temperature_c=temps)
    heights = sounding_48839.height_m.copy()
    heights[2] = heights[1]
    with pytest.raises(model.DataValidationError, match="height_m"):
        replace(sounding_48839, height_m=heights)
    with pytest.raises(model.DataValidationError, match="datetime64"):
        replace(sounding_48839, time_utc=np.arange(len(sounding_48839), dtype=np.float64))
    with pytest.raises(model.DataValidationError, match="形状"):
        replace(sounding_48839, **{f: getattr(sounding_48839, f)[:1] for f in ("pressure_hpa", "height_m")})


def test_derive_uv_known_values() -> None:
    direction = np.array([0.0, 90.0, 180.0, 270.0, 45.0, np.nan, 0.0])
    speed = np.array([2.0, 2.0, 2.0, 2.0, np.sqrt(2.0), 2.0, np.nan])
    u, v = model.derive_uv(direction, speed)
    assert u[:5] == pytest.approx([0.0, -2.0, 0.0, 2.0, -1.0])
    assert v[:5] == pytest.approx([-2.0, 0.0, 2.0, 0.0, -1.0])
    assert np.isnan(u[5]) and np.isnan(v[5]) and np.isnan(u[6]) and np.isnan(v[6])


def test_detect_granularity() -> None:
    coarse = np.arange(0, 100 * 60, 60, dtype="timedelta64[s]").astype("datetime64[s]")
    fine = np.arange(0, 100 * 2, 2, dtype="timedelta64[s]").astype("datetime64[s]")
    long_coarse = np.arange(0, 600 * 60, 60, dtype="timedelta64[s]").astype("datetime64[s]")
    constant = np.full(300, np.datetime64("2026-11-29T23:20:00", "s"))
    assert model.detect_granularity(coarse) == "coarse"
    assert model.detect_granularity(fine) == "highres"
    assert model.detect_granularity(long_coarse) == "highres"
    assert model.detect_granularity(constant) == "coarse"


def test_within_range_treats_nan_as_valid() -> None:
    values = np.array([1.0, np.nan, 1000.0, -5.0])
    assert model.within_range(values, (0.0, 1100.0)).tolist() == [True, True, True, False]
