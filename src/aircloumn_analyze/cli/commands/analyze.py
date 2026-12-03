"""cli.commands.analyze：分析离线 CSV（05 第 2 节）。"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

import matplotlib.pyplot as plt

from aircloumn_analyze.cli.commands import EXIT_OK, UsageError
from aircloumn_analyze.core.analyze import analyze
from aircloumn_analyze.core.model import Sounding
from aircloumn_analyze.core.options import STORM_MOTIONS, AnalysisOptions
from aircloumn_analyze.core.result import FIGURE_IDS, AnalysisResult, Value
from aircloumn_analyze.io import infer_nominal_time, load_sounding
from aircloumn_analyze.render import figure_to_bytes, render_figure, with_font_warning
from aircloumn_analyze.render import format as fmt
from aircloumn_analyze.render.style import DisplayConfig

_LOGGER = logging.getLogger(__name__)
_NOMINAL_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def add_common_options(parser: argparse.ArgumentParser) -> None:
    """analyze 与 fetch --analyze 共用的显示/分析选项（05 第 2 节）。"""
    parser.add_argument("--wind-unit", choices=("m/s", "kt", "km/h"), default="m/s", help="显示风速单位（默认 m/s）")
    parser.add_argument("--height-unit", choices=("m", "ft"), default="m", help="高度单位（默认 m）")
    parser.add_argument("--barb", choices=("ms_20_4_2", "kt_50_10_5"), default="ms_20_4_2", help="风羽约定（默认 ms_20_4_2）")
    parser.add_argument("--lang", choices=("zh", "en"), default="zh", help="标签语言（默认 zh）")
    parser.add_argument("--dpi", type=int, default=150, help="位图分辨率（默认 150）")
    parser.add_argument("--parcel", choices=("sb", "ml", "mu"), default="sb", help="Skew-T 上绘制的气块（默认 sb）")
    parser.add_argument("--skewt-top-hpa", type=float, default=100.0, help="Skew-T 顶层（默认 100）")
    parser.add_argument("--hodograph-top-km", type=float, default=12.0, help="Hodograph / 风廓线顶层 AGL（默认 12）")
    parser.add_argument("--show-wetbulb", action="store_true", help="Skew-T 附加湿球廓线")
    parser.add_argument("--show-frostpoint", action="store_true", help="Skew-T 附加霜点廓线")
    parser.add_argument("--no-virtual-correction", action="store_true", help="关闭虚温订正")
    parser.add_argument("--ml-depth", type=float, default=100.0, help="ML 气块深度 hPa（默认 100）")
    parser.add_argument("--mu-depth", type=float, default=300.0, help="MU 气块搜索深度 hPa（默认 300）")
    parser.add_argument("--pwat-top", type=float, help="PWAT 上限 hPa（默认资料顶层）")
    parser.add_argument(
        "--storm-motion",
        default="bunkers_rm",
        help=f"SRH/SRW 所用的风暴运动：{', '.join(STORM_MOTIONS)}；用户向量写作 U,V（m/s）。默认 bunkers_rm",
    )


def add_output_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--format", choices=("png", "svg", "pdf"), default="png", help="图片格式（默认 png）")
    parser.add_argument("--figure", action="append", choices=FIGURE_IDS, help="只输出指定 figure_id，可重复；默认全部")
    parser.add_argument("--no-figures", action="store_true", help="不出图，只输出指标")
    parser.add_argument("--no-json", action="store_true", help="不写 *_indices.json")


def add_analyze_parser(subparsers) -> None:
    parser: argparse.ArgumentParser = subparsers.add_parser("analyze", help="分析 Wyoming CSV，输出图片与指标 JSON", description="分析 Wyoming 探空 CSV，输出图片与指标 JSON")
    parser.add_argument("csv", help="Wyoming CSV 路径；'-' 表示从 stdin 读取")
    parser.add_argument("--out", default="./outputs", help="输出目录（默认 ./outputs，不存在则创建）")
    add_output_options(parser)
    parser.add_argument("--json-stdout", action="store_true", help="把 AnalysisResult JSON 写到 stdout（不再打印摘要表）")
    parser.add_argument("--station-id", help="五位 WMO 站号（默认从文件名解析）")
    parser.add_argument("--nominal-time", help='UTC 名义时次 "YYYY-MM-DD HH:00:00"（默认从文件名解析）')
    parser.add_argument("--station-name", help="覆盖站名（默认取 IGRAv2 站表）")
    parser.add_argument("--elev", type=float, help="地面基准显式覆盖（米）")
    add_common_options(parser)
    parser.set_defaults(func=run_analyze)


def build_display_config(args: argparse.Namespace) -> DisplayConfig:
    return DisplayConfig(
        wind_unit=args.wind_unit,
        height_unit=args.height_unit,
        barb_preset=args.barb,
        lang=args.lang,
        dpi=args.dpi,
        figure_format=args.format,
        skewt_top_hpa=args.skewt_top_hpa,
        hodograph_top_km=args.hodograph_top_km,
        parcel_for_skewt=args.parcel,
        show_wetbulb=args.show_wetbulb,
        show_frostpoint=args.show_frostpoint,
    )


def build_analysis_options(args: argparse.Namespace) -> AnalysisOptions:
    motion = args.storm_motion
    user_u = user_v = None
    if motion not in STORM_MOTIONS:
        parts = motion.split(",")
        if len(parts) != 2:
            raise UsageError(f"--storm-motion {motion!r} 不是预设之一，也不是 U,V 形式")
        try:
            user_u, user_v = float(parts[0]), float(parts[1])
        except ValueError as exc:
            raise UsageError(f"--storm-motion {motion!r} 的 U,V 必须是数值") from exc
        motion = "user"
    return AnalysisOptions(
        virtual_correction=not args.no_virtual_correction,
        ml_depth_hpa=args.ml_depth,
        mu_depth_hpa=args.mu_depth,
        pwat_top_hpa=args.pwat_top,
        storm_motion=motion,
        storm_motion_u=user_u,
        storm_motion_v=user_v,
    )


def write_outputs(
    sounding: Sounding,
    result: AnalysisResult,
    display: DisplayConfig,
    out_dir: Path,
    figure_ids: list[str] | None,
    write_json: bool,
) -> list[Path]:
    """按 02 第 5 节命名写入产物；返回写入的路径。`figure_ids` 为 `None` 表示全部图，`[]` 表示不出图（DEC-59）；重复的 figure_id 去重保序。"""
    stem = output_stem(sounding)
    written: list[Path] = []
    out_dir.mkdir(parents=True, exist_ok=True)
    for figure_id in dict.fromkeys(FIGURE_IDS if figure_ids is None else figure_ids):
        fig = render_figure(figure_id, sounding, result, display)
        try:
            target = out_dir / f"{stem}_{figure_id}.{display.figure_format}"
            target.write_bytes(figure_to_bytes(fig, display.figure_format))
        finally:
            plt.close(fig)
        written.append(target)
    if write_json:
        json_path = out_dir / f"{stem}_indices.json"
        json_path.write_text(result.to_json() + "\n", encoding="utf-8")
        written.append(json_path)
    return written


def _parse_nominal_time(text: str | None) -> datetime | None:
    if text is None:
        return None
    try:
        return datetime.strptime(text, _NOMINAL_TIME_FORMAT)
    except ValueError as exc:
        raise UsageError(f"--nominal-time {text!r} 不符合 {_NOMINAL_TIME_FORMAT}") from exc


def _load(args: argparse.Namespace) -> Sounding:
    if args.csv == "-":
        data: bytes | Path = sys.stdin.buffer.read()
    else:
        data = Path(args.csv)
    try:
        return load_sounding(
            data,
            station_id=args.station_id,
            nominal_time_utc=_parse_nominal_time(args.nominal_time),
            station_name=args.station_name,
            elev_override_m=args.elev,
            source_kind="upload",
        )
    except FileNotFoundError as exc:
        raise UsageError(f"找不到文件 {args.csv}") from exc
    except OSError as exc:
        reason = "是目录" if Path(args.csv).is_dir() else f"无法读取（{exc.strerror or exc}）"
        raise UsageError(f"{args.csv} {reason}") from exc


def output_stem(sounding: Sounding) -> str:
    """02 第 5 节：<站号>_<YYYYMMDDHH>；名义时次缺失时由首行时间按就近 3 h 推断（DEC-46）。"""
    station = sounding.station_id or "unknown"
    stamp = sounding.nominal_time_utc if sounding.nominal_time_utc is not None else infer_nominal_time(sounding.launch_time_utc)
    return f"{station}_{stamp:%Y%m%d%H}"


def _summary_rows(result: AnalysisResult, display: DisplayConfig, lang: str) -> list[tuple[str, str, str, str, str]]:
    def row(group: str, name: str, value: Value, suffix: str, kind: str, decimals: int) -> tuple[str, str, str, str, str]:
        text, unit = fmt.describe(value, suffix, kind, display, decimals)
        return (fmt.label(lang, group), name, text, unit, value.status)

    rows: list[tuple[str, str, str, str, str]] = []
    for parcel, group in result.parcels.items():
        rows.append(row("thermodynamics", f"CAPE {parcel.upper()}", group.cape, "J/kg", fmt.KIND_SAME, 0))
        rows.append(row("thermodynamics", f"CIN {parcel.upper()}", group.cin, "J/kg", fmt.KIND_SAME, 0))
        rows.append(row("thermodynamics", f"LCL AGL {parcel.upper()}", group.lcl_z_agl, "", fmt.KIND_HEIGHT, 0))
        rows.append(row("thermodynamics", f"LI {parcel.upper()}", group.li, "K", fmt.KIND_SAME, 1))
    indices = result.indices
    for name, value, suffix, decimals in (
        ("Showalter", indices.showalter, "K", 1), ("K", indices.k_index, "K", 1), ("TT", indices.total_totals, "K", 1),
        ("SWEAT", indices.sweat_index, "", 1), ("PWAT", indices.pwat, "mm", 1), ("DCAPE", indices.dcape, "J/kg", 0),
    ):
        rows.append(row("thermodynamics", name, value, suffix, fmt.KIND_SAME, decimals))
    wind = result.wind
    for name, vector in (("0–1", wind.bulk_shear_1km), ("0–3", wind.bulk_shear_3km), ("0–6", wind.bulk_shear_6km), ("0–8", wind.bulk_shear_8km)):
        rows.append(row("wind_group", f"bulk shear {name} km", vector.magnitude, "", fmt.KIND_WIND, 1))
    for name, values in (("0–1", wind.srh_1km), ("0–3", wind.srh_3km)):
        rows.append(row("wind_group", f"SRH {name} km", values.total, "m²/s²", fmt.KIND_SAME, 0))
    rows.append(row("wind_group", "bulk shear effective", wind.bulk_shear_effective.magnitude, "", fmt.KIND_WIND, 1))
    rows.append(row("wind_group", "critical angle", wind.critical_angle, "°", fmt.KIND_SAME, 0))
    return rows


def _print_summary(result: AnalysisResult, display: DisplayConfig, lang: str) -> None:
    headers = (fmt.label(lang, "group"), fmt.label(lang, "index"), "", fmt.label(lang, "unit"), "status")
    rows = _summary_rows(result, display, lang)
    table = [headers, *rows]
    widths = [max(len(str(r[i])) for r in table) for i in range(5)]
    for number, r in enumerate(table):
        print("  ".join(str(cell).ljust(widths[i]) if i != 2 else str(cell).rjust(widths[i]) for i, cell in enumerate(r)))
        if number == 0:
            print("  ".join("-" * w for w in widths))


def run_analyze(args: argparse.Namespace) -> int:
    sounding = _load(args)
    options = build_analysis_options(args)
    display = build_display_config(args)
    result = analyze(sounding, options)
    result = with_font_warning(result, display)
    for warning in result.warnings:
        print(f"[warn] {warning.code}: {warning.message}", file=sys.stderr)

    written: list[Path] = []
    if not (args.no_figures and args.no_json):
        written = write_outputs(sounding, result, display, Path(args.out), [] if args.no_figures else args.figure, not args.no_json)
    if args.json_stdout:
        sys.stdout.write(result.to_json() + "\n")
    else:
        _print_summary(result, display, display.lang)
    for path in written:
        print(f"输出：{path}", file=sys.stderr)
    _LOGGER.info("完成：%s", output_stem(sounding))
    return EXIT_OK
