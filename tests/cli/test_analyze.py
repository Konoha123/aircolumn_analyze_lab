"""cli：analyze 子命令（05 第 1–2 节）。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest

from aircloumn_analyze import __version__
from aircloumn_analyze.cli.commands.analyze import write_outputs
from aircloumn_analyze.cli.main import main
from aircloumn_analyze.core.analyze import analyze
from aircloumn_analyze.core.result import FIGURE_IDS, SCHEMA_VERSION
from aircloumn_analyze.render import style
from aircloumn_analyze.render.style import DisplayConfig
from tests.conftest import SAMPLE_DIR
from tests._synthetic import read_rows, to_csv

SAMPLE = SAMPLE_DIR / "2026113000-48839.csv"
STEM = "48839_2026113000"


def test_analyze_writes_all_outputs(tmp_path: Path, capsys) -> None:
    out = tmp_path / "smoke"
    assert main(["analyze", str(SAMPLE), "--out", str(out), "--dpi", "72"]) == 0
    for figure_id in FIGURE_IDS:
        target = out / f"{STEM}_{figure_id}.png"
        assert target.exists() and target.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    data = json.loads((out / f"{STEM}_indices.json").read_text(encoding="utf-8"))
    assert data["schema_version"] == SCHEMA_VERSION
    assert data["source"]["station_id"] == "48839"
    assert data["parcels"]["sb"]["cape"]["value"] == pytest.approx(235.3, abs=1.0)
    captured = capsys.readouterr()
    assert "CAPE SB" in captured.out and "bulk shear 0–6 km" in captured.out
    assert "[warn] wind_missing" in captured.err
    assert captured.err.count("输出：") == 5


def test_analyze_selected_figures_and_format(tmp_path: Path, capsys) -> None:
    out = tmp_path / "sel"
    code = main(["analyze", str(SAMPLE), "--out", str(out), "--figure", "hodograph", "--figure", "skewt", "--format", "svg", "--no-json"])
    assert code == 0
    assert sorted(p.name for p in out.iterdir()) == [f"{STEM}_hodograph.svg", f"{STEM}_skewt.svg"]
    assert (out / f"{STEM}_hodograph.svg").read_text(encoding="utf-8").lstrip().startswith("<?xml")
    capsys.readouterr()


def test_analyze_json_stdout_and_no_figures(tmp_path: Path, capsys) -> None:
    code = main(["analyze", str(SAMPLE), "--out", str(tmp_path / "j"), "--no-figures", "--json-stdout"])
    assert code == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["schema_version"] == SCHEMA_VERSION
    assert sorted(path.name for path in (tmp_path / "j").iterdir()) == [f"{STEM}_indices.json"]
    assert captured.err.count("输出：") == 1
    assert "CAPE SB" not in captured.out


def test_write_outputs_figure_ids_semantics(sounding_48839, tmp_path: Path) -> None:
    """DEC-59：figure_ids 为 None 表示全部图，[] 表示不出图；重复的 figure_id 去重保序。"""
    result = analyze(sounding_48839)
    display = DisplayConfig(dpi=72)
    none = write_outputs(sounding_48839, result, display, tmp_path / "none", None, True)
    empty = write_outputs(sounding_48839, result, display, tmp_path / "empty", [], True)
    listed = write_outputs(sounding_48839, result, display, tmp_path / "listed", ["skewt", "skewt", "hodograph"], False)
    assert [path.name for path in none] == [f"{STEM}_{figure_id}.png" for figure_id in FIGURE_IDS] + [f"{STEM}_indices.json"]
    assert [path.name for path in empty] == [f"{STEM}_indices.json"]
    assert [path.name for path in listed] == [f"{STEM}_skewt.png", f"{STEM}_hodograph.png"]
    assert sorted(path.name for path in (tmp_path / "empty").iterdir()) == [f"{STEM}_indices.json"]


def test_analyze_display_and_analysis_options(tmp_path: Path, capsys) -> None:
    code = main(
        [
            "analyze", str(SAMPLE), "--out", str(tmp_path / "o"), "--no-figures", "--json-stdout",
            "--wind-unit", "kt", "--height-unit", "ft", "--lang", "en", "--barb", "kt_50_10_5",
            "--no-virtual-correction", "--pwat-top", "400", "--storm-motion", "1.5,-2.5",
        ]
    )
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    assert data["options"]["virtual_correction"] is False
    assert data["options"]["storm_motion"] == "user" and data["options"]["storm_motion_u"] == 1.5
    assert data["parcels"]["sb"]["cape"]["value"] == pytest.approx(398.8, abs=2.0)
    assert data["indices"]["pwat"]["value"] < 47.8
    assert data["wind"]["srh_1km"]["total"]["status"] == "ok"


def test_analyze_reads_stdin(tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(SAMPLE.read_bytes())))
    code = main(["analyze", "-", "--out", str(tmp_path / "stdin"), "--no-figures", "--json-stdout", "--station-id", "48839"])
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    assert data["ground"]["source"] == "igra_v2" and data["source"]["station_id"] == "48839"


def test_analyze_exit_codes(tmp_path: Path, capsys) -> None:
    assert main([]) == 2
    assert main(["--help"]) == 0
    assert main(["--version"]) == 0
    assert main(["analyze", "--help"]) == 0
    assert main(["bogus"]) == 2
    missing = tmp_path / "missing.csv"
    assert main(["analyze", str(missing), "--out", str(tmp_path)]) == 2
    bad = tmp_path / "bad.csv"
    bad.write_text("time,longitude\n2026-01-01 00:00:00,1.0\n", encoding="utf-8")
    assert main(["analyze", str(bad), "--out", str(tmp_path)]) == 2
    rows = read_rows(SAMPLE)
    rows[3][rows[0].index("temperature_C")] = "abc"
    invalid = tmp_path / "invalid.csv"
    invalid.write_bytes(to_csv(rows))
    assert main(["analyze", str(invalid), "--out", str(tmp_path)]) == 2
    assert main(["analyze", str(SAMPLE), "--out", str(tmp_path / "x"), "--no-figures", "--nominal-time", "2026/11/30"]) == 2
    assert main(["analyze", str(SAMPLE), "--out", str(tmp_path / "x"), "--no-figures", "--storm-motion", "bogus"]) == 2
    captured = capsys.readouterr()
    assert "数据校验失败" in captured.err
    assert "找不到文件" in captured.err


def test_output_stem_fallbacks(tmp_path: Path, capsys) -> None:
    data = SAMPLE.read_bytes()
    plain = tmp_path / "sounding.csv"
    plain.write_bytes(data)
    code = main(["analyze", str(plain), "--out", str(tmp_path / "u"), "--no-figures"])
    assert code == 0
    assert (tmp_path / "u" / "unknown_2026113000_indices.json").exists()
    capsys.readouterr()


def test_analyze_warns_when_cjk_font_missing(force_font, tmp_path: Path, capsys) -> None:
    """DEC-55：无 CJK 字体且 --lang zh 时 stderr 多一条 [warn] cjk_font_missing，JSON 的 warnings 同步；字体可用时不出现。"""
    force_font("DejaVu Sans", False)
    assert main(["analyze", str(SAMPLE), "--out", str(tmp_path / "f"), "--no-figures", "--json-stdout"]) == 0
    captured = capsys.readouterr()
    assert "[warn] cjk_font_missing:" in captured.err
    assert "cjk_font_missing" in [warning["code"] for warning in json.loads(captured.out)["warnings"]]
    assert main(["analyze", str(SAMPLE), "--out", str(tmp_path / "e"), "--no-figures", "--json-stdout", "--lang", "en"]) == 0
    captured = capsys.readouterr()
    assert "cjk_font_missing" not in captured.err + captured.out
    force_font(style.resolve_font().family, True)
    assert main(["analyze", str(SAMPLE), "--out", str(tmp_path / "z"), "--no-figures", "--json-stdout"]) == 0
    captured = capsys.readouterr()
    assert "cjk_font_missing" not in captured.err + captured.out


def test_analyze_directory_is_usage_error(tmp_path: Path, capsys) -> None:
    """传目录：退出 2 并提示“是目录”（Windows 对目录抛 PermissionError，按路径事实分类，DEC-58）。"""
    assert main(["analyze", str(tmp_path), "--out", str(tmp_path / "o")]) == 2
    assert f"{tmp_path} 是目录" in capsys.readouterr().err


def _console_script(name: str) -> Path:
    """环境内控制台脚本的路径：sysconfig 的 scripts 目录（Ubuntu `<env>/bin`，Windows `<env>\\Scripts`），Windows 带 `.exe`。"""
    suffix = ".exe" if os.name == "nt" else ""
    return Path(sysconfig.get_path("scripts")) / f"{name}{suffix}"


def test_console_script_and_module_entry() -> None:
    module = subprocess.run([sys.executable, "-m", "aircloumn_analyze", "--version"], capture_output=True, text=True, check=False)
    assert module.returncode == 0 and module.stdout.strip() == f"aircloumn-analyze {__version__}"
    script = subprocess.run([str(_console_script("aircloumn-analyze")), "--version"], capture_output=True, text=True, check=False)
    assert script.returncode == 0 and script.stdout.strip() == f"aircloumn-analyze {__version__}"


def test_cli_import_linter_layers() -> None:
    from aircloumn_analyze.cli import commands

    assert commands.EXIT_OK == 0 and commands.EXIT_SOURCE == 3
