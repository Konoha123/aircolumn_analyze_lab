"""io.sources：Wyoming 客户端（录制响应，不访问网络）与 TTL 缓存（04 第 9 节；DEC-12）。"""

from __future__ import annotations

import datetime as dt
import json
import time

import httpx
import pytest

from aircloumn_analyze.core.model import SourceError
from aircloumn_analyze.io.sources.cache import TTLCache
from aircloumn_analyze.io.sources.wyoming import (
    BASE_URL,
    STATIONS_PATH,
    WyomingClient,
    WyomingError,
    parse_indices_html,
    parse_stations_json,
)
from tests.conftest import REFERENCE_DIR, SAMPLE_DIR

WHEN = dt.datetime(2026, 11, 30, 0, 0, 0)
CSV_45004 = (SAMPLE_DIR / "2026113000-45004.csv").read_bytes()
STATIONS_JSON = (REFERENCE_DIR / "2026113000-stations.json").read_bytes()
INDICES_HTML = (REFERENCE_DIR / "2026113000-48839.indices.html").read_bytes()


class Recorder:
    def __init__(self, responses: list[httpx.Response | Exception]) -> None:
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []
        self.sleeps: list[float] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        request.read()
        self.requests.append(request)
        response = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(response, Exception):
            raise response
        return response

    def client(self) -> WyomingClient:
        return WyomingClient(transport=httpx.MockTransport(self.handler), sleep=self.sleeps.append)


def test_fetch_csv_builds_url_and_caches() -> None:
    rec = Recorder([httpx.Response(200, content=CSV_45004, headers={"Content-Type": "text/csv"})])
    with rec.client() as client:
        first = client.fetch_csv("45004", WHEN, "UNKNOWN")
        second = client.fetch_csv("45004", WHEN, "UNKNOWN")
    assert first == second == CSV_45004
    assert len(rec.requests) == 1
    request = rec.requests[0]
    assert request.url == httpx.URL(BASE_URL + "/wsgi/sounding", params={"datetime": "2026-11-30 00:00:00", "id": "45004", "src": "UNKNOWN", "type": "TEXT:CSV"})
    assert request.headers["User-Agent"].startswith("aircloumn-analyze/")
    assert request.headers["Accept"] == "text/csv"


def test_fetch_csv_retries_on_503_then_succeeds() -> None:
    rec = Recorder([httpx.Response(503), httpx.Response(503), httpx.Response(200, content=CSV_45004)])
    with rec.client() as client:
        assert client.fetch_csv("45004", WHEN) == CSV_45004
    assert len(rec.requests) == 3 and rec.sleeps == [1.0, 2.0]


def test_fetch_csv_rate_limited_after_exhausting_retries() -> None:
    rec = Recorder([httpx.Response(503, text="busy")])
    with rec.client() as client, pytest.raises(WyomingError) as info:
        client.fetch_csv("45004", WHEN)
    assert info.value.kind == "rate_limited" and isinstance(info.value, SourceError)
    assert len(rec.requests) == 4 and rec.sleeps == [1.0, 2.0, 4.0]
    assert "503" in str(info.value)


@pytest.mark.parametrize(
    ("error", "kind"),
    [
        (httpx.ReadTimeout("slow"), "timeout"),
        (httpx.ConnectError("refused"), "unreachable"),
    ],
)
def test_transport_errors(error: Exception, kind: str) -> None:
    rec = Recorder([error])
    with rec.client() as client, pytest.raises(WyomingError) as info:
        client.fetch_csv("45004", WHEN)
    assert info.value.kind == kind and len(rec.requests) == 1


@pytest.mark.parametrize("status", [404, 400])
def test_not_found(status: int) -> None:
    rec = Recorder([httpx.Response(status, text="Unable to retrieve the data for 45004 at 2030-01-01 00:00:00.\n")])
    with rec.client() as client, pytest.raises(WyomingError) as info:
        client.fetch_csv("45004", dt.datetime(2030, 1, 1))
    assert info.value.kind == "not_found" and "Unable to retrieve" in str(info.value)
    assert rec.sleeps == []


def test_bad_response_when_body_is_not_csv_or_status_unexpected() -> None:
    rec = Recorder([httpx.Response(200, text="<html>oops</html>")])
    with rec.client() as client, pytest.raises(WyomingError) as info:
        client.fetch_csv("45004", WHEN)
    assert info.value.kind == "bad_response"
    rec = Recorder([httpx.Response(500, text="server error")])
    with rec.client() as client, pytest.raises(WyomingError) as info:
        client.fetch_csv("45004", WHEN)
    assert info.value.kind == "bad_response"


def test_list_stations_parses_and_caches() -> None:
    rec = Recorder([httpx.Response(200, content=STATIONS_JSON, headers={"Content-Type": "application/json"})])
    with rec.client() as client:
        raw = client.fetch_stations_json(WHEN)
        stations = client.list_stations(WHEN)
        assert client.list_stations(WHEN) == stations and client.fetch_stations_json(WHEN) == raw == STATIONS_JSON
        assert not hasattr(client, "station_src")
    assert len(rec.requests) == 1 and rec.requests[0].url.path == STATIONS_PATH
    assert rec.requests[0].headers["Accept"] == "application/json"
    assert [s.station_id for s in stations] == ["45004", "48839"]
    assert stations[1].name == "Bach Longvi, Vietnam" and stations[1].lat == 20.13


def test_bad_station_json() -> None:
    with pytest.raises(WyomingError) as info:
        parse_stations_json(b"{\"stations\": [{\"stationid\": \"1\"}]}")
    assert info.value.kind == "bad_response"
    with pytest.raises(WyomingError):
        parse_stations_json(b"not json")


def test_parse_indices_html_matches_reference_json() -> None:
    parsed = parse_indices_html(INDICES_HTML)
    reference = json.loads((REFERENCE_DIR / "2026113000-48839.indices.json").read_text(encoding="utf-8"))["indices"]
    assert {code: entry["value"] for code, entry in parsed.items()} == {code: entry["value"] for code, entry in reference.items()}
    assert parsed["MUCAPE"]["unit"] == "joule / kilogram"
    with pytest.raises(WyomingError):
        parse_indices_html(b"<html></html>")


def test_ttl_cache_expiry_and_eviction() -> None:
    cache: TTLCache[str] = TTLCache(max_entries=2, ttl_seconds=0.05)
    cache.put("a", "1")
    cache.put("b", "2")
    cache.put("c", "3")
    assert cache.get("a") is None and cache.get("c") == "3" and len(cache) == 2
    time.sleep(0.06)
    assert cache.get("b") is None and len(cache) == 0
    cache.put("k", "v")
    assert cache.get("k") == "v" and cache.ttl_seconds == 0.05
    cache.clear()
    assert cache.get("k") is None
    with pytest.raises(ValueError):
        TTLCache(max_entries=0, ttl_seconds=1.0)


def test_default_client_caches_are_independent() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=CSV_45004))
    with WyomingClient(transport=transport) as first, WyomingClient(transport=transport) as second:
        assert len(first.csv_cache) == 0 and len(second.csv_cache) == 0
        assert first.fetch_csv("45004", WHEN) == CSV_45004 and len(first.csv_cache) == 1
        assert len(second.csv_cache) == 0
