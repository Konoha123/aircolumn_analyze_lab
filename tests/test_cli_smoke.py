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


def test_main_returns_zero() -> None:
    from aircloumn_analyze.__main__ import main

    assert main([]) == 0
