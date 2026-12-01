"""io.stations：NOAA IGRAv2 站表查询与地面基准（01 第 4–5 节）。"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from aircloumn_analyze.core import model

_LOGGER = logging.getLogger(__name__)

DEFAULT_STATION_LIST = Path(__file__).resolve().parents[3] / "stations_meta" / "noaa_igra_v2" / "igra2-station-list.txt"

NETWORK_WMO = "M"
ELEV_MISSING = -999.9
LAT_MOBILE = -98.8888
LON_MOBILE = -998.8888
ELEV_MOBILE = -998.8
LINE_WIDTH = 88
GROUND_NOTE_DELTA_M = 20.0


@dataclass(frozen=True)
class StationInfo:
    """IGRAv2 站表中的一条记录（01 第 4.2 节）。"""

    station_id: str
    igra_id: str
    name: str
    lat: float
    lon: float
    elev_m: float
    first_year: int
    last_year: int
    n_obs: int


def parse_station_list(text: str) -> dict[str, StationInfo]:
    """解析固定宽站表；只收录网络码 `M`（WMO 编号）且海拔有效、非移动站的记录。"""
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
        if elev == ELEV_MISSING or elev == ELEV_MOBILE or lat == LAT_MOBILE or lon == LON_MOBILE:
            continue
        station_id = igra_id[6:11]
        stations[station_id] = StationInfo(
            station_id=station_id,
            igra_id=igra_id,
            name=line[41:71].strip(),
            lat=lat,
            lon=lon,
            elev_m=elev,
            first_year=first_year,
            last_year=last_year,
            n_obs=n_obs,
        )
    return stations


@lru_cache(maxsize=4)
def _load_table(path: str) -> dict[str, StationInfo]:
    return parse_station_list(Path(path).read_text(encoding="utf-8"))


def lookup_station(station_id: str | None, path: Path | str | None = None) -> StationInfo | None:
    """按五位 WMO 站号查找（01 第 4.4 节）；未命中返回 None。"""
    if station_id is None:
        return None
    key = station_id.strip()
    if not (len(key) == 5 and key.isdigit()):
        return None
    table = _load_table(str(Path(path) if path is not None else DEFAULT_STATION_LIST))
    return table.get(key)


def resolve_ground(
    *,
    elev_override_m: float | None = None,
    station: StationInfo | None = None,
    profile_lowest_m: float | None = None,
) -> model.GroundDatum:
    """01 第 5.1 节的分层策略：覆盖 → IGRAv2 → 文件最低层。"""
    if elev_override_m is not None:
        return model.GroundDatum(elev_m=float(elev_override_m), source="override")
    if station is not None:
        note = None
        if profile_lowest_m is not None and abs(station.elev_m - profile_lowest_m) > GROUND_NOTE_DELTA_M:
            delta = abs(station.elev_m - profile_lowest_m)
            note = (
                f"IGRAv2 海拔 {station.elev_m:g} m 与文件最低层高度 {profile_lowest_m:g} m 相差 {delta:g} m，"
                f"超过 {GROUND_NOTE_DELTA_M:g} m"
            )
        return model.GroundDatum(elev_m=station.elev_m, source="igra_v2", note=note)
    if profile_lowest_m is not None:
        return model.GroundDatum(
            elev_m=float(profile_lowest_m),
            source="profile_lowest",
            note="未找到台站海拔，以文件最低层位势高度作为地面基准",
        )
    raise model.DataValidationError("无法确定地面基准：既无覆盖值、无站表记录，也无廓线")
