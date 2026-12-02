"""cli.commands.fetch：从 Wyoming 在线拉取（05 第 3 节）。"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from aircloumn_analyze.cli.commands import EXIT_OK, UsageError
from aircloumn_analyze.cli.commands.analyze import (
    _print_summary,
    add_common_options,
    add_output_options,
    build_analysis_options,
    build_display_config,
    write_outputs,
)
from aircloumn_analyze.core import model
from aircloumn_analyze.core.analyze import analyze
from aircloumn_analyze.io import load_sounding
from aircloumn_analyze.io.sources.wyoming import WyomingClient, parse_datetime
from aircloumn_analyze.render import with_font_warning

SRC_CHOICES = ("UNKNOWN", "BUFR", "FM35")


def _utc_now() -> dt.datetime:
    return dt.datetime.now(tz=dt.timezone.utc).replace(tzinfo=None)


def add_fetch_parser(subparsers) -> None:
    parser: argparse.ArgumentParser = subparsers.add_parser(
        "fetch",
        help="从 Wyoming 在线拉取探空 CSV（子命令 list-stations 列出站点）",
        description="从 Wyoming 在线拉取探空 CSV；选项须写在 fetch 之后、子命令之前",
    )
    parser.add_argument("--station", help="五位 WMO 站号（拉取 CSV 时必填）")
    parser.add_argument("--datetime", dest="datetime", help='UTC 名义时次 "YYYY-MM-DD HH:00:00"（默认当天 00:00）')
    parser.add_argument("--src", choices=SRC_CHOICES, default="UNKNOWN", help="数据源类型（默认 UNKNOWN）")
    parser.add_argument("--out", help="CSV 保存路径（默认 <YYYYMMDDHH>-<站号>.csv，当前目录）")
    parser.add_argument("--analyze", action="store_true", help="拉取后立即分析并输出产物")
    parser.add_argument("--out-dir", default="./outputs", help="--analyze 的输出目录（默认 ./outputs）")
    parser.add_argument("--json-stdout", action="store_true", help="--analyze 时把 AnalysisResult JSON 写到 stdout")
    add_output_options(parser)
    add_common_options(parser)
    parser.set_defaults(func=run_fetch)

    sub = parser.add_subparsers(dest="fetch_command", metavar="<fetch-command>")
    listing: argparse.ArgumentParser = sub.add_parser("list-stations", help="列出该时次可用站点")
    listing.add_argument("--datetime", help='UTC 名义时次 "YYYY-MM-DD HH:00:00"（默认当天 00:00）')
    listing.add_argument("--json", action="store_true", help="以 JSON 输出")
    listing.set_defaults(func=run_list_stations)


def _when(args: argparse.Namespace) -> dt.datetime:
    text = getattr(args, "datetime", None)
    if text is None or text == "":
        return _utc_now().replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        return parse_datetime(text)
    except ValueError as exc:
        raise UsageError(f"--datetime {text!r} 不符合 'YYYY-MM-DD HH:00:00'") from exc


def _client() -> WyomingClient:
    return WyomingClient()


def run_fetch(args: argparse.Namespace) -> int:
    if args.fetch_command == "list_stations":
        return run_list_stations(args)
    if not args.station:
        raise UsageError("fetch 需要 --station <站号>（或使用 fetch list-stations）")
    when = _when(args)
    with _client() as client:
        data = client.fetch_csv(args.station, when, args.src)
        pinned: model.SrcType | None = args.src if args.src != "UNKNOWN" else None
    target = Path(args.out) if args.out else Path(f"{when:%Y%m%d%H}-{args.station}.csv")
    target.write_bytes(data)
    print(f"输出：{target}", file=sys.stderr)
    if not args.analyze:
        return EXIT_OK

    sounding = load_sounding(
        data,
        station_id=args.station,
        nominal_time_utc=when,
        elev_override_m=None,
        source_kind="wyoming",
        src=pinned,
        infer_src=pinned is None,
    )
    result = analyze(sounding, build_analysis_options(args))
    display = build_display_config(args)
    result = with_font_warning(result, display)
    for warning in result.warnings:
        print(f"[warn] {warning.code}: {warning.message}", file=sys.stderr)
    written: list[Path] = []
    if not (args.no_figures and args.no_json):
        written = write_outputs(sounding, result, display, Path(args.out_dir), None if args.no_figures else args.figure, not args.no_json)
    if args.json_stdout:
        sys.stdout.write(result.to_json() + "\n")
    else:
        _print_summary(result, display, display.lang)
    for path in written:
        print(f"输出：{path}", file=sys.stderr)
    return EXIT_OK


def run_list_stations(args: argparse.Namespace) -> int:
    when = _when(args)
    with _client() as client:
        stations = client.list_stations(when)
    if args.json:
        sys.stdout.write(json.dumps([entry.__dict__ for entry in stations], ensure_ascii=False, indent=2) + "\n")
        return EXIT_OK
    print("\t".join(("station_id", "name", "lat", "lon", "src")))
    for entry in stations:
        print(f"{entry.station_id}\t{entry.name}\t{entry.lat:g}\t{entry.lon:g}\t{entry.src}")
    print(f"{len(stations)} stations · {when:%Y-%m-%d %H:%M} UTC", file=sys.stderr)
    return EXIT_OK
