# 05 CLI 规范

| 项目 | 内容 |
|---|---|
| 文档性质 | 规范（`analyze` 于 R0/M7、`fetch` / `list-stations` 于 R0/M8 实现并定稿） |
| 适用 | `src/aircloumn_analyze/cli/`（R0 的 M7–M8 已实现） |
| 上游 | `docs/specs/02-产品与图表规范.md`（选项与文件命名）；`docs/specs/03-架构与接口规范.md`（调用链与错误模型） |
| 关联决策 | DEC-07、DEC-10、DEC-55、DEC-58 |

---

## 1. 入口与总体约定

- 入口：`python -m aircloumn_analyze <子命令> [选项]`；控制台脚本 `aircloumn-analyze`（安装在环境 `aircloumn-analyze-env` 的脚本目录：Ubuntu `<env>/bin/aircloumn-analyze`，Windows `<env>\Scripts\aircloumn-analyze.exe`；路径约定见 07 §2.1。未加入 shell PATH 时需用完整路径或 `conda run`）。
- 全局选项：`--version`（打印 `__version__`，退出 0）、`--help`、`--log-level {debug,info,warning,error}`（默认 `warning`，日志写 **stderr**）。
- 结果（摘要或 JSON）写 **stdout**；日志、警告（`[warn] <code>: <message>`）与产物清单（`输出：<路径>`）写 **stderr**。非 TTY 下不输出颜色。
- 未给出子命令视为用法错误（退出码 2）；`--help` / `--version` 退出 0。两条已知的第三方告警（DEC-30）在运行时被抑制，其余告警照常输出到 stderr。
- 帮助与消息语言：中文（随 `--lang` 切换为英文）。
- 退出码：

| 码 | 含义 |
|---|---|
| 0 | 成功 |
| 1 | 未预期错误 |
| 2 | 用法错误或数据校验失败（`DataValidationError`，含 argparse 错误） |
| 3 | 数据源错误（`SourceError`：网络不可达、超时、上游 404/503） |

---

## 2. `analyze` —— 分析离线 CSV

```
python -m aircloumn_analyze analyze <csv> [选项]
```

| 选项 | 默认 | 说明 |
|---|---|---|
| `<csv>` | 必填 | Wyoming CSV 路径；`-` 表示从 stdin 读取 |
| `--out DIR` | `./outputs` | 输出目录，不存在则创建 |
| `--format {png,svg,pdf}` | `png` | 图片格式 |
| `--figure ID`（可重复） | 全部 | 只输出指定 `figure_id`（`skewt`/`hodograph`/`wind_profile`/`indices_table`） |
| `--no-figures` | 关 | 不出图，只输出指标 |
| `--json-stdout` | 关 | 把 `AnalysisResult` JSON 写到 stdout（此时不再打印摘要表） |
| `--no-json` | 关 | 不写 `*_indices.json` |
| `--station-id` | 从文件名解析 | 五位 WMO 站号 |
| `--nominal-time "YYYY-MM-DD HH:00:00"` | 从文件名解析 | UTC 名义时次 |
| `--station-name` | IGRAv2 站表 | 覆盖站名 |
| `--elev FLOAT` | 分层策略 | 地面基准显式覆盖（米） |
| `--wind-unit {m/s,kt,km/h}` | `m/s` | 显示风速单位 |
| `--height-unit {m,ft}` | `m` | 高度单位 |
| `--barb {ms_20_4_2,kt_50_10_5}` | `ms_20_4_2` | 风羽约定 |
| `--lang {zh,en}` | `zh` | 标签语言 |
| `--dpi INT` | 150 | 位图分辨率 |
| `--parcel {sb,ml,mu}` | `sb` | Skew-T 上的气块 |
| `--skewt-top-hpa FLOAT` | 100 | Skew-T 顶层 |
| `--hodograph-top-km FLOAT` | 12 | Hodograph / 风廓线顶层 |
| `--show-wetbulb` / `--show-frostpoint` | 关 | 附加廓线 |
| `--no-virtual-correction` | 关 | 关闭虚温订正 |
| `--ml-depth` / `--mu-depth` | 100 / 300 | 气块深度（hPa） |
| `--pwat-top` | 资料顶层 | PWAT 上限（hPa） |
| `--storm-motion {bunkers_rm,bunkers_lm,corfidi_up,corfidi_down,U,V}` | `bunkers_rm` | SRH/SRW 用的风暴运动；`U,V` 为用户向量（m/s，如 `1.5,-2.5`）；取值非法时退出 2 |

行为：

