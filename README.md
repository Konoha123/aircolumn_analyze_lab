# aircloumn-analyze

基于 [University of Wyoming 探空归档](https://weather.uwyo.edu/upperair/sounding.shtml) 导出的 CSV，计算气象爱好者关心的各类指标并绘制图表（Skew-T、Hodograph、风廓线、指标表）。

> **当前状态**：框架搭建（文档阶段）已完成；开发实现（迭代 R0）的 M1–M10 已实现并通过验证，R0 等待用户对 Web 前端的手工验收。

## 两阶段

1. **命令行脚本**：输入 Wyoming CSV，输出图片与指标 JSON。
2. **Web 程序**：FastAPI 后端 + 静态前端；支持上传离线 CSV 与在线拉取 Wyoming 数据两种入口，直接调用第一阶段的同一核心。

## 快速开始

支持 Ubuntu 与 Windows。两平台的差别只有解释器路径与 shell 写法，其余命令相同；所有命令都在**仓库根目录**执行。

### 前置条件

- Git；conda（Miniconda 或 Anaconda 均可）。Python 3.15 由下面的 conda 环境提供，不要用系统自带的 Python。
- Node.js **可选**：只有 L2（pyright）需要。没有的话 pyright 首次运行会自动下载一份 Node 运行时（需联网；`docs/specs/07` §6）。

### 1. 约定 `$PY`

下文用 `$PY` 指**项目解释器**：

| 环境 | 设置方式 | 用法 |
|---|---|---|
| Ubuntu（bash） | `PY=~/anaconda3/envs/aircloumn-analyze-env/bin/python` | `$PY -m …` |
| Windows（PowerShell） | `$PY = "$env:USERPROFILE\anaconda3\envs\aircloumn-analyze-env\python.exe"` | `$PY -m …` |
| Windows（cmd） | `set "PY=%USERPROFILE%\anaconda3\envs\aircloumn-analyze-env\python.exe"` | `%PY% -m …` |

环境目录以 `conda env list` 的输出为准：Windows 上 Miniconda / Anaconda 可装在任意盘（实测机器为 `D:\Users\<用户>\miniconda3\envs\aircloumn-analyze-env`，见 `docs/specs/07` §2.3），上表的 `%USERPROFILE%\anaconda3\envs\…` 只是常见情形。

### 2. 克隆

```bash
git clone <仓库地址>
cd aircloumn-analyze
```

**Windows 用户在克隆前先关闭行尾自动转换**（临时指引，直至 `.gitattributes` 修复落地，见 `docs/specs/08` DEC-53）：Git for Windows 默认 `core.autocrlf=true`，检出时会把 `docs/example_csv/`、`stations_meta/` 等文本文件改成 CRLF，`test_fixture_sha256` 随之失败。

```bat
git config --global core.autocrlf false
```

已经用默认设置克隆过的仓库：执行 `git config core.autocrlf false` 后**重新克隆**最简单；就地修复用 `git rm --cached -r . && git reset --hard`（会丢弃未提交的改动）。

### 3. 创建环境并安装

```bash
conda create -n aircloumn-analyze-env python=3.15 pip
$PY -m pip install -e ".[dev]"
```

- 必须用 `-e`（editable）在仓库根目录安装项目包：`stations_meta/` 按源码树位置定位，非 editable 安装会找不到站表；IDE 的“源根”设置不能替代这一步。
- `.[dev]` 含 pytest、ruff、pyright、deptry、import-linter。`requirements-lock.txt` 只记录第三方的精确版本，**不含项目包**；需要精确复现时先 `pip install -r requirements-lock.txt`，再执行上面的 `-e` 安装。
- `environment.yml` 记录了环境定义，可用 `conda env create -f environment.yml` 创建；该命令未在本项目实测。

### 4. 验证

```bash
$PY scripts/verify/verify.py                        # 两平台通用：L0–L5，首个失败即停
bash scripts/verify/verify.sh                       # 仅 Ubuntu：bash 薄封装
$PY scripts/verify/verify.py --report --keep-going  # 环境报告 + 跑完全部步骤再汇总
```

`verify.py` 会先做 pre-flight（解释器 ≥ 3.15、项目包可导入），`--report` 打印平台、安装模式、`lint-imports` 位置、Node 来源、字体与 `core.autocrlf`。脚本说明见 `scripts/README.md`。

### 5. 运行

```bash
# 命令行：离线分析 / 在线拉取（fetch 需访问 Wyoming）
$PY -m aircloumn_analyze analyze docs/example_csv/2026113000-48839.csv --out outputs/smoke
$PY -m aircloumn_analyze analyze docs/example_csv/2026113000-45004.csv --wind-unit kt --json-stdout
$PY -m aircloumn_analyze fetch --station 45004 --datetime "2026-11-30 00:00:00" --analyze --out-dir outputs/online

# Web：启动后用浏览器打开 http://127.0.0.1:8000/
$PY -m uvicorn aircloumn_analyze.api.app:app --port 8000
```

### 各步骤的实测状态

| 步骤 | Ubuntu | Windows |
|---|---|---|
| 克隆与行尾设置 | 已验证（R3/M3：`core.autocrlf=true` 时 8 项 sha256 测试失败，按第 2 步恢复后通过） | 已验证（R3/M4：`core.autocrlf=false`，vendored 文件为 LF，sha256 测试通过） |
| 创建环境 | 未实测（现有环境先于 R0 建立） | 创建命令未回传（实测环境为 Miniconda、conda 25.11.1、Python 3.15.2） |
| `pip install -e ".[dev]"` | 已验证（R0/M1；editable 状态经 `direct_url.json` 核对） | 已验证（R3/M4：editable，模块位于仓库 `src/`） |
| `verify.py` | 已验证（R3/M2：L0–L5 PASS） | 已验证（R3/M4：L0–L4 PASS；L5 17 failed / 223 passed，失败项均为下方已知限制） |
| 命令行 `analyze` | 已验证（R3/M3 按本页命令执行） | 未回传 |
| 命令行 `fetch` | 本页未执行（需访问 Wyoming，见 `docs/specs/05` §3） | 未回传 |
| Web 启动 | 已验证（R3/M3：uvicorn 启动并访问 `/api/health`） | 服务可启动（用户口述）；按本页命令未回传 |

### 已知限制（Windows；均已登记为后续任务，见 `docs/specs/08` DEC-51、RSK-14～17）

- 图标题第二行（名义 / 施放 / 来源）与中文站名显示为方块：字体候选只列了 Ubuntu 字体，而 Windows 自带的 Microsoft YaHei / SimHei / SimSun / DengXian 不在候选中（`docs/specs/07` §7）。
- `pytest` 预期失败项（R3/M4 实测共 17 项）：`test_console_script_and_module_entry` 1 项（控制台脚本在 Windows 是 `Scripts\aircloumn-analyze.exe`，`FileNotFoundError`）；`test_render_and_export` 8 项（字形缺失告警）；`test_visual_baseline` 8 项（字体差异使图不一致，且测试把比对返回的消息当作差异图路径，报 `FileNotFoundError` 而非“基线不一致”）。`test_fixture_sha256` 仅在行尾被改写时失败。
- 对目录执行 `analyze` 会抛异常而非以退出码 2 结束。

完整选项见 `docs/specs/05-CLI规范.md`；HTTP 接口见 `docs/specs/06-API契约草案.md`；Web 页面说明见其第 2.6 节。

## 文档

文档体系的导航与使用说明见 **[docs/README.md](docs/README.md)**。最常查阅的几份：

| 文档 | 用途 |
|---|---|
| `AGENTS.md` | AI Agent 工作约定：环境识别、验证工作流、里程碑规划要求与预检 |
| `scripts/README.md` | 开发脚本：`verify/`（一键 L0–L5）与 `vendored/`（入库数据采集）的用法与授权要求 |
| `docs/specs/08-里程碑规划与决策记录.md` | 做什么、为什么、预检记录、风险、进度 |
| `docs/iterations/` | 各迭代轮次（R0 起）的执行状态；索引见 `docs/iterations/README.md` |
| `docs/specs/` 下的 01–07、09 | 数据格式、产品与图表、架构与接口、测试、CLI、API、环境与依赖、术语表 |
| `docs/references/指标定义对照.md` | 每个指标在 SHARPpy / MetPy / Wyoming 中的定义差异与本项目口径 |
| `docs/standards/Python 项目 L0–L6 分层验证规范.md` | 代码验证的分层标准 |

## 数据与致谢

- 探空数据：University of Wyoming Atmospheric Science Radiosonde Archive（CSV 导出格式）。
- 站表：NOAA NCEI Integrated Global Radiosonde Archive v2.2（`stations_meta/noaa_igra_v2/`，只读 vendored）。
- 算法口径参考：SHARPpy（SPC）、MetPy（Unidata）。

## 约定

- 文档以中文为主，术语见 `docs/specs/09-术语表.md`。
- 时间一律 UTC 并标注；风速默认 m/s，风羽默认 20/4/2 m/s，均可通过参数切换。
- 代码与文档的变更流程、验证口径与提交方式见 `AGENTS.md`。
