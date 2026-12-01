"""CLI 冒烟：``--version`` 与 ``--help``。"""

from __future__ import annotations

import subprocess
import sys

from aircloumn_analyze import __version__


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "aircloumn_analyze", *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_version_flag() -> None:
    result = _run("--version")
    assert result.returncode == 0
    assert result.stdout.strip() == f"aircloumn-analyze {__version__}"


def test_help_flag() -> None:
    result = _run("--help")
    assert result.returncode == 0
    assert "--version" in result.stdout


def test_main_without_command_is_usage_error() -> None:
    """05 第 1 节：未给出子命令视为用法错误（退出码 2）。"""
    from aircloumn_analyze.__main__ import main
    from aircloumn_analyze.cli.main import main as cli_main

    assert cli_main([]) == 2
    assert cli_main(["analyze", "--help"]) == 0
    assert main is cli_main
