"""api：契约测试（06 第 2–3 节、第 5 节；04 第 9 节）。Wyoming 用 MockTransport 录制响应，不访问网络。"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from aircloumn_analyze import __version__
from aircloumn_analyze.api.app import create_app
from aircloumn_analyze.api.options import OptionError, parse_request_options
from aircloumn_analyze.io.sources.wyoming import WyomingClient
from aircloumn_analyze.render import style
from tests.conftest import REFERENCE_DIR, SAMPLE_DIR
from tests._synthetic import read_rows, to_csv

WHEN = "2026-11-30 00:00:00"
CSV_45004 = (SAMPLE_DIR / "2026113000-45004.csv").read_bytes()
CSV_48839 = (SAMPLE_DIR / "2026113000-48839.csv").read_bytes()
STATIONS_JSON = (REFERENCE_DIR / "2026113000-stations.json").read_bytes()
ERROR_KEYS = {"error"}
ERROR_FIELDS = {"code", "message", "details"}


Handler = Callable[[httpx.Request], httpx.Response]


def make_handler(soundings: dict[str, httpx.Response | Exception] | None = None) -> Handler:
    responses = soundings or {}

    def handler(request: httpx.Request) -> httpx.Response:
        request.read()
        if request.url.path.endswith("sounding_json"):
            return httpx.Response(200, content=STATIONS_JSON)
        station = request.url.params.get("id", "")
        if station in responses:
            response = responses[station]
            if isinstance(response, Exception):
                raise response
            return response
        return httpx.Response(200, content=CSV_45004 if station == "45004" else CSV_48839)

    return handler


def make_client(soundings: dict[str, httpx.Response | Exception] | None = None, ttl: float = 600.0) -> TestClient:
    client = WyomingClient(transport=httpx.MockTransport(make_handler(soundings)), sleep=lambda _s: None)
    return TestClient(create_app(client, cache_ttl_seconds=ttl))


@pytest.fixture(scope="module")
def client() -> TestClient:
    return make_client()


def _assert_error(response, status: int, code: str) -> None:
    assert response.status_code == status
    body = response.json()
    assert set(body) == ERROR_KEYS and set(body["error"]) == ERROR_FIELDS
    assert body["error"]["code"] == code and isinstance(body["error"]["details"], list)


def test_health(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200 and response.json() == {"status": "ok", "version": __version__}


def test_upload_analyze_full_contract(client: TestClient) -> None:
    response = client.post("/api/analyze", files={"file": ("2026113000-45004.csv", CSV_45004, "text/csv")}, data={"wind_unit": "kt", "format": "svg"})
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["schema_version"] == "1.1"
    assert body["source"]["kind"] == "upload" and body["source"]["station_id"] == "45004" and body["source"]["nominal_time_utc"] == "2026-11-30T00:00:00Z"
    assert body["source"]["lat"] == 22.3119 and body["source"]["lon"] == 114.1728
    assert body["parcels"]["sb"]["cape"]["value"] == pytest.approx(0.0)
    assert body["wind"]["bulk_shear_6km"]["magnitude"]["unit"] == "m/s"
    assert body["options"]["virtual_correction"] is True
    assert [f["id"] for f in body["figures"]] == ["skewt", "hodograph", "wind_profile", "indices_table"]
    assert all(f["format"] == "svg" and f["url"].startswith("/api/figures/") for f in body["figures"])
    assert all(v["status"] == "ok" for v in body["levels"]["surface"].values())
    assert "wind_missing" in [w["code"] for w in client.post("/api/analyze", files={"file": ("a.csv", CSV_48839)}).json()["warnings"]]


def test_upload_warns_when_cjk_font_missing(client: TestClient, force_font) -> None:
    """DEC-55：无 CJK 字体且 lang=zh 时响应 warnings 含 cjk_font_missing；lang=en 或字体可用时不含。"""

    def codes(body: dict) -> list[str]:
        return [warning["code"] for warning in body["warnings"]]

    force_font("DejaVu Sans", False)
    assert "cjk_font_missing" in codes(client.post("/api/analyze", files={"file": ("a.csv", CSV_48839)}).json())
    assert "cjk_font_missing" not in codes(client.post("/api/analyze", files={"file": ("a.csv", CSV_48839)}, data={"lang": "en"}).json())
    force_font(style.resolve_font().family, True)
    assert "cjk_font_missing" not in codes(client.post("/api/analyze", files={"file": ("a.csv", CSV_48839)}).json())


def test_upload_options(client: TestClient) -> None:
    response = client.post(
        "/api/analyze",
        files={"file": ("48839.csv", CSV_48839)},
        data={"station_name": "自定义", "elev_m": "56", "virtual_correction": "false", "storm_motion": "1.5,-2.5", "nominal_time_utc": WHEN, "pwat_top": "400"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["source"]["station_name"] == "自定义" and body["ground"] == {"elev_m": 56.0, "source": "override", "note": None}
    assert body["options"]["storm_motion"] == "user" and body["options"]["virtual_correction"] is False
    assert body["parcels"]["sb"]["cape"]["value"] == pytest.approx(398.8, abs=2.0)
    assert body["indices"]["pwat"]["value"] < 47.8


def test_figure_endpoints(client: TestClient) -> None:
    body = client.post("/api/analyze", files={"file": ("45004.csv", CSV_45004)}).json()
    url = body["figures"][0]["url"]
    png = client.get(url)
    assert png.status_code == 200 and png.headers["content-type"] == "image/png" and png.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert png.headers["cache-control"] == "no-store"
    assert client.get(url, params={"lang": "en", "wind_unit": "kt", "dpi": "72"}).status_code == 200
    svg = client.get(url.replace(".png", ".svg"))
    assert svg.status_code == 200 and svg.headers["content-type"] == "image/svg+xml" and svg.content.lstrip().startswith(b"<?xml")
    assert client.get(url.replace(".png", ".pdf")).headers["content-type"] == "application/pdf"
    key = url.split("/")[3]
    _assert_error(client.get(f"/api/figures/{key}/nope.png"), 404, "figure_not_found")
    _assert_error(client.get(f"/api/figures/{key}/skewt.gif"), 404, "figure_not_found")
    _assert_error(client.get("/api/figures/unknown/skewt.png"), 404, "cache_expired")
    _assert_error(client.get(url, params={"lang": "fr"}), 422, "invalid_option")


def test_upload_errors(client: TestClient) -> None:
    _assert_error(client.post("/api/analyze"), 400, "missing_file")
    _assert_error(client.post("/api/analyze", files={"file": ("bad.csv", b"time,longitude\n1,2\n")}), 422, "data_validation")
    rows = read_rows(SAMPLE_DIR / "2026113000-48839.csv")
    rows[2][rows[0].index("temperature_C")] = "abc"
    _assert_error(client.post("/api/analyze", files={"file": ("bad.csv", to_csv(rows))}), 422, "data_validation")
    _assert_error(client.post("/api/analyze", files={"file": ("a.csv", CSV_48839)}, data={"wind_unit": "mph"}), 422, "invalid_option")
    invalid = client.post("/api/analyze", files={"file": ("a.csv", CSV_48839)}, data={"dpi": "abc"})
    _assert_error(invalid, 422, "invalid_option")
    assert invalid.json()["error"]["details"] == ["dpi"]
    _assert_error(client.post("/api/analyze", files={"file": ("a.csv", CSV_48839)}, data={"storm_motion": "1,2,3"}), 422, "invalid_option")
    too_large = b"time,longitude\n" + b"2026-01-01 00:00:00,1.0\n" * 900000
    _assert_error(client.post("/api/analyze", files={"file": ("big.csv", too_large)}), 413, "payload_too_large")


def test_cache_expiry() -> None:
    short = make_client(ttl=0.01)
    url = short.post("/api/analyze", files={"file": ("45004.csv", CSV_45004)}).json()["figures"][0]["url"]
    assert short.get(url).status_code == 200
    time.sleep(0.02)
    _assert_error(short.get(url), 404, "cache_expired")


def test_stations_endpoint(client: TestClient) -> None:
    response = client.get("/api/stations", params={"datetime": WHEN})
    assert response.status_code == 200
    assert [s["station_id"] for s in response.json()] == ["45004", "48839"]
    assert response.json()[1] == {"station_id": "48839", "name": "Bach Longvi, Vietnam", "lat": 20.13, "lon": 107.72, "src": "FM35"}
    _assert_error(client.get("/api/stations"), 422, "invalid_datetime")
    _assert_error(client.get("/api/stations", params={"datetime": "yesterday"}), 422, "invalid_datetime")


def test_online_sounding(client: TestClient) -> None:
    response = client.get("/api/soundings/45004", params={"datetime": WHEN, "src": "BUFR"})
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == {
        "kind": "wyoming", "station_id": "45004", "station_name": "KOWLOON (45004-0)", "src": "BUFR",
        "lat": 22.3119, "lon": 114.1728,
        "nominal_time_utc": "2026-11-30T00:00:00Z", "launch_time_utc": "2026-11-29T23:20:11Z",
    }
    assert client.get(body["figures"][1]["url"]).status_code == 200
    assert client.get("/api/soundings/48839", params={"datetime": WHEN}).json()["source"]["src"] == "FM35"
    _assert_error(client.get("/api/soundings/45004"), 422, "invalid_datetime")
    _assert_error(client.get("/api/soundings/45004", params={"datetime": WHEN, "src": "FM36"}), 422, "invalid_option")
    _assert_error(client.get("/api/soundings/45004", params={"datetime": WHEN, "parcel": "xx"}), 422, "invalid_option")


def test_online_src_inferred_without_station_list() -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        request.read()
        paths.append(request.url.path)
        assert not request.url.path.endswith("sounding_json"), "在线分析不得请求站点列表（DEC-47/48）"
        return httpx.Response(200, content=CSV_45004 if request.url.params.get("id") == "45004" else CSV_48839)

    client = TestClient(create_app(WyomingClient(transport=httpx.MockTransport(handler), sleep=lambda _s: None)))
    assert client.get("/api/soundings/45004", params={"datetime": WHEN}).json()["source"]["src"] == "BUFR"
    assert client.get("/api/soundings/48839", params={"datetime": WHEN}).json()["source"]["src"] == "FM35"
    assert client.get("/api/soundings/45004", params={"datetime": WHEN, "src": "FM35"}).json()["source"]["src"] == "FM35"
    assert paths == ["/wsgi/sounding"] * 3


def _offline_handler(request: httpx.Request) -> httpx.Response:
    raise AssertionError(f"该端点不得访问网络：{request.url.path}")


def _snapshot_client(snapshot_path: Path | None) -> TestClient:
    return TestClient(create_app(WyomingClient(transport=httpx.MockTransport(make_handler())), snapshot_path=snapshot_path))


def test_stations_snapshot_offline(tmp_path: Path) -> None:
    recorded = TestClient(create_app(WyomingClient(transport=httpx.MockTransport(_offline_handler)), snapshot_path=REFERENCE_DIR / "2026113000-stations.json"))
    body = recorded.get("/api/stations/snapshot").json()
    assert body == {
        "snapshot_datetime": "2026-11-30 00:00:00",
        "station_count": 2,
        "stations": [
            {"station_id": "45004", "name": "Kowloon, Hong Kong, China", "lat": 22.31153, "lon": 114.17274, "src": "BUFR"},
            {"station_id": "48839", "name": "Bach Longvi, Vietnam", "lat": 20.13, "lon": 107.72, "src": "FM35"},
        ],
    }
    vendored = TestClient(create_app(WyomingClient(transport=httpx.MockTransport(_offline_handler)))).get("/api/stations/snapshot").json()
    assert vendored["snapshot_datetime"] == "2026-12-01 00:00:00" and vendored["station_count"] == 585 == len(vendored["stations"])
    ids = [s["station_id"] for s in vendored["stations"]]
    assert ids == sorted(ids) and len(set(ids)) == 585 and "93417" in ids and "9ZT9" in ids
    assert {s["station_id"]: s["name"] for s in vendored["stations"]}["56187"] == "Wenjiang, China"
    missing = TestClient(create_app(WyomingClient(transport=httpx.MockTransport(_offline_handler)), snapshot_path=tmp_path / "nope.json"))
    _assert_error(missing.get("/api/stations/snapshot"), 404, "snapshot_not_found")


def test_stations_snapshot_check(tmp_path: Path) -> None:
    entries = [
        {"stationid": "48839", "name": "Bach Longvi, Vietnam", "lat": 20.13, "lon": 107.72, "src": "BUFR"},
        {"stationid": "45004", "name": "Kowloon, Hong Kong, China", "lat": 22.3119, "lon": 114.1728, "src": "BUFR"},
        {"stationid": "00001", "name": "Old Station", "lat": 1.0, "lon": 2.0, "src": "FM35"},
    ]

    def write(name: str, stations: list[dict]) -> Path:
        path = tmp_path / name
        path.write_text(json.dumps({"datetime": "2026-11-29 00:00:00", "stations": stations}), encoding="utf-8")
        return path

    client = _snapshot_client(write("snapshot.json", entries))
    response = client.get("/api/stations/snapshot/check", params={"datetime": WHEN})
    assert response.status_code == 200
    assert response.json() == {
        "snapshot_datetime": "2026-11-29 00:00:00", "live_datetime": WHEN, "snapshot_count": 3, "live_count": 2,
        "added": [],
        "missing": [{"station_id": "00001", "name": "Old Station", "lat": 1.0, "lon": 2.0, "src": "FM35"}],
        "changed": [
            {
                "station_id": "45004",
                "snapshot": {"name": "Kowloon, Hong Kong, China", "lat": 22.3119, "lon": 114.1728},
                "live": {"name": "Kowloon, Hong Kong, China", "lat": 22.31153, "lon": 114.17274},
            }
        ],
    }
    fewer = _snapshot_client(write("fewer.json", entries[1:2])).get("/api/stations/snapshot/check", params={"datetime": WHEN}).json()
    assert [s["station_id"] for s in fewer["added"]] == ["48839"] and fewer["missing"] == [] and [c["station_id"] for c in fewer["changed"]] == ["45004"]
    fresh = _snapshot_client(write("fresh.json", entries[:2])).get("/api/stations/snapshot/check", params={"datetime": WHEN}).json()
    assert fresh["added"] == [] and fresh["missing"] == [] and [c["station_id"] for c in fresh["changed"]] == ["45004"]
    _assert_error(client.get("/api/stations/snapshot/check"), 422, "invalid_datetime")
    _assert_error(_snapshot_client(tmp_path / "nope.json").get("/api/stations/snapshot/check", params={"datetime": WHEN}), 404, "snapshot_not_found")


def test_stations_snapshot_live(tmp_path: Path) -> None:
    client = _snapshot_client(tmp_path / "nope.json")
    response = client.get("/api/stations/snapshot/live", params={"datetime": WHEN})
    assert response.status_code == 200 and response.content == STATIONS_JSON
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["content-disposition"] == 'attachment; filename="wyoming-stations.json"'
    assert response.headers["cache-control"] == "no-store"
    _assert_error(client.get("/api/stations/snapshot/live"), 422, "invalid_datetime")


@pytest.mark.parametrize(
    ("upstream", "status", "code"),
    [
        (httpx.Response(404, text="Unable to retrieve the data"), 404, "sounding_not_found"),
        (httpx.Response(400, text="Unable to retrieve the data"), 404, "sounding_not_found"),
        (httpx.Response(503), 503, "source_rate_limited"),
        (httpx.ReadTimeout("slow"), 504, "source_timeout"),
        (httpx.ConnectError("refused"), 502, "source_unreachable"),
        (httpx.Response(200, text="<html/>"), 502, "source_unreachable"),
    ],
)
def test_online_errors(upstream: httpx.Response | Exception, status: int, code: str) -> None:
    scoped = make_client({"99999": upstream})
    _assert_error(scoped.get("/api/soundings/99999", params={"datetime": WHEN}), status, code)


def test_unknown_route(client: TestClient) -> None:
    _assert_error(client.get("/api/nothing"), 404, "not_found")
    _assert_error(client.get("/api/health/x"), 404, "not_found")


def test_concurrent_renders(client: TestClient) -> None:
    body = client.post("/api/analyze", files={"file": ("45004.csv", CSV_45004)}).json()
    url = body["figures"][0]["url"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.get(url), range(2)))
    assert [r.status_code for r in results] == [200, 200]
    assert all(r.content.startswith(b"\x89PNG") for r in results)


def test_openapi_and_docs(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert set(paths) == {
        "/api/health", "/api/analyze", "/api/figures/{cache_key}/{figure_name}", "/api/stations", "/api/soundings/{station_id}",
        "/api/stations/snapshot", "/api/stations/snapshot/live", "/api/stations/snapshot/check",
    }
    assert "multipart/form-data" in json.dumps(client.get("/openapi.json").json()["paths"]["/api/analyze"])


def test_parse_request_options() -> None:
    defaults = parse_request_options({})
    assert defaults.display.wind_unit == "m/s" and defaults.analysis.storm_motion == "bunkers_rm"
    assert defaults.station_id is None and defaults.elev_m is None and not defaults.has("lang")
    parsed = parse_request_options({"lang": "en", "show_wetbulb": "true", "virtual_correction": "0", "storm_motion": "1.5,-2.5", "nominal_time_utc": WHEN, "dpi": " 72 "})
    assert parsed.display.lang == "en" and parsed.display.show_wetbulb and parsed.display.dpi == 72
    assert parsed.has("lang") and parsed.analysis.storm_motion == "user" and parsed.analysis.storm_motion_u == 1.5
    assert parsed.nominal_time_utc is not None and parsed.nominal_time_utc.year == 2026
    for key, value in (("wind_unit", "mph"), ("lang", "fr"), ("dpi", "1.5"), ("show_wetbulb", "maybe"), ("storm_motion", "user"), ("nominal_time_utc", "2026/01/01")):
        with pytest.raises(OptionError):
            parse_request_options({key: value})
