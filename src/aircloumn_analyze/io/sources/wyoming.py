"""io.sources.wyoming：Wyoming 探空归档的在线访问（01 第 2.1 节；AGENTS.md 第 11 节；DEC-12）。

唯一允许访问网络的模块。请求带可识别 User-Agent；503/5xx 指数退避、总次数有限；结果按参数缓存。
"""

from __future__ import annotations

import datetime as dt
import html
import re
import time
from dataclasses import dataclass
from typing import Literal

import httpx

from aircloumn_analyze import __version__
from aircloumn_analyze.core.model import SourceError
from aircloumn_analyze.io.sources.cache import TTLCache

BASE_URL = "https://weather.uwyo.edu"
SOUNDING_PATH = "/wsgi/sounding"
STATIONS_PATH = "/cgi-bin/sounding_json"
USER_AGENT = f"aircloumn-analyze/{__version__} (+sounding analysis tool)"
TIMEOUT_SECONDS = 30.0
RETRY_DELAYS_SECONDS: tuple[float, ...] = (1.0, 2.0, 4.0)
RETRY_STATUS_CODES = frozenset({502, 503, 504})
CSV_TTL_SECONDS = 3600.0
STATIONS_TTL_SECONDS = 3600.0
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"

SourceKind = Literal["unreachable", "timeout", "rate_limited", "not_found", "bad_response", "bad_request"]
SrcType = Literal["UNKNOWN", "BUFR", "FM35"]


class WyomingError(SourceError):
    """Wyoming 访问失败；`kind` 供 CLI/API 映射（03 第 6 节）。"""

    def __init__(self, kind: SourceKind, message: str) -> None:
        super().__init__(message)
        self.kind: SourceKind = kind


@dataclass(frozen=True)
class StationEntry:
    station_id: str
    name: str
    lat: float
    lon: float
    src: str


def format_datetime(value: dt.datetime) -> str:
    return value.strftime(DATETIME_FORMAT)


def parse_datetime(text: str) -> dt.datetime:
    return dt.datetime.strptime(text, DATETIME_FORMAT)


class WyomingClient:
    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
        csv_cache: TTLCache[bytes] | None = None,
        stations_cache: TTLCache[list[StationEntry]] | None = None,
        user_agent: str = USER_AGENT,
        sleep=time.sleep,
    ) -> None:
        self._transport = transport
        self._csv_cache = csv_cache if csv_cache is not None else TTLCache(max_entries=64, ttl_seconds=CSV_TTL_SECONDS)
        self._stations_cache = stations_cache if stations_cache is not None else TTLCache(max_entries=8, ttl_seconds=STATIONS_TTL_SECONDS)
        self._user_agent = user_agent
        self._sleep = sleep
        self._client = httpx.Client(timeout=TIMEOUT_SECONDS, headers={"User-Agent": user_agent}, transport=transport)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> WyomingClient:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    @property
    def csv_cache(self) -> TTLCache[bytes]:
        return self._csv_cache

    @property
    def stations_cache(self) -> TTLCache[list[StationEntry]]:
        return self._stations_cache

    def fetch_csv(self, station_id: str, when: dt.datetime, src: SrcType = "UNKNOWN") -> bytes:
        """按站号与时次获取 CSV（type=TEXT:CSV）；缓存 1 h。"""
        params = {"datetime": format_datetime(when), "id": station_id, "src": src, "type": "TEXT:CSV"}
        key = f"csv:{station_id}:{format_datetime(when)}:{src}"
        cached = self._csv_cache.get(key)
        if cached is not None:
            return cached
        body = self._request(SOUNDING_PATH, params, accept="text/csv")
        if not body.lstrip().startswith(b"time,"):
            raise WyomingError("bad_response", "Wyoming 返回的内容不是 CSV（缺少 time 表头）")
        self._csv_cache.put(key, body)
        return body

    def list_stations(self, when: dt.datetime) -> list[StationEntry]:
        """该时次可用站点列表；缓存 1 h。"""
        params = {"datetime": format_datetime(when)}
        key = f"stations:{format_datetime(when)}"
        cached = self._stations_cache.get(key)
        if cached is not None:
            return cached
        body = self._request(STATIONS_PATH, params, accept="application/json")
        stations = parse_stations_json(body)
        self._stations_cache.put(key, stations)
        return stations

    def station_src(self, station_id: str, when: dt.datetime) -> str | None:
        for entry in self.list_stations(when):
            if entry.station_id == station_id:
                return entry.src
        return None

    def _request(self, path: str, params: dict[str, str], *, accept: str) -> bytes:
        url = BASE_URL + path
        attempts = len(RETRY_DELAYS_SECONDS) + 1
        for attempt in range(1, attempts + 1):
            try:
                response = self._client.get(url, params=params, headers={"Accept": accept})
            except httpx.TimeoutException as exc:
                raise WyomingError("timeout", f"Wyoming 请求超时（>{TIMEOUT_SECONDS:g} s）：{url}") from exc
            except httpx.HTTPError as exc:
                raise WyomingError("unreachable", f"无法连接 Wyoming：{exc}") from exc
            if response.status_code in RETRY_STATUS_CODES:
                if attempt < attempts:
                    self._sleep(RETRY_DELAYS_SECONDS[attempt - 1])
                    continue
                raise WyomingError("rate_limited", f"Wyoming 返回 {response.status_code}，重试 {attempts - 1} 次后仍失败")
            if response.status_code in (400, 404):
                raise WyomingError("not_found", _unable_message(response))
            if response.status_code >= 400:
                raise WyomingError("bad_response", f"Wyoming 返回 {response.status_code}")
            return response.content
        raise WyomingError("bad_response", "未收到响应")


def _unable_message(response: httpx.Response) -> str:
    text = response.text.strip()
    return f"Wyoming 无该数据（HTTP {response.status_code}）：{text[:120]}" if text else f"Wyoming 无该数据（HTTP {response.status_code}）"


def parse_stations_json(body: bytes) -> list[StationEntry]:
    import json

    try:
        data = json.loads(body.decode("utf-8"))
        entries = [
            StationEntry(str(item["stationid"]), str(item.get("name", "")), float(item["lat"]), float(item["lon"]), str(item.get("src", "")))
            for item in data["stations"]
        ]
    except (ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
        raise WyomingError("bad_response", f"站点列表无法解析：{exc}") from exc
    return entries


_ROW_RE = re.compile(r"<TR>\s*<TD>([^<]*)</TD>\s*<TD>([^<]*)</TD>\s*<TD[^>]*>([^<]*)</TD>\s*<TD>([^<]*)</TD>\s*</TR>", re.S)


def parse_indices_html(body: bytes) -> dict[str, dict[str, object]]:
    """INDICES 页（四列表格：代码 | 名称 | 数值 | 单位）→ {code: {name, value, unit}}。"""
    rows = _ROW_RE.findall(body.decode("utf-8", "replace"))
    if not rows:
        raise WyomingError("bad_response", "INDICES 页无法解析（未找到表格行）")
    indices: dict[str, dict[str, object]] = {}
    for code, name, value, unit in rows:
        text = html.unescape(value.strip())
        try:
            number: object = float(text)
        except ValueError:
            number = text
        indices[html.unescape(code.strip())] = {"name": html.unescape(name.strip()), "value": number, "unit": html.unescape(unit.strip())}
    return indices