1. 读取并解析 CSV（01），构造 `Sounding`；解析失败 → 退出 2，stderr 打印 `DataValidationError` 消息与行号。路径不存在 / 是目录 / 无法读取（权限、占用、路径非法）→ 退出 2，stderr 分别打印 `找不到文件 <路径>` / `<路径> 是目录` / `<路径> 无法读取（<OS 错误文本>）`——按路径事实分类而非异常子类，Windows 对目录抛出的 `PermissionError` 同样归为“是目录”（DEC-58）。
2. `analyze()` → `AnalysisResult`；中文字体缺失时追加 `cjk_font_missing`（`--lang en` 时不追加，DEC-55）；所有 warning 以 `[warn] <code>: <message>` 写 stderr。
3. 写文件：`<out>/<站号>_<YYYYMMDDHH>_<figure_id>.<ext>` 与 `<out>/<站号>_<YYYYMMDDHH>_indices.json`（02 第 5 节）；`--no-figures` 时不渲染、不写 PNG（仍写 JSON，除非同时 `--no-json`），`--figure` 可重复且去重保序（DEC-59）；站号/时次无法解析时用 `unknown` 与首行时间整点。
4. stdout 打印摘要表（列为 分组 | 指标 | 值 | 单位 | 状态；涵盖 SB/ML/MU 的 CAPE/CIN/LCL/LI、稳定度与湿度指数、深层剪切、SRH、有效剪切、临界角；`unavailable`/`not_applicable` 的值显示 `—` 并在状态列标出）；`--json-stdout` 时改为打印 JSON（JSON 中数值一律 SI，`--wind-unit` 等显示选项不影响 JSON）。
5. 退出 0。

示例：

```bash
$PY -m aircloumn_analyze analyze docs/example_csv/2026113000-48839.csv --out outputs/smoke --wind-unit kt
$PY -m aircloumn_analyze analyze - --json-stdout < docs/example_csv/2026113000-45004.csv
$PY -m aircloumn_analyze analyze docs/example_csv/2026113000-45004.csv --figure skewt --format pdf --no-json
```

---

## 3. `fetch` —— 从 Wyoming 在线拉取

```
python -m aircloumn_analyze fetch [--station <ID> --datetime "<YYYY-MM-DD HH:00:00>" --src {UNKNOWN,BUFR,FM35} --out FILE] [--analyze --out-dir DIR] [<显示/分析选项>]
python -m aircloumn_analyze fetch list-stations [--datetime "<YYYY-MM-DD HH:00:00>"] [--json]
```

`fetch` 自身的选项须写在 `fetch` 之后、子命令 `list-stations` 之前（argparse 的限制）。

| 选项 | 默认 | 说明 |
|---|---|---|
| `--station` | 必填 | 五位 WMO 站号 |
| `--datetime` | 当天 `00:00:00`（UTC） | UTC 名义时次，格式 `YYYY-MM-DD HH:00:00`；不合法时退出 2 |
| `--src` | `UNKNOWN` | 数据源类型 |
| `--out FILE` | `<YYYYMMDDHH>-<站号>.csv`（当前目录） | 保存路径 |
| `--analyze` / `--out-dir DIR` | 关 | 拉取后立即执行 `analyze` 的流程（显示选项同第 2 节） |
| `list-stations` | — | 列出该时次可用站点：stdout 为制表符分隔的 站号 / 站名 / 纬度 / 经度 / `src`，stderr 给出站数与时次；`--json` 输出 JSON 数组 |

行为：按 AGENTS.md 第 11 节的礼仪请求（可识别 `User-Agent`、缓存、503 指数退避、总次数 ≤ 4）；`--src` 为 `UNKNOWN` 时 `src` 由 CSV 粒度推断（DEC-47：时间戳逐秒变化 → BUFR，时间戳恒定 → FM35），显式指定时取指定值，**不再请求站点列表**（DEC-48；在线分析只有 1 次上游请求）；`--analyze` 时在内存中直接分析（不重新读取文件），`source.kind = wyoming`，站名/坐标按 01 第 2.2 节的离线优先级解析，产物写入 `--out-dir`。上游返回 400/404（无该站该时次数据）→ 退出 3 并原样给出 Wyoming 的说明；503 重试耗尽、超时、连接失败 → 退出 3；返回内容不是 CSV → 退出 3。

刷新 Wyoming 站点快照（开发工具，不属于子命令）：`$PY scripts/vendored/capture_wyoming_stations.py --datetime "<YYYY-MM-DD HH:00:00>" --out stations_meta/wyoming/wyoming-stations.json`（R2/M2 创建，R3/M2 迁入 `scripts/vendored/`；1 次请求，须用户授权网络访问），随后按 01 第 4.5 节回填登记并提交。

---

## 4. 输出与日志格式

- 摘要表为对齐的纯文本，列为：分组 | 指标 | 值 | 单位 | 状态。
- 日志行格式：`[<级别>] <消息>`；`--log-level debug` 时额外打印 Wyoming 请求 URL 与缓存命中情况。
- 产物清单在结束时以 `输出：<路径>` 逐行打印到 stderr。

---

## 5. 变更规则

新增选项须同步 02（`DisplayConfig`/`AnalysisOptions`）与 06；删除或改名的选项视为破坏性变更，登记 08。
