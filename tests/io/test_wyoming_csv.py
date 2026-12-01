"""io.wyoming_csv：解析、清洗、校验（01 第 3.5–3.7 节逐条）。"""

from __future__ import annotations

import numpy as np
import pytest

from tests._synthetic import read_rows, to_csv, with_cell, with_rows_removed
from aircloumn_analyze.core import model
from aircloumn_analyze.io.wyoming_csv import RAW_COLUMNS, parse_filename, parse_wyoming_csv


def _codes(profile) -> list[str]:
    return sorted({w.code for w in profile.warnings})


def _has(profile, code: str, contains: str = "") -> bool:
    return any(w.code == code and contains in w.message for w in profile.warnings)


# ---------- 真实样本 ----------


def test_parse_48839_sample(parsed_48839) -> None:
    a = parsed_48839.arrays
    assert a["pressure_hpa"].size == 113
    assert a["pressure_hpa"][0] == 1021.0 and a["pressure_hpa"][-1] == 6.7
    assert np.all(np.diff(a["pressure_hpa"]) < 0)
    assert np.all(np.diff(a["height_m"]) > 0)
    assert np.unique(a["time_utc"]).size == 1
    assert a["time_utc"][0].astype("datetime64[s]").astype(str) == "2026-11-29T23:46:00"
    assert _codes(parsed_48839) == ["wind_missing"]
    wind = [w for w in parsed_48839.warnings if w.code == "wind_missing"][0]
    assert wind.level_index == 112 and "1 层" in wind.message
    assert np.isnan(a["u"][-1]) and np.isnan(a["v"][-1])
    assert a["u"][0] == pytest.approx(-3.0 * np.sin(np.radians(75.0)))
    assert a["v"][0] == pytest.approx(-3.0 * np.cos(np.radians(75.0)))


def test_parse_45004_sample(parsed_45004) -> None:
    a = parsed_45004.arrays
    assert a["pressure_hpa"].size == 2488
    dup = [w for w in parsed_45004.warnings if w.code == "duplicate_level_dropped"]
    assert len(dup) == 1 and dup[0].level_index == 1708 and "100 hPa" in dup[0].message
    assert _has(parsed_45004, "lonlat_filled")
    assert a["lon"][-1] == a["lon"][-2] and a["lat"][-1] == a["lat"][-2]
    assert a["u"][0] == 0.0 and a["v"][0] == 0.0
    for field in ("temperature_c", "dewpoint_c"):
        assert not np.any(np.signbit(a[field]) & (a[field] == 0.0))
    assert model.detect_granularity(a["time_utc"]) == "highres"


def test_same_timestamp_pairs_are_kept(parsed_45004) -> None:
    times = parsed_45004.arrays["time_utc"]
    assert np.count_nonzero(np.diff(times.astype("datetime64[s]").astype(np.int64)) == 0) >= 5


# ---------- 表头与输入形式 ----------


def test_header_matched_by_name_not_order(sample_48839_path, parsed_48839) -> None:
    rows = read_rows(sample_48839_path)
    order = [12, 0, 6, 3, 9, 1, 2, 4, 5, 7, 8, 10, 11]
    shuffled = [[r[i] for i in order] for r in rows]
    assert parse_wyoming_csv(to_csv(shuffled)).arrays["pressure_hpa"].tolist() == parsed_48839.arrays["pressure_hpa"].tolist()


def test_header_with_extra_column_is_accepted(sample_48839_path, parsed_48839) -> None:
    rows = [[*r, "extra"] for r in read_rows(sample_48839_path)]
    result = parse_wyoming_csv(to_csv(rows))
    assert result.arrays["pressure_hpa"].size == parsed_48839.arrays["pressure_hpa"].size


def test_header_missing_column_is_rejected(sample_48839_path) -> None:
    rows = read_rows(sample_48839_path)
    rows[0][rows[0].index("ice point temperature_C")] = "renamed"
    with pytest.raises(model.DataValidationError, match="ice point temperature_C"):
        parse_wyoming_csv(to_csv(rows))


def test_bytes_text_and_path_inputs_agree(sample_48839_path) -> None:
    raw = sample_48839_path.read_bytes()
    from_bytes = parse_wyoming_csv(raw).arrays["temperature_c"]
    from_text = parse_wyoming_csv(raw.decode("ascii")).arrays["temperature_c"]
    assert np.array_equal(from_bytes, from_text)


