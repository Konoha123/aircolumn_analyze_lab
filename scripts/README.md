# scripts 使用说明

`scripts/` 存放开发脚本：它们不属于 CLI 子命令，不随包分发，也不加入 PATH。统一用**项目解释器**运行（`$PY` 的两平台写法见 `docs/specs/07-环境与依赖规范.md` §2.1；Ubuntu 亦可 `bash scripts/verify/verify.sh`）。脚本形态与分类的决策见 `docs/specs/08-里程碑规划与决策记录.md` 的 DEC-52、DEC-53。

## 1. 分类规则

| 子目录 | 放什么 | 不放什么 |
|---|---|---|
| `verify/` | 验证脚本：一键执行 `AGENTS.md` 5.1 的 L0–L5 命令表 | 业务代码、测试夹具 |
| `vendored/` | 采集 / 刷新**入库的第三方原始数据**的脚本（写入 `stations_meta/`、`docs/example_csv/`、`docs/reference_values/`，并回填 sha256 登记） | 运行时读取逻辑（运行时只读本地文件，见 `AGENTS.md` 第 11 节） |

新脚本先归类再新增；确需新增子目录时，在本文第 1 节与第 3 节登记，并在 `AGENTS.md` §3 补充。所有脚本纳入 L0/L1（`compileall` 与 `ruff check` 覆盖 `scripts/`）。

## 2. 约定

- 用项目解释器运行；脚本内调用子进程一律列表参数、不经 shell，路径用 `pathlib`，不写死平台分隔符。
- 需要联网、写入 vendored 数据或安装包的操作必须事先获得用户授权（`AGENTS.md` 第 9 节）。
- 退出码：0 成功；2 用法错误或前置条件不满足；3 上游 / 数据源失败（与 CLI 的 05 §1 约定一致）。

## 3. 脚本清单

### 3.1 `verify/verify.py` —— 一键验证 L0–L5（Ubuntu 与 Windows 通用）

| 项 | 内容 |
|---|---|
| 用途 | 逐条执行 `AGENTS.md` 5.1 的 L0→L5：compileall、ruff、pyright、deptry、`pip check`、`lint-imports`、导入冒烟与 `--help`、pytest |
| Ubuntu | `$PY scripts/verify/verify.py`；或 `bash scripts/verify/verify.sh`（薄封装，环境变量 `PY` 可覆盖解释器） |
| Windows | cmd：`%PY% scripts\verify\verify.py`；PowerShell：`$PY scripts\verify\verify.py`（没有 bash，直接运行 `.py`） |
| 选项 | `--python PATH` 指定解释器（默认为运行本脚本的解释器）；`--keep-going` 跑完所有步骤再汇总；`--report` 先打印环境报告；`--stop-at L0…L5` 只执行到某一层 |
| 退出码 | 0 全部通过；否则为首个失败步骤的退出码（`--keep-going` 下任一失败为 1）；pre-flight 失败为 2 |
| 授权 | 不需要（不联网、不安装）。例外：L2 的 pyright 在既无全局 `node` 也无 `nodejs_wheel` 时，首次运行会自动下载 Node 运行时（需联网），见 07 §6 |
| pre-flight | 解释器 ≥ 3.15；项目包不可导入 → 立即停止并提示 `pip install -e ".[dev]"`；非 editable 安装 → 警告（`stations_meta/` 按源码树定位会失效） |
| L3-C | 执行环境内的 `lint-imports` 可执行文件（`AGENTS.md` 5.1；DEC-19），依次探测 `<env>/Scripts/lint-imports.exe`、`<env>/lint-imports.exe`（venv）、`<env>/bin/lint-imports`；都缺失则记 BLOCKED |

`--report` 打印：平台、解释器与 Python / pip / conda 版本、项目包安装模式（editable 与否、模块位置）、`lint-imports` 命中路径、pyright 的 Node 来源、CJK 候选字体命中情况、`git config core.autocrlf`、vendored 文件是否含 CRLF。在 Windows 上实测时，把 `--report --keep-going` 的完整输出回传，用于回填 07 §2.3（DEC-53）。

### 3.2 `verify/verify.sh` —— bash 薄封装

`exec "$PY" scripts/verify/verify.py "$@"`，只为保留既有入口；逻辑全部在 `verify.py`，不要在此添加步骤。

### 3.3 `vendored/capture_wyoming_stations.py` —— 采集 Wyoming 站点快照

| 项 | 内容 |
|---|---|
| 用途 | 向 Wyoming 发 1 次 GET 拉取站点列表原件，写出快照并打印 sha256、站数与 `src` 分布，供回填 01 §4.5 与 `tests/test_fixtures_integrity.py`（DEC-48） |
| Ubuntu | `$PY scripts/vendored/capture_wyoming_stations.py --datetime "<YYYY-MM-DD HH:00:00>"` |
| Windows | `%PY% scripts\vendored\capture_wyoming_stations.py --datetime "<YYYY-MM-DD HH:00:00>"` |
| 默认输出 | `stations_meta/wyoming/wyoming-stations.json`（`--out` 可改；按本脚本在仓库中的位置解析） |
| 授权 | **需要**：访问外网并写入 vendored 数据（`AGENTS.md` 第 9、11 节）；刷新后按 01 §4.5 重新登记 sha256 |
| 退出码 | 0 成功；2 用法或响应格式错误；3 上游失败 |

## 4. 与规范的关系

- 验证层级与命令表：`AGENTS.md` 5.1；执行顺序与状态口径：`docs/standards/Python 项目 L0–L6 分层验证规范.md` 第 12–14 节。
- 快照刷新流程：`docs/specs/01-数据格式规范.md` §4.5、`docs/specs/05-CLI规范.md` §4、`docs/specs/06-API契约草案.md` §2.7。
- 环境与路径约定：`docs/specs/07-环境与依赖规范.md` §2.1、§6。
