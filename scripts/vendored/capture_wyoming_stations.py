"""采集 Wyoming 站点列表原件，作为 vendored 快照（01 第 4.5 节；DEC-48）。

开发工具，不属于 CLI 子命令。只发 1 次 GET（503/5xx 按 AGENTS.md 第 11 节退避，总次数 ≤ 4）；
写出原件后打印 sha256、站数与 src 分布，供回填 01 第 4.5 节与 tests/test_fixtures_integrity.py。
运行需用户授权网络访问。退出码：0 成功；2 用法或响应格式错误；3 上游失败。
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import NoReturn

import httpx

from aircloumn_analyze.io.sources.wyoming import (
    BASE_URL,
    RETRY_DELAYS_SECONDS,
    RETRY_STATUS_CODES,
    STATIONS_PATH,
    TIMEOUT_SECONDS,
    USER_AGENT,
    format_datetime,
)

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_SOURCE = 3
DEFAULT_OUT = Path(__file__).resolve().parents[2] / "stations_meta" / "wyoming" / "wyoming-stations.json"
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def _parse_datetime(text: str) -> dt.datetime:
    return dt.datetime.strptime(text, DATETIME_FORMAT)


def _fail(message: str, code: int) -> NoReturn:
    print(f"[error] {message}", file=sys.stderr)
    raise SystemExit(code)


def fetch_raw(when: dt.datetime, client: httpx.Client, sleep=time.sleep) -> bytes:
    attempts = len(RETRY_DELAYS_SECONDS) + 1
    for attempt in range(1, attempts + 1):
        try:
            response = client.get(BASE_URL + STATIONS_PATH, params={"datetime": format_datetime(when)}, headers={"Accept": "application/json"})
        except httpx.TimeoutException as exc:
            _fail(f"Wyoming 请求超时（>{TIMEOUT_SECONDS:g} s）：{exc}", EXIT_SOURCE)
        except httpx.HTTPError as exc:
            _fail(f"无法连接 Wyoming：{exc}", EXIT_SOURCE)
        if response.status_code in RETRY_STATUS_CODES:
            if attempt < attempts:
                print(f"[warn] HTTP {response.status_code}，{RETRY_DELAYS_SECONDS[attempt - 1]:g} s 后重试（{attempt}/{attempts - 1}）", file=sys.stderr)
                sleep(RETRY_DELAYS_SECONDS[attempt - 1])
                continue
            _fail(f"Wyoming 返回 {response.status_code}，重试 {attempts - 1} 次后仍失败", EXIT_SOURCE)
        if response.status_code >= 400:
            _fail(f"Wyoming 返回 {response.status_code}：{response.text.strip()[:120]}", EXIT_SOURCE)
        return response.content
    _fail("未收到响应", EXIT_SOURCE)


def summarize(body: bytes) -> tuple[str, int, dict[str, int], int]:
    try:
        data = json.loads(body.decode("utf-8"))
        stations = data["stations"]
        listed = data["datetime"] if isinstance(data["datetime"], str) else ""
        if not isinstance(stations, list):
            raise TypeError("stations 不是列表")
    except (ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
        _fail(f"响应不是站点列表 JSON：{exc}", EXIT_USAGE)
    src_counts = Counter(str(item.get("src", "")) for item in stations if isinstance(item, dict))
    numeric = sum(1 for item in stations if isinstance(item, dict) and str(item.get("stationid", "")).isdigit() and len(str(item.get("stationid", ""))) == 5)
    return listed, len(stations), dict(sorted(src_counts.items())), numeric


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="采集 Wyoming 站点列表原件（1 次请求）并写出快照")
    parser.add_argument("--datetime", required=True, help='UTC 时次 "YYYY-MM-DD HH:00:00"')
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help=f"输出路径（默认 {DEFAULT_OUT}）")
    args = parser.parse_args(argv)
    try:
        when = _parse_datetime(args.datetime)
    except ValueError:
        parser.error(f"--datetime {args.datetime!r} 不符合 {DATETIME_FORMAT}")
        return EXIT_USAGE
    fetched_utc = dt.datetime.now(dt.UTC).replace(microsecond=0)
    with httpx.Client(timeout=TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT}) as client:
        body = fetch_raw(when, client)
    listed, count, src_counts, numeric = summarize(body)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(body)
    digest = hashlib.sha256(body).hexdigest()
    print(f"输出：{args.out}", file=sys.stderr)
    print(f"请求时次（UTC）：{when:{DATETIME_FORMAT}}；列表时次：{listed}；采集时刻（UTC）：{fetched_utc:{DATETIME_FORMAT}}")
    print(f"站数：{count}（五位数字站号 {numeric}）；src 分布：{src_counts}")
    print(f"大小：{len(body)} B；sha256：{digest}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