def test_parse_filename() -> None:
    parsed = parse_filename("2026113000-45004.csv")
    assert parsed is not None
    station, stamp = parsed
    assert station == "45004" and stamp.year == 2026 and stamp.month == 11 and stamp.day == 30 and stamp.hour == 0
    assert parse_filename("2026113000-45004-fm35.csv") == ("45004", stamp)
    assert parse_filename("sounding.csv") is None
    assert parse_filename("2026113000-45004.txt") is None


# ---------- 缺测策略（01 第 3.6 节） ----------


@pytest.mark.parametrize(("column", "field"), [("pressure_hPa", "pressure_hpa"), ("geopotential height_m", "height_m"), ("temperature_C", "temperature_c")])
def test_missing_required_drops_row(sample_48839_path, parsed_48839, column: str, field: str) -> None:
    rows = with_cell(read_rows(sample_48839_path), 5, column, "")
    profile = parse_wyoming_csv(to_csv(rows))
    assert profile.arrays[field].size == 112
    assert _has(profile, "row_dropped", column)
    dropped = [w for w in profile.warnings if w.code == "row_dropped" and column in w.message][0]
    assert dropped.level_index == 4
    assert profile.arrays["pressure_hpa"][4] == parsed_48839.arrays["pressure_hpa"][5]


def test_missing_time_drops_row(sample_48839_path) -> None:
    rows = with_cell(read_rows(sample_48839_path), 3, "time", "")
    profile = parse_wyoming_csv(to_csv(rows))
    assert profile.arrays["pressure_hpa"].size == 112
    assert _has(profile, "row_dropped", "time")


def test_missing_dewpoint_keeps_row_and_warns(sample_48839_path) -> None:
    rows = with_cell(with_cell(read_rows(sample_48839_path), 2, "dew point temperature_C", ""), 7, "dew point temperature_C", "")
    profile = parse_wyoming_csv(to_csv(rows))
    assert profile.arrays["dewpoint_c"].size == 113
    assert np.isnan(profile.arrays["dewpoint_c"][[1, 6]]).all()
    warn = [w for w in profile.warnings if w.code == "dewpoint_missing"][0]
    assert warn.level_index == 1 and "2 层" in warn.message


def test_missing_optional_fields_stay_nan_without_warning(sample_48839_path) -> None:
    rows = read_rows(sample_48839_path)
    for column in ("ice point temperature_C", "relative humidity_%", "humidity wrt ice_%", "mixing ratio_g/kg"):
        rows = with_cell(rows, 4, column, "")
    profile = parse_wyoming_csv(to_csv(rows))
    assert _codes(profile) == ["wind_missing"]
    assert np.isnan(profile.arrays["frostpoint_c"][3]) and np.isnan(profile.arrays["rh"][3])


def test_missing_wind_keeps_row_and_warns(sample_48839_path) -> None:
    rows = with_cell(read_rows(sample_48839_path), 1, "wind speed_m/s", "")
    profile = parse_wyoming_csv(to_csv(rows))
    assert profile.arrays["pressure_hpa"].size == 113
    assert np.isnan(profile.arrays["u"][0]) and np.isnan(profile.arrays["v"][0])
    warn = [w for w in profile.warnings if w.code == "wind_missing"][0]
    assert warn.level_index == 0 and "2 层" in warn.message


def test_missing_lonlat_forward_filled(sample_48839_path) -> None:
    rows = with_cell(read_rows(sample_48839_path), 10, "longitude", "")
    profile = parse_wyoming_csv(to_csv(rows))
    assert profile.arrays["lon"][9] == profile.arrays["lon"][8] == 107.72
    assert _has(profile, "lonlat_filled")


def test_first_row_lonlat_uses_station_coords(sample_48839_path) -> None:
    rows = with_cell(read_rows(sample_48839_path), 1, "longitude", "")
    with_station = parse_wyoming_csv(to_csv(rows), station_lon=107.72, station_lat=20.13)
    assert with_station.arrays["lon"][0] == 107.72
    without = parse_wyoming_csv(to_csv(rows))
    assert np.isnan(without.arrays["lon"][0]) and without.arrays["lon"][1] == 107.72
    assert _has(without, "lonlat_filled")


def test_rh_out_of_range_warns_and_keeps(sample_48839_path) -> None:
    rows = with_cell(read_rows(sample_48839_path), 2, "relative humidity_%", "104")
    profile = parse_wyoming_csv(to_csv(rows))
    assert profile.arrays["rh"][1] == 104.0
    assert _has(profile, "rh_out_of_range")


