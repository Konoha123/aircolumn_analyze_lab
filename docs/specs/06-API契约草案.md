# 06 API 契约（草案）

| 项目 | 内容 |
|---|---|
| 文档性质 | 规范（已定稿：R0/M9 以 FastAPI 的 OpenAPI 与契约测试核对一致；文件名保留原编号与名称） |
| 适用 | `src/aircloumn_analyze/api/`（规划中，R0 的 M9）与 `web/`（M10） |
| 上游 | `docs/specs/03-架构与接口规范.md`（JSON 结构、错误模型、渲染锁）；`docs/specs/02-产品与图表规范.md`（选项） |
| 关联决策 | DEC-05、DEC-06、DEC-12 |

---

## 1. 总体约定

- 框架：FastAPI + uvicorn，单进程；挂载静态前端（M10）。
- 前缀：`/api`；版本通过 JSON 的 `schema_version` 表达；破坏性变更时另开 `/api/v2`。
- 请求体上限 20 MB；超出 → `413 payload_too_large`。
- 显示/分析选项在所有端点中**同名**（`snake_case`），取值与默认值同 05（`wind_unit`、`height_unit`、`barb`、`lang`、`dpi`、`format`、`parcel`、`skewt_top_hpa`、`hodograph_top_km`、`virtual_correction`、`elev_m`、`storm_motion` …）。
- 时间一律 UTC（DEC-01）；`datetime` 参数格式 `YYYY-MM-DD HH:00:00`，`/api/stations` 与 `/api/soundings/{station_id}` 必填，缺失或不合法 → `422 invalid_datetime`。
- 上传文件名形如 `YYYYMMDDHH-<站号>.csv` 时，站号与名义时次从文件名推断（01 §2.2），显式参数优先。
- 错误体统一为 `{"error": {"code", "message", "details": []}}`（03 第 6 节）。
- CORS：默认 `*`，可由环境变量 `AIRCLOUMN_CORS_ORIGINS` 覆盖。
- OpenAPI 文档：`GET /docs`、`GET /openapi.json`（FastAPI 默认，路径共 5 条）。本文与 OpenAPI 不一致时以定稿后的 OpenAPI 为准，并回写本文。
- 启动：`$PY -m uvicorn aircloumn_analyze.api.app:app --host <host> --port <port>`；应用工厂 `create_app(wyoming=WyomingClient | None, cache_ttl_seconds=600)`。
- 响应 JSON 与图片均带 `Cache-Control: no-store`。
- 响应模型在 `api/schemas.py` 中逐字段显式声明（`extra="forbid"`），OpenAPI 的 schema 即字段的权威来源；未在模型中声明的字段不会被返回（AGENTS.md 第 13 节）。
- 响应模型由 `api/presenters.py`（规划中，R1/M2）的映射函数从 `AnalysisResult` 逐字段显式构造（`analyze_out(result, figures)`），不经过 `to_dict()` / `model_validate()`（AGENTS.md 第 13 节）；`AnalysisResult` 与 `AnalyzeOut` 的字段对等由 `tests/api/test_presenters.py`（规划中，R1/M2）保证。

---

## 2. 端点

### 2.1 健康检查

`GET /api/health` → `200 {"status": "ok", "version": "<__version__>"}`

### 2.2 上传 CSV 并分析

`POST /api/analyze`（`multipart/form-data`）

| 字段 | 必填 | 说明 |
|---|---|---|
| `file` | 是 | Wyoming CSV |
| `station_id` / `nominal_time_utc` / `station_name` | 否 | 元数据；缺省按文件名（若有）或首行时间推断 |
| 其余 | 否 | 第 1 节的选项 |

响应 `200`：`AnalysisResult` JSON（03 第 5 节），并附加

```json
"figures": [
  {"id": "skewt",        "url": "/api/figures/<cache_key>/skewt.png",        "format": "png"},
  {"id": "hodograph",    "url": "/api/figures/<cache_key>/hodograph.png",    "format": "png"},
  {"id": "wind_profile", "url": "/api/figures/<cache_key>/wind_profile.png", "format": "png"},
  {"id": "indices_table","url": "/api/figures/<cache_key>/indices_table.png","format": "png"}
]
```

`cache_key` 为服务端缓存该次 `Sounding` + `AnalysisResult` 的随机键（LRU，最多 50 条，TTL 600 s），用于后续取图；过期 → `404 cache_expired`。与 CLI 的 `*_indices.json`（03 第 5 节，`figures` 为 id 列表）不同，API 响应的 `figures` 是带 `url` 与 `format` 的对象列表。

错误：`400 missing_file`；`413 payload_too_large`；`422 data_validation`（`details` 含行号与原因）。

### 2.3 取图

`GET /api/figures/{cache_key}/{figure_id}.{fmt}`

