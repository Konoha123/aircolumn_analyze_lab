"""cli.commands：命令行子命令与退出码（05 第 1 节）。"""

from __future__ import annotations

EXIT_OK = 0
EXIT_UNEXPECTED = 1
EXIT_USAGE_OR_DATA = 2
EXIT_SOURCE = 3


class UsageError(Exception):
    """用法错误（退出码 2）。"""
