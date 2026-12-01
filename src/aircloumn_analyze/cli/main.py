"""cli：命令行接口，薄适配层（05）。"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence

from aircloumn_analyze import __version__
from aircloumn_analyze.cli.commands import EXIT_OK, EXIT_SOURCE, EXIT_UNEXPECTED, EXIT_USAGE_OR_DATA, UsageError
from aircloumn_analyze.cli.commands.analyze import add_analyze_parser
from aircloumn_analyze.cli.commands.fetch import add_fetch_parser
from aircloumn_analyze.core.model import DataValidationError, SoundingError

LOG_FORMAT = "[%(levelname)s] %(message)s"
LOG_LEVELS: dict[str, int] = {"debug": logging.DEBUG, "info": logging.INFO, "warning": logging.WARNING, "error": logging.ERROR}


class _ExitOk(Exception):
    """--help / --version 打印后正常退出（退出码 0）。"""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise UsageError(message)

    def exit(self, status: int = 0, message: str | None = None) -> None:
        if status == 0:
            raise _ExitOk
        raise UsageError((message or "").strip())


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="aircloumn-analyze", description="基于 Wyoming 探空 CSV 计算气象指标并绘制图表")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--log-level", choices=("debug", "info", "warning", "error"), default="warning", help="日志级别（写 stderr）")
    subparsers = parser.add_subparsers(dest="command", metavar="<command>")
    add_analyze_parser(subparsers)
    add_fetch_parser(subparsers)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        if args.command is None:
            parser.print_help()
            return EXIT_USAGE_OR_DATA
        logging.basicConfig(level=LOG_LEVELS[args.log_level], format=LOG_FORMAT, stream=sys.stderr)
        return args.func(args)
    except _ExitOk:
        return EXIT_OK
    except UsageError as exc:
        print(f"{parser.prog}: error: {exc}", file=sys.stderr)
        parser.print_usage(sys.stderr)
        return EXIT_USAGE_OR_DATA
    except DataValidationError as exc:
        print(f"[error] 数据校验失败：{exc}", file=sys.stderr)
        return EXIT_USAGE_OR_DATA
    except SoundingError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return EXIT_SOURCE
    except Exception as exc:  # noqa: BLE001
        logging.getLogger(__name__).debug("unexpected error", exc_info=True)
        print(f"[error] 未预期错误：{type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_UNEXPECTED