- `fmt` ∈ `png | svg | pdf`；`figure_id` ∈ `skewt | hodograph | wind_profile | indices_table`。
- 可用查询参数覆盖显示选项（`lang`、`wind_unit`、`height_unit`、`barb`、`dpi`、`parcel`、`show_wetbulb`、`show_frostpoint`），实现**切换单位/语言而无需重新上传**。
- 响应：`image/png`、`image/svg+xml` 或 `application/pdf`；`Cache-Control: no-store`。
- 错误：`404 figure_not_found`、`404 cache_expired`。
- 渲染在进程内渲染锁中串行执行（03 第 7 节）。

### 2.4 站点列表（Wyoming 代理）

`GET /api/stations?datetime=YYYY-MM-DD HH:00:00`

`200 [{"station_id", "name", "lat", "lon", "src"}]`（缓存 TTL 1 h）。

错误：`502 source_unreachable`、`503 source_rate_limited`、`504 source_timeout`、`422 invalid_datetime`。

### 2.5 在线拉取并分析

`GET /api/soundings/{station_id}?datetime=…&src=…&<选项>`

- 行为：`io.sources.wyoming` 拉取 CSV（缓存 TTL 1 h）→ `load_sounding(source_kind="wyoming")` → `analyze()` → 与 2.2 相同的响应（含 `figures`）。
- 错误：`404 sounding_not_found`（该站该时次无数据）、`502`、`503`、`504`、`422 data_validation`。

### 2.6 静态前端

- `GET /` → `index.html`（`text/html`）；`GET /static/app.js`（`text/javascript`）、`GET /static/style.css`（`text/css`）；缺失资源 → `404 not_found`。静态文件随包分发于 `src/aircloumn_analyze/web/`，无 CDN、无 Node 构建链。
- 页面结构：输入卡片（“上传 CSV” / “在线拉取”两个页签；可折叠的“显示与分析选项”）、错误提示卡片、结果卡片（标题与元信息、警告列表、四张图、四张指标表）。
- 行为：上传走 `POST /api/analyze`（选项以表单字段提交）；在线走 `GET /api/soundings/{station_id}`（选项以查询参数提交）；时次输入变化时调用 `GET /api/stations` 填充站点下拉；错误体的 `code / message / details` 原样展示；“仅刷新显示”不重新计算，只按当前显示选项重建图片 URL（`/api/figures/...?lang=...&wind_unit=...`）并重绘指标表的单位。
- 指标表的字段在前端显式登记（气块 / 稳定度与湿度 / 层次 / 风场），与 03 第 5 节的 JSON 字段一一对应；数值在浏览器端按显示单位换算（与 `render.style` 的换算系数一致）。
- 深链接：`/?station=45004&datetime=2026-11-30 00:00:00&src=BUFR&wind_unit=kt&dpi=72` 会切到在线页签、预填并自动分析；可带的选项键与 2.2 节同名（DEC-40）。
- 启动后用浏览器打开 `http://127.0.0.1:<port>/`。

---

## 3. 错误码表

| HTTP | `code` | 触发 |
|---|---|---|
| 400 | `missing_file` | `POST /api/analyze` 未带文件字段 `file` |
| 404 | `not_found` | 路由不存在 |
| 405 | `method_not_allowed` | 方法不允许 |
| 404 | `sounding_not_found` | Wyoming 无该站该时次数据 |
| 404 | `cache_expired` / `figure_not_found` | 取图 |
| 413 | `payload_too_large` | 请求体 > 20 MB |
| 422 | `data_validation` / `invalid_datetime` / `invalid_option` / `invalid_request` | CSV 校验失败 / 时间缺失或格式错误 / 显示与分析选项取值不合法（`details` 给出选项名）/ 请求参数类型不合法 |
| 502 | `source_unreachable` | Wyoming 连接失败或返回 5xx（非 503） |
| 503 | `source_rate_limited` | Wyoming 返回 503 且重试耗尽 |
| 504 | `source_timeout` | 超过 30 s |
| 500 | `internal_error` | 未预期异常（`details` 不含堆栈） |

---

## 4. 外部访问策略（Wyoming）

- 超时 30 s；对 503/5xx 指数退避重试，间隔 1、2、4 s，总次数 ≤ 4；请求带 `User-Agent: aircloumn-analyze/<version> (+contact)`。
- 缓存：CSV 1 h、站点列表 1 h、图片键 10 min；缓存键含全部影响结果的选项。
- 自动化测试不访问真实网络（录制响应）；L6 的真实请求按 08 的 M9 说明执行并披露。

---

## 5. 定稿标准

1. 契约测试（`tests/api/test_contract.py`）覆盖本文全部端点、状态码、错误体结构。
2. OpenAPI 导出与本文逐项核对，差异回写本文并去掉“草案”。
3. 并发测试：两个线程同时取图均 `200` 且内容非空。
4. 前端：静态资源路由与契约引用测试（`tests/api/test_static.py`）；无头浏览器端到端（首页加载、深链接自动分析、图片与指标表渲染、错误提示）；用户在真实浏览器中按 R0 轮次文件的清单手工验收。
