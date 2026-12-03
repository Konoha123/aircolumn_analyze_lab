"""cli：fetch / fetch list-stations（05 第 3 节）；用录制响应，不访问网络。"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from aircloumn_analyze.cli.commands import fetch as fetch_cmd
from aircloumn_analyze.io.sources.wyoming import WyomingClient
from tests.conftest import REFERENCE_DIR, SAMPLE_DIR

WHEN = "2026-11-30 00:00:00"
CSV_45004 = (SAMPLE_DIR / "2026113000-45004.csv").read_bytes()
STATIONS_JSON = (REFERENCE_DIR / "2026113000-stations.json").read_bytes()


def _install(monkeypatch: pytest.MonkeyPatch, responses: dict[str, list[httpx.Response]]) -> list[httpx.Request]:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        request.read()
        requests.append(request)
        queue = responses[request.url.path]
        return queue.pop(0) if len(queue) > 1 else queue[0]

    client = WyomingClient(transport=httpx.MockTransport(handler), sleep=lambda _s: None)
    monkeypatch.setattr(fetch_cmd, "_client", lambda: client)
    return requests


@pytest.fixture
def online(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    return _install(
        monkeypatch,
        {
            "/wsgi/sounding": [httpx.Response(200, content=CSV_45004, headers={"Content-Type": "text/csv"})],
            "/cgi-bin/sounding_json": [httpx.Response(200, content=STATIONS_JSON)],
        },
    )


def test_fetch_saves_csv(tmp_path: Path, online, capsys) -> None:
    target = tmp_path / "x.csv"
    from aircloumn_analyze.cli.main import main

    assert main(["fetch", "--station", "45004", "--datetime", WHEN, "--out", str(target)]) == 0
    assert target.read_bytes() == CSV_45004
    captured = capsys.readouterr()
    assert "输出：" in captured.err
    request = online[0]
    assert "id=45004" in str(request.url) and "src=UNKNOWN" in str(request.url)


def test_fetch_analyze_uses_wyoming_source(tmp_path: Path, online, capsys) -> None:
    from aircloumn_analyze.cli.main import main

    code = main(
        [
            "fetch", "--station", "45004", "--datetime", WHEN, "--out", str(tmp_path / "y.csv"), "--analyze",
            "--out-dir", str(tmp_path / "out"), "--no-figures", "--json-stdout", "--dpi", "72",
        ]
    )
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    assert data["source"] == {
        "kind": "wyoming", "station_id": "45004", "station_name": "KOWLOON (45004-0)", "src": "BUFR",
        "lat": 22.3119, "lon": 114.1728,
        "nominal_time_utc": "2026-11-30T00:00:00Z", "launch_time_utc": "2026-11-29T23:20:11Z",
    }
    assert sorted(path.name for path in (tmp_path / "out").iterdir()) == ["45004_2026113000_indices.json"]
    paths = [r.url.path for r in online]
    assert paths.count("/wsgi/sounding") == 1 and paths.count("/cgi-bin/sounding_json") == 0


def test_fetch_analyze_pinned_src_wins(tmp_path: Path, online, capsys) -> None:
    from aircloumn_analyze.cli.main import main

    code = main(["fetch", "--station", "45004", "--datetime", WHEN, "--src", "FM35", "--out", str(tmp_path / "y.csv"), "--analyze", "--no-figures", "--json-stdout"])
    assert code == 0
    assert json.loads(capsys.readouterr().out)["source"]["src"] == "FM35"


def test_fetch_default_filename_and_today(tmp_path: Path, online, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    from aircloumn_analyze.cli.main import main

    monkeypatch.chdir(tmp_path)
    assert main(["fetch", "--station", "45004"]) == 0
    files = sorted(p.name for p in tmp_path.iterdir())
    assert len(files) == 1 and files[0].endswith("-45004.csv") and len(files[0]) == len("2026113000-45004.csv")
    capsys.readouterr()


def test_fetch_without_station_is_usage_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    from aircloumn_analyze.cli.main import main

    _install(monkeypatch, {"/wsgi/sounding": [httpx.Response(200, content=CSV_45004)], "/cgi-bin/sounding_json": [httpx.Response(200, content=STATIONS_JSON)]})
    assert main(["fetch"]) == 2
    assert main(["fetch", "--station", "45004", "--datetime", "2026/11/30"]) == 2
    assert main(["fetch", "--station", "45004", "--src", "BUFR", "--datetime", WHEN, "--out", str(tmp_path / "z.csv")]) == 0
    assert "需要 --station" in capsys.readouterr().err


def test_fetch_not_found_is_source_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    from aircloumn_analyze.cli.main import main

    _install(monkeypatch, {"/wsgi/sounding": [httpx.Response(404, text="Unable to retrieve the data for 48839 at 2026-11-30 00:00:00.\n")], "/cgi-bin/sounding_json": [httpx.Response(200, content=STATIONS_JSON)]})
    assert main(["fetch", "--station", "48839", "--datetime", WHEN, "--out", str(tmp_path / "n.csv")]) == 3
    assert "Unable to retrieve" in capsys.readouterr().err


def test_fetch_rate_limited_is_source_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from aircloumn_analyze.cli.main import main

    requests = _install(monkeypatch, {"/wsgi/sounding": [httpx.Response(503)], "/cgi-bin/sounding_json": [httpx.Response(200, content=STATIONS_JSON)]})
    assert main(["fetch", "--station", "45004", "--datetime", WHEN, "--out", str(tmp_path / "r.csv")]) == 3
    assert len(requests) == 4


def test_list_stations(online, capsys) -> None:
    from aircloumn_analyze.cli.main import main

    assert main(["fetch", "list-stations", "--datetime", WHEN]) == 0
    captured = capsys.readouterr()
    assert captured.out.splitlines()[0].startswith("station_id\tname\t")
    assert "45004\tKowloon, Hong Kong, China\t22.3115\t114.173\tBUFR" in captured.out
    assert "2 stations" in captured.err
    assert main(["fetch", "list-stations", "--datetime", WHEN, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert [d["station_id"] for d in data] == ["45004", "48839"] and data[1]["src"] == "FM35"
