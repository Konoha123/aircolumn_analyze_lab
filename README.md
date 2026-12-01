# aircloumn-analyze

基于 [University of Wyoming 探空归档](https://weather.uwyo.edu/upperair/sounding.shtml) 导出的 CSV，计算气象爱好者关心的各类指标并绘制图表（Skew-T、Hodograph、风廓线、指标表）。

> **当前状态**：框架搭建（文档阶段）已完成；开发实现（迭代 R0）尚未启动。仓库中暂无可运行的代码，下面的“快速开始”是规划中的用法。

## 两阶段

1. **命令行脚本**：输入 Wyoming CSV，输出图片与指标 JSON。
2. **Web 程序**：FastAPI 后端 + 静态前端；支持上传离线 CSV 与在线拉取 Wyoming 数据两种入口，直接调用第一阶段的同一核心。

## 快速开始（规划中，随 R0 的 M1–M7 落地）

```bash
# 环境：conda 环境 aircloumn-analyze-env（Python 3.15），见 docs/specs/07
$PY -m aircloumn_analyze analyze docs/example_csv/2026113000-48839.csv --out outputs/smoke
$PY -m aircloumn_analyze analyze docs/example_csv/2026113000-45004.csv --wind-unit kt --json-stdout
$PY -m aircloumn_analyze fetch --station 45004 --datetime "2026-11-30 00:00:00" --analyze --out-dir outputs/online
```

完整选项见 `docs/specs/05-CLI规范.md`；HTTP 接口见 `docs/specs/06-API契约草案.md`。

## 文档

文档体系的导航与使用说明见 **[docs/README.md](docs/README.md)**。最常查阅的几份：

| 文档 | 用途 |
|---|---|
| `AGENTS.md` | AI Agent 工作约定：环境识别、验证工作流、里程碑规划要求与预检 |
| `docs/specs/08-里程碑规划与决策记录.md` | 做什么、为什么、预检记录、风险、进度 |
| `docs/iterations/R0-开发实现.md` | 开发实现（R0）的执行状态 |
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
