"""api.static：静态前端资源与契约引用（06 第 2.6 节）。"""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

from fastapi.testclient import TestClient

from aircloumn_analyze.api.app import create_app
from aircloumn_analyze.api.static import WEB_DIR

API_REFERENCES = ("/api/analyze", "/api/stations/snapshot/check", "/api/stations/snapshot/live", "/api/stations/snapshot", "/api/soundings/", "/api/health")


class _IndexParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.scripts: list[str] = []
        self.styles: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key: value for key, value in attrs if value is not None}
        if tag == "script" and attributes.get("src"):
            self.scripts.append(attributes["src"])
        if tag == "link" and attributes.get("rel") == "stylesheet":
            self.styles.append(attributes["href"])
        if "id" in attributes:
            self.ids.add(attributes["id"])


def test_index_html_references_static_assets_and_api() -> None:
    parser = _IndexParser()
    parser.feed((WEB_DIR / "index.html").read_text(encoding="utf-8"))
    assert parser.scripts == ["/static/app.js"]
    assert parser.styles == ["/static/style.css"]
    assert {"upload-form", "online-form", "result-card", "error-box", "figures", "tables", "station-list"} <= parser.ids
    script = (WEB_DIR / "app.js").read_text(encoding="utf-8")
    for reference in API_REFERENCES:
        assert reference in script
    assert "cdn." not in script and "http://" not in script and "https://" not in script


def test_static_routes() -> None:
    client = TestClient(create_app())
    index = client.get("/")
    assert index.status_code == 200 and index.headers["content-type"].startswith("text/html")
    assert "aircloumn-analyze" in index.text
    for name, content_type in (("app.js", "text/javascript"), ("style.css", "text/css")):
        response = client.get(f"/static/{name}")
        assert response.status_code == 200 and response.headers["content-type"].startswith(content_type)
    missing = client.get("/static/nope.css")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"
    assert client.get("/api/health").status_code == 200
    assert len(client.get("/openapi.json").json()["paths"]) == 8


def test_web_assets_are_packaged() -> None:
    from importlib.util import find_spec

    spec = find_spec("aircloumn_analyze.web")
    assert spec is not None and Path(spec.origin or "").parent == WEB_DIR
    assert (WEB_DIR / "index.html").exists() and (WEB_DIR / "app.js").exists() and (WEB_DIR / "style.css").exists()
