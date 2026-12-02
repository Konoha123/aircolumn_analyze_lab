"""scripts/verify/verify.py：一键执行 L0–L5（AGENTS.md 5.1 的命令表；DEC-52）。

Ubuntu 与 Windows 通用，用项目解释器运行：
    Ubuntu   bash scripts/verify/verify.sh                 （bash 薄封装）
             $PY scripts/verify/verify.py [选项]
    Windows  %PY% scripts\\verify\\verify.py [选项]        （cmd；PowerShell 用 $PY）

行为：
- 逐条执行 L0→L5；默认首个失败即停并以该步退出码退出（同原 verify.sh 的 `set -e`）；
  `--keep-going` 跑完所有步骤再汇总，任一失败则退出 1。
- `--stop-at L0…L5` 只执行到某一层（含该层全部子项，如 L3-A/B/C）。
- `--report` 先打印环境报告（平台、解释器与版本、项目包安装模式、lint-imports 命中路径、Node 来源、
  CJK 候选字体、git autocrlf 与 vendored 文件行尾），供 Windows 实测回填 07 §2.3（DEC-53）。
- pre-flight：解释器 ≥ 3.15；项目包不可导入时立即停止并提示 `pip install -e ".[dev]"`；
  非 editable 安装给出警告（stations_meta/ 按源码树定位，DEC-43 的 (a′)）。
- L3-C 执行环境内的 lint-imports 可执行文件（DEC-19），按序探测
  <env>/Scripts/lint-imports.exe（Windows conda）、<env>/lint-imports.exe（Windows venv）、<env>/bin/lint-imports（Ubuntu conda）。
- 子进程一律列表参数、不经 shell；工作目录固定为仓库根。

退出码：0 全部通过；否则为首个失败步骤的退出码（`--keep-going` 下任一失败为 1）；pre-flight 失败为 2。
本脚本不联网、不安装任何包；例外：L2 的 pyright 在既无全局 node 也无 nodejs_wheel 时，首次运行会经 nodeenv
自动下载 Node 运行时（07 §6）。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

REPO_ROOT = Path(__file__).resolve().parents[2]
EXIT_OK = 0
EXIT_PREFLIGHT = 2
EXIT_STEP_FAILED = 1
MIN_PYTHON = (3, 15)
LEVELS = ("L0", "L1", "L2", "L3", "L4", "L5")
L4_IMPORTS = (
    "aircloumn_analyze",
    "aircloumn_analyze.core",
    "aircloumn_analyze.io",
    "aircloumn_analyze.render",
    "aircloumn_analyze.cli",
    "aircloumn_analyze.api",
)
REPORT_FONT_CANDIDATES = ("Microsoft YaHei", "SimHei", "SimSun", "DengXian", "PingFang SC", "Hiragino Sans GB")
VENDORED_PROBE = Path("stations_meta") / "noaa_igra_v2" / "igra2-station-list.txt"
INSTALL_HINT = 'pip install -e ".[dev]"'

_PROBE = r'''
import json, platform, sys
out = {"system": platform.platform(), "machine": platform.machine(), "python": platform.python_version(),
       "executable": sys.executable, "prefix": sys.prefix, "installed": False, "editable": None,
       "version": None, "module_file": None, "import_error": None}
try:
    import importlib.metadata as md
    dist = md.distribution("aircloumn-analyze")
except md.PackageNotFoundError:
    dist = None
if dist is not None:
    out["installed"] = True
    out["version"] = dist.version
    raw = dist.read_text("direct_url.json")
    direct = json.loads(raw) if raw else {}
    out["editable"] = bool(direct.get("dir_info", {}).get("editable"))
try:
    import aircloumn_analyze
    out["module_file"] = aircloumn_analyze.__file__
except Exception as exc:
    out["import_error"] = type(exc).__name__ + ": " + str(exc)
print(json.dumps(out))
'''

_FONT_PROBE = (
    "import json; from matplotlib import font_manager; "
    "from aircloumn_analyze.render.style import CJK_FONT_CANDIDATES, resolve_font; "
    "names = {f.name for f in font_manager.fontManager.ttflist}; extra = %r; "
    "print(json.dumps({'resolved': resolve_font().family, 'cjk_available': resolve_font().cjk_available, "
    "'project_hits': [c for c in CJK_FONT_CANDIDATES if c in names], 'other_hits': [c for c in extra if c in names]}, ensure_ascii=False))"
) % (REPORT_FONT_CANDIDATES,)


@dataclass(frozen=True)
class Step:
    """一条验证命令；`command` 为空表示所需可执行文件缺失（BLOCKED）。"""

    level: str
    name: str
    command: tuple[str, ...]
    missing: str = ""


@dataclass(frozen=True)
class Probe:
    """目标解释器的探测结果（pre-flight 与 --report 共用）。"""

    system: str
    machine: str
    python: str
    executable: str
    prefix: str
    installed: bool
    editable: bool | None
    version: str | None
    module_file: str | None
    import_error: str | None


def _fail(message: str, code: int = EXIT_PREFLIGHT) -> NoReturn:
    print(f"[error] {message}", file=sys.stderr, flush=True)
    raise SystemExit(code)


def _capture(command: list[str]) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    except OSError:
        return None


def _first_line(command: list[str]) -> str:
    proc = _capture(command)
    if proc is None or proc.returncode != 0:
        return "不可用"
    return (proc.stdout or proc.stderr).strip().splitlines()[0] if (proc.stdout or proc.stderr).strip() else "不可用"


def run_probe(py: str) -> Probe:
    proc = _capture([py, "-c", _PROBE])
    if proc is None or proc.returncode != 0:
        detail = "" if proc is None else f"（{(proc.stderr or proc.stdout).strip()[-300:]}）"
        _fail(f"解释器无法运行或缺少标准库：{py}{detail}")
    try:
        data = json.loads(proc.stdout)
    except ValueError as exc:
        _fail(f"解释器探测输出无法解析：{exc}")
    return Probe(
        system=str(data["system"]),
        machine=str(data["machine"]),
        python=str(data["python"]),
        executable=str(data["executable"]),
        prefix=str(data["prefix"]),
        installed=bool(data["installed"]),
        editable=None if data["editable"] is None else bool(data["editable"]),
        version=None if data["version"] is None else str(data["version"]),
        module_file=None if data["module_file"] is None else str(data["module_file"]),
        import_error=None if data["import_error"] is None else str(data["import_error"]),
    )


def lint_imports_candidates(py_dir: Path) -> tuple[Path, ...]:
    """环境内 lint-imports 可执行文件的候选位置（AGENTS.md 5.1 L3-C）。"""
    exe = ".exe" if os.name == "nt" else ""
    return (py_dir / "Scripts" / f"lint-imports{exe}", py_dir / f"lint-imports{exe}", py_dir / "bin" / "lint-imports")


def find_lint_imports(py_dir: Path) -> Path | None:
    for candidate in lint_imports_candidates(py_dir):
        if candidate.is_file():
            return candidate
    return None


def build_steps(py: str, lint_imports: Path | None) -> list[Step]:
    l3c = (
        Step("L3-C", "lint-imports", (str(lint_imports),))
        if lint_imports is not None
        else Step("L3-C", "lint-imports", (), missing=f"未找到环境内的 lint-imports；请在仓库根执行 {INSTALL_HINT}")
    )
    return [
        Step("L0", "compileall", (py, "-m", "compileall", "-q", "src", "tests", "scripts")),
        Step("L1", "ruff", (py, "-m", "ruff", "check", "--no-fix", "src", "tests", "scripts")),
        Step("L2", "pyright", (py, "-m", "pyright", "--pythonpath", py)),
        Step("L3-A", "deptry", (py, "-m", "deptry", "src")),
        Step("L3-B", "pip check", (py, "-m", "pip", "check")),
        l3c,
        Step("L4", "import", (py, "-c", f"import {', '.join(L4_IMPORTS)}")),
        Step("L4", "--help", (py, "-m", "aircloumn_analyze", "--help")),
        Step("L5", "pytest", (py, "-m", "pytest", "-q")),
    ]


def run_step(step: Step) -> tuple[str, int]:
    print(f"== {step.level} {step.name}", flush=True)
    if not step.command:
        print(f"[error] {step.missing}", file=sys.stderr, flush=True)
        return "BLOCKED", EXIT_STEP_FAILED
    try:
        proc = subprocess.run(list(step.command), cwd=REPO_ROOT, check=False)
    except OSError as exc:
        print(f"[error] 无法启动 {step.command[0]}：{exc}", file=sys.stderr, flush=True)
        return "BLOCKED", EXIT_STEP_FAILED
    if proc.returncode == 0:
        return "PASS", EXIT_OK
    return "FAIL", proc.returncode if proc.returncode > 0 else EXIT_STEP_FAILED


def pre_flight(probe: Probe) -> list[str]:
    """致命问题直接退出；返回非致命警告。"""
    parts = tuple(int(piece) for piece in probe.python.split(".")[:2])
    if parts < MIN_PYTHON:
        _fail(f"解释器版本 {probe.python} 低于 {'.'.join(map(str, MIN_PYTHON))}：{probe.executable}")
    if probe.import_error is not None:
        _fail(f"项目包无法导入（{probe.import_error}）。请在仓库根目录用该解释器执行：{INSTALL_HINT}")
    warnings: list[str] = []
    if not probe.installed:
        warnings.append(
            f"项目包未经 pip 安装即可导入（可能经 IDE 源根或 PYTHONPATH）：控制台脚本 aircloumn-analyze 与 lint-imports 不可用；"
            f"规范做法为在仓库根执行 {INSTALL_HINT}"
        )
    elif not probe.editable:
        warnings.append(
            f"项目包为非 editable 安装：stations_meta/ 按源码树定位会失效，站表相关测试预期失败；请在仓库根重新执行 {INSTALL_HINT}"
        )
    elif probe.module_file and not Path(probe.module_file).resolve().is_relative_to(REPO_ROOT / "src"):
        warnings.append(f"editable 安装指向另一份源码树：{probe.module_file}（本仓库：{REPO_ROOT / 'src'}）")
    return warnings


def node_report(py: str) -> str:
    """pyright 包装器的 Node 来源（07 §6；顺序同 pyright/node.py 的 _resolve_strategy）。"""
    wheel = _capture([py, "-c", "import nodejs_wheel"])
    node = shutil.which("node") or shutil.which("node.exe")
    parts: list[str] = []
    if wheel is not None and wheel.returncode == 0:
        parts.append("nodejs_wheel 可用（随 wheel 自带）")
    if node is not None:
        parts.append(f"PATH 上的 node：{node}（{_first_line([node, '--version'])}）")
    else:
        parts.append("PATH 上无 node")
    if not (wheel is not None and wheel.returncode == 0) and node is None:
        parts.append("pyright 首次运行将经 nodeenv 下载 Node（需联网）")
    return "；".join(parts)


def font_report(py: str) -> str:
    proc = _capture([py, "-c", _FONT_PROBE])
    if proc is None or proc.returncode != 0:
        detail = "" if proc is None else (proc.stderr or "").strip()[-200:]
        return f"字体探测失败：{detail}"
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        return "字体探测输出无法解析"
    resolved = str(data["resolved"])
    hits = [str(name) for name in data["project_hits"]]
    others = [str(name) for name in data["other_hits"]]
    return f"resolve_font()={resolved}（cjk_available={data['cjk_available']}）；07 §7 候选命中={hits or '无'}；其他常见 CJK 字体命中={others or '无'}"


def git_config(key: str) -> str:
    proc = _capture(["git", "config", "--get", key])
    if proc is None or proc.returncode != 0:
        return "未设置"
    return proc.stdout.strip() or "未设置"


def vendored_line_ending() -> str:
    try:
        data = (REPO_ROOT / VENDORED_PROBE).read_bytes()
    except OSError as exc:
        return f"{VENDORED_PROBE} 不可读（{exc}）"
    if b"\r\n" in data:
        return f"{VENDORED_PROBE} 含 CRLF（工作树被 core.autocrlf 改写；test_fixture_sha256 将失败，RSK-14）"
    return f"{VENDORED_PROBE} 为 LF（正常）"


def print_report(py: str, probe: Probe, lint_imports: Path | None) -> None:
    py_dir = Path(probe.executable).parent
    conda = shutil.which("conda")
    if not probe.installed:
        package = "未经 pip 安装（IDE 源根 / PYTHONPATH）"
    else:
        package = f"已安装 {probe.version}；editable={probe.editable}"
    lint = str(lint_imports) if lint_imports is not None else "未找到（探测：" + "、".join(str(c) for c in lint_imports_candidates(py_dir)) + "）"
    lines = (
        f"平台: {probe.system}（{probe.machine}）；os.name={os.name}",
        f"解释器: {probe.executable}",
        f"Python: {probe.python}；pip: {_first_line([py, '-m', 'pip', '--version'])}",
        f"conda: {_first_line([conda, '--version']) if conda else 'PATH 上无 conda'}",
        f"项目包: {package}；模块位置: {probe.module_file}",
        f"lint-imports: {lint}",
        f"Node: {node_report(py)}",
        f"字体: {font_report(py)}",
        f"git: {_first_line(['git', '--version'])}；core.autocrlf={git_config('core.autocrlf')}；core.longpaths={git_config('core.longpaths')}",
        f"vendored 行尾: {vendored_line_ending()}",
    )
    print("== 环境报告（--report）", flush=True)
    for line in lines:
        print(f"  {line}", flush=True)


def _level_index(level: str) -> int:
    return LEVELS.index(level[:2])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="一键执行 AGENTS.md 5.1 的 L0–L5（Ubuntu 与 Windows 通用）")
    parser.add_argument("--python", default=sys.executable, help="项目解释器路径（默认为运行本脚本的解释器）")
    parser.add_argument("--keep-going", action="store_true", help="跑完所有步骤再汇总（默认首个失败即停）")
    parser.add_argument("--report", action="store_true", help="先打印环境报告（平台、安装模式、lint-imports、Node、字体、autocrlf）")
    parser.add_argument("--stop-at", choices=LEVELS, help="只执行到该层（含其全部子项）")
    args = parser.parse_args(argv)

    bare = os.sep not in args.python and not (os.altsep and os.altsep in args.python)
    py = shutil.which(args.python) or args.python if bare else str(Path(args.python).resolve())
    probe = run_probe(py)
    warnings = pre_flight(probe)
    lint_imports = find_lint_imports(Path(probe.executable).parent)
    if args.report:
        print_report(py, probe, lint_imports)
    for warning in warnings:
        print(f"[warn] {warning}", file=sys.stderr, flush=True)

    steps = build_steps(py, lint_imports)
    if args.stop_at is not None:
        steps = [step for step in steps if _level_index(step.level) <= _level_index(args.stop_at)]
    results: list[tuple[Step, str, int]] = []
    for step in steps:
        status, code = run_step(step)
        results.append((step, status, code))
        if status != "PASS" and not args.keep_going:
            print(f"== {step.level} {step.name}: {status}（退出码 {code}）；在此停止，加 --keep-going 可跑完全部步骤", flush=True)
            return code
    if args.keep_going:
        print("== 汇总", flush=True)
        for step, status, _ in results:
            print(f"  {step.level:<4} {step.name:<14} {status}", flush=True)
    failed = [entry for entry in results if entry[1] != "PASS"]
    if failed:
        print(f"== 失败 {len(failed)} 项：" + "、".join(f"{step.level} {step.name}" for step, _, _ in failed), flush=True)
        return EXIT_STEP_FAILED
    scope = f"L0–{args.stop_at}" if args.stop_at is not None else "L0–L5"
    print(f"{scope} 全部通过", flush=True)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
