"""命令行入口：``python -m aircloumn_analyze``。"""

from __future__ import annotations

import argparse

from aircloumn_analyze import __version__


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aircloumn-analyze",
        description="基于 Wyoming 探空 CSV 计算气象指标并绘制图表",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    parser.parse_args(argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