# ---------- 清洗与校验（01 第 3.5、3.7 节） ----------


def test_non_monotonic_pressure_is_reordered(sample_48839_path, parsed_48839) -> None:
    rows = read_rows(sample_48839_path)
    rows[3], rows[9] = rows[9], rows[3]
    profile = parse_wyoming_csv(to_csv(rows))
    assert _has(profile, "pressure_reordered")
    assert np.all(np.diff(profile.arrays["pressure_hpa"]) < 0)
    assert sorted(profile.arrays["pressure_hpa"].tolist()) == sorted(parsed_48839.arrays["pressure_hpa"].tolist())


def test_out_of_range_rows_are_dropped(sample_48839_path) -> None:
    rows = with_cell(read_rows(sample_48839_path), 4, "temperature_C", "70")
    profile = parse_wyoming_csv(to_csv(rows))
    assert profile.arrays["pressure_hpa"].size == 112
    assert _has(profile, "row_dropped", "temperature_C")


def test_wind_dir_360_is_normalized_to_zero(sample_48839_path) -> None:
    rows = with_cell(read_rows(sample_48839_path), 2, "wind direction_degree", "360")
    profile = parse_wyoming_csv(to_csv(rows))
    assert profile.arrays["wind_dir_deg"][1] == 0.0
    assert _codes(profile) == ["wind_missing"]


def _rows_pressure(path, row: int) -> str:
    return read_rows(path)[row][3]


def test_duplicate_pressure_non_adjacent_is_dropped(sample_48839_path) -> None:
    rows = with_cell(read_rows(sample_48839_path), 20, "pressure_hPa", _rows_pressure(sample_48839_path, 10))
    profile = parse_wyoming_csv(to_csv(rows))
    assert profile.arrays["pressure_hpa"].size == 112
    assert _has(profile, "duplicate_level_dropped")


def test_height_not_strictly_increasing_is_rejected(sample_48839_path) -> None:
    rows = read_rows(sample_48839_path)
    rows[6][4] = rows[5][4]
    with pytest.raises(model.DataValidationError, match="height"):
        parse_wyoming_csv(to_csv(rows))


def test_too_few_rows_is_rejected(sample_48839_path) -> None:
    rows = read_rows(sample_48839_path)
    with pytest.raises(model.DataValidationError, match="≥ 2"):
        parse_wyoming_csv(to_csv(with_rows_removed(rows, 1)))
    with pytest.raises(model.DataValidationError):
        parse_wyoming_csv(to_csv([rows[0]]))
    with pytest.raises(model.DataValidationError):
        parse_wyoming_csv(b"")


def test_invalid_tokens_are_rejected(sample_48839_path) -> None:
    rows = read_rows(sample_48839_path)
    with pytest.raises(model.DataValidationError, match="第 7 行"):
        parse_wyoming_csv(to_csv(with_cell(rows, 6, "temperature_C", "abc")))
    with pytest.raises(model.DataValidationError, match="不是有限数"):
        parse_wyoming_csv(to_csv(with_cell(rows, 6, "temperature_C", "nan")))
    with pytest.raises(model.DataValidationError, match="不是有限数"):
        parse_wyoming_csv(to_csv(with_cell(rows, 6, "temperature_C", "inf")))
    with pytest.raises(model.DataValidationError, match="time"):
        parse_wyoming_csv(to_csv(with_cell(rows, 6, "time", "2026/11/29 23:46")))


def test_bom_and_invalid_utf8_are_rejected(sample_48839_path) -> None:
    raw = sample_48839_path.read_bytes()
    with pytest.raises(model.DataValidationError, match="BOM"):
        parse_wyoming_csv(b"\xef\xbb\xbf" + raw)
    with pytest.raises(model.DataValidationError, match="编码"):
        parse_wyoming_csv(raw.replace(b"2026-11-29", b"\xff\xfe\xfa", 1))


def test_blank_lines_are_skipped(sample_48839_path, parsed_48839) -> None:
    text = sample_48839_path.read_text(encoding="ascii").splitlines()
    text.insert(5, "")
    profile = parse_wyoming_csv("\n".join(text) + "\n")
    assert np.array_equal(profile.arrays["pressure_hpa"], parsed_48839.arrays["pressure_hpa"])


def test_raw_columns_are_documented() -> None:
    assert len(RAW_COLUMNS) == 13
    assert RAW_COLUMNS[7] == "ice point temperature_C"
