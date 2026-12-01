"""io.stations：IGRAv2 站表与 Wyoming 站点快照的查询、地面基准（01 第 4–5 节；DEC-42、DEC-43、DEC-48）。"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from aircloumn_analyze.core import model

_LOGGER = logging.getLogger(__name__)

DEFAULT_STATION_LIST = Path(__file__).resolve().parents[3] / "stations_meta" / "noaa_igra_v2" / "igra2-station-list.txt"
DEFAULT_WYOMING_SNAPSHOT = Path(__file__).resolve().parents[3] / "stations_meta" / "wyoming" / "wyoming-stations.json"

NETWORK_WMO = "M"
ELEV_MISSING = -999.9
LAT_MOBILE = -98.8888
LON_MOBILE = -998.8888
ELEV_MOBILE = -998.8
LINE_WIDTH = 88
GROUND_NOTE_DELTA_M = 20.0
PROFILE_LOWEST_NOTE = "未找到台站海拔，以文件最低层位势高度作为地面基准"


@dataclass(frozen=True)
class StationInfo:
    """IGRAv2 站表中的一条记录（01 第 4.2 节）；海拔缺测时 `elev_m` 为 None，站名与坐标照常可用（DEC-43）。"""

    station_id: str
    igra_id: str
    name: str
    lat: float
    lon: float
    elev_m: float | None
    first_year: int
    last_year: int
    n_obs: int


@dataclass(frozen=True)
class StationEntry:
    """Wyoming 站点列表中的一站；在线列表与离线快照共用（01 第 2.1、4.5 节）。"""

    station_id: str
    name: str
    lat: float
    lon: float
    src: str


@dataclass(frozen=True)
class WyomingSnapshot:
    """vendored 的 Wyoming 站点快照（01 第 4.5 节）：列表时次与条目（保持原件顺序，重复站号不去重）。"""

    datetime: str | None
    stations: tuple[StationEntry, ...]

    def by_id(self) -> dict[str, StationEntry]:
        """按站号索引，重复站号取首次出现（01 第 4.5 节）。"""
        unique: dict[str, StationEntry] = {}
        for entry in self.stations:
            unique.setdefault(entry.station_id, entry)
        return unique


def parse_station_list(text: str) -> dict[str, StationInfo]:
    """解析固定宽站表；只收录网络码 `M`（WMO 编号）且非移动站的记录，海拔缺测的记录保留（DEC-43）。"""
    stations: dict[str, StationInfo] = {}
    for line_no, line in enumerate(text.splitlines(), start=1):
        if len(line) < LINE_WIDTH:
            line = line.ljust(LINE_WIDTH)
        igra_id = line[0:11]
        try:
            lat = float(line[12:20])
            lon = float(line[21:30])
            elev = float(line[31:37])
            first_year = int(line[72:76])
            last_year = int(line[77:81])
            n_obs = int(line[82:88])
        except ValueError:
            _LOGGER.debug("站表第 %d 行无法解析，已跳过", line_no)
            continue
        if igra_id[2] != NETWORK_WMO:
            continue
        if lat == LAT_MOBILE or lon == LON_MOBILE or elev == ELEV_MOBILE:
            continue
        station_id = igra_id[6:11]
        stations[station_id] = StationInfo(
            station_id=station_id,
            igra_id=igra_id,
            name=line[41:71].strip(),
            lat=lat,
            lon=lon,
            elev_m=None if elev == ELEV_MISSING else elev,
            first_year=first_year,
            last_year=last_year,
            n_obs=n_obs,
        )
    return stations


@lru_cache(maxsize=4)
def _load_table(path: str) -> dict[str, StationInfo]:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        _LOGGER.warning("IGRAv2 站表不可读，视为空表：%s", exc)
        return {}
    return parse_station_list(text)


def lookup_station(station_id: str | None, path: Path | str | None = None) -> StationInfo | None:
    """按五位 WMO 站号查找（01 第 4.4 节）；未命中、站表缺失或不可读返回 None。"""
    if station_id is None:
        return None
    key = station_id.strip()
    if not (len(key) == 5 and key.isdigit()):
        return None
    table = _load_table(str(Path(path) if path is not None else DEFAULT_STATION_LIST))
    return table.get(key)


def _parse_stations_json(body: bytes) -> tuple[str | None, list[StationEntry]]:
    try:
        data = json.loads(body.decode("utf-8"))
        items = data["stations"]
        if not isinstance(items, list):
            raise TypeError("stations 不是列表")
        listed = data.get("datetime")
        entries = [
            StationEntry(str(item["stationid"]), str(item.get("name", "")), float(item["lat"]), float(item["lon"]), str(item.get("src", "")))
            for item in items
        ]
    except (ValueError, KeyError, TypeError, AttributeError, UnicodeDecodeError) as exc:
        raise ValueError(f"站点列表无法解析：{exc}") from exc
    return (listed if isinstance(listed, str) else None), entries


def parse_station_entries(body: bytes) -> list[StationEntry]:
    """Wyoming 站点列表 JSON（在线响应或快照原件）→ 条目列表；格式错误抛 ValueError。"""
    return _parse_stations_json(body)[1]


def parse_wyoming_snapshot(body: bytes) -> WyomingSnapshot:
    """Wyoming 站点列表 JSON → 快照（列表时次 + 条目）；格式错误抛 ValueError。"""
    listed, entries = _parse_stations_json(body)
    return WyomingSnapshot(datetime=listed, stations=tuple(entries))


@lru_cache(maxsize=4)
def _load_snapshot(path: str) -> WyomingSnapshot | None:
    try:
        body = Path(path).read_bytes()
        snapshot = parse_wyoming_snapshot(body)
    except (OSError, ValueError) as exc:
        _LOGGER.warning("Wyoming 站点快照不可用，视为无快照：%s", exc)
        return None
    return snapshot


def load_wyoming_snapshot(path: Path | str | None = None) -> WyomingSnapshot | None:
    """读取 vendored 快照（01 第 4.5 节）；缺失、不可读或无法解析时 warning 并返回 None。"""
    return _load_snapshot(str(Path(path) if path is not None else DEFAULT_WYOMING_SNAPSHOT))


def lookup_wyoming_station(station_id: str | None, path: Path | str | None = None) -> StationEntry | None:
    """按站号查快照，重复站号取首次出现（01 第 4.5 节）；未命中或无快照返回 None。"""
    if station_id is None:
        return None
    snapshot = load_wyoming_snapshot(path)
    if snapshot is None:
        return None
    return snapshot.by_id().get(station_id.strip())


def resolve_ground(
    *,
    elev_override_m: float | None = None,
    station: StationInfo | None = None,
    profile_lowest_m: float | None = None,
) -> model.GroundDatum:
    """01 第 5.1 节的分层策略：覆盖 → IGRAv2（命中且海拔有效）→ 文件最低层。"""
    if elev_override_m is not None:
        return model.GroundDatum(elev_m=float(elev_override_m), source="override")
    if station is not None and station.elev_m is not None:
        note = None
        if profile_lowest_m is not None and abs(station.elev_m - profile_lowest_m) > GROUND_NOTE_DELTA_M:
            delta = abs(station.elev_m - profile_lowest_m)
            note = (
                f"IGRAv2 海拔 {station.elev_m:g} m 与文件最低层高度 {profile_lowest_m:g} m 相差 {delta:g} m，"
                f"超过 {GROUND_NOTE_DELTA_M:g} m"
            )
        return model.GroundDatum(elev_m=station.elev_m, source="igra_v2", note=note)
    if profile_lowest_m is not None:
        return model.GroundDatum(elev_m=float(profile_lowest_m), source="profile_lowest", note=PROFILE_LOWEST_NOTE)
    raise model.DataValidationError("无法确定地面基准：既无覆盖值、无站表记录，也无廓线")
