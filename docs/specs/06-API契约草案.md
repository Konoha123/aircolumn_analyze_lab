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
- 前缀：`/api`；版本通过 JSON 的 `schema_version` 表达（当前 `"1.1"`，R2/M6 起：`source` 增加 `lat`/`lon`，DEC-45）；破坏性变更时另开 `/api/v2`。
- 请求体上限 20 MB；超出 → `413 payload_too_large`。
- 显示/分析选项在所有端点中**同名**（`snake_case`），取值与默认值同 05（`wind_unit`、`height_unit`、`barb`、`lang`、`dpi`、`format`、`parcel`、`skewt_top_hpa`、`hodograph_top_km`、`virtual_correction`、`elev_m`、`storm_motion` …）。
- 时间一律 UTC（DEC-01）；`datetime` 参数格式 `YYYY-MM-DD HH:00:00`，`/api/stations`、`/api/soundings/{station_id}`、`/api/stations/snapshot/check`、`/api/stations/snapshot/live` 必填，缺失或不合法 → `422 invalid_datetime`。
- 上传文件名形如 `YYYYMMDDHH-<站号>.csv` 时，站号与名义时次从文件名推断（01 §2.2），显式参数优先；文件名不匹配时 `nominal_time_utc` 由首行时间按就近 3 小时 synoptic 时次推断（DEC-46），故经上传得到的结果其 `nominal_time_utc` 恒非空。`station_name` 缺省按 显式 > IGRAv2 > Wyoming 快照 解析（DEC-42），两条路径相同且**不访问在线站点列表**（DEC-48）。
- 错误体统一为 `{"error": {"code", "message", "details": []}}`（03 第 6 节）。
- CORS：默认 `*`，可由环境变量 `AIRCLOUMN_CORS_ORIGINS` 覆盖。
- OpenAPI 文档：`GET /docs`、`GET /openapi.json`（FastAPI 默认，路径共 8 条：原 5 条 + 2.7 节 3 条，R2/M7 起；此前为 5 条）。本文与 OpenAPI 不一致时以定稿后的 OpenAPI 为准，并回写本文。
- 启动：`$PY -m uvicorn aircloumn_analyze.api.app:app --host <host> --port <port>`；应用工厂 `create_app(wyoming=WyomingClient | None, cache_ttl_seconds=600, snapshot_path=None)`（`snapshot_path` 仅供测试注入快照文件路径，缺省用 vendored 文件）。
- 响应 JSON 与图片均带 `Cache-Control: no-store`。
- 响应模型在 `api/schemas.py` 中逐字段显式声明（`extra="forbid"`），OpenAPI 的 schema 即字段的权威来源；未在模型中声明的字段不会被返回（AGENTS.md 第 13 节）。
- 响应模型由 `api/presenters.py` 的映射函数从 `AnalysisResult` 逐字段显式构造（`analyze_out(result, figures)`），不经过 `to_dict()` / `model_validate()`（AGENTS.md 第 13 节；R1/M2 已实现）；`AnalysisResult` 与 `AnalyzeOut` 的字段对等由 `tests/api/test_presenters.py` 保证。

---

## 2. 端点

### 2.1 健康检查

`GET /api/health` → `200 {"status": "ok", "version": "<__version__>"}`

### 2.2 上传 CSV 并分析

`POST /api/analyze`（`multipart/form-data`）

| 字段 | 必填 | 说明 |
|---|---|---|
| `file` | 是 | Wyoming CSV |
| `station_id` / `nominal_time_utc` / `station_name` | 否 | 元数据；`station_id` 缺省按文件名；`nominal_time_utc` 缺省按文件名，否则由首行时间按就近 3 h 推断（DEC-46）；`station_name` 见第 1 节 |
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

用途：`fetch list-stations` 的等价物与外部工具；R2/M7 起前端不再直接调用（站点下拉改用 2.7 节的离线快照，DEC-48），分析路径也不访问它（DEC-47）。

错误：`502 source_unreachable`、`503 source_rate_limited`、`504 source_timeout`、`422 invalid_datetime`。

### 2.5 在线拉取并分析

`GET /api/soundings/{station_id}?datetime=…&src=…&<选项>`

- 行为：`io.sources.wyoming` 拉取 CSV（缓存 TTL 1 h）→ `load_sounding(source_kind="wyoming", src=<指定值>, infer_src=<src 为 UNKNOWN>)` → `analyze()` → 与 2.2 相同的响应（含 `figures`）。`src=UNKNOWN` 时响应的 `source.src` 为按粒度推断的值（DEC-47）；在线分析**只有 1 个上游请求**，不访问站点列表（DEC-48）；站名/坐标兜底走离线快照（DEC-42）。
- 错误：`404 sounding_not_found`（该站该时次无数据）、`502`、`503`、`504`、`422 data_validation`。

### 2.6 静态前端

- `GET /` → `index.html`（`text/html`）；`GET /static/app.js`（`text/javascript`）、`GET /static/style.css`（`text/css`）；缺失资源 → `404 not_found`。静态文件随包分发于 `src/aircloumn_analyze/web/`，无 CDN、无 Node 构建链。
- 页面结构：输入卡片（“上传 CSV” / “在线拉取”两个页签，**各页签的提交按钮位于该页签的表单内**，页签切换后只显示本页签的按钮，R2/M3 起；可折叠的“显示与分析选项”）、错误提示卡片、结果卡片（标题与元信息、警告列表、四张图、四张指标表）。
- 结果卡片（R2/M9 起的最终形态，DEC-44/45）：标题 `<站号> <站名>`；元信息一行 `名义 <YYYY-MM-DD HH:MM> UTC · 施放 <YYYY-MM-DD HH:MM> UTC · 来源 <…> · <纬度>°<N|S> <经度>°<E|W> · <N> 层 · <高分辨率|规定层/特征层> · 地面基准 <elev_m> m（<source>）`，名义时次或坐标缺失时省略对应段；时间显示到分且只带一个 `UTC`（不再出现 `…Z UTC`）；请求 `src=UNKNOWN` 时来源标注为 `来源 BUFR（按粒度推断）`。
- 行为：上传走 `POST /api/analyze`（选项以表单字段提交）；在线走 `GET /api/soundings/{station_id}`（选项以查询参数提交）；页面加载时调用 `GET /api/stations/snapshot` 以离线快照填充站点下拉（无上游请求，R2/M9 起；此前为时次变化时调用 `GET /api/stations`）；错误体的 `code / message / details` 原样展示；“仅刷新显示”不重新计算，只按当前显示选项重建图片 URL（`/api/figures/...?lang=...&wind_unit=...`）并重绘指标表的单位。
- “检查更新”（DEC-49，R2/M9 起）：按钮位于**在线页签站点输入框下方**的提示行（`站点表快照 <时次> · <站数> 站 [检查更新]`；在线页签是唯一以联网为前提的区域，且比对所需时次就在上方输入框）。点击 → `GET /api/stations/snapshot/check?datetime=<表单时次>` → 展示摘要与可展开清单：新增 / 本次未见（**可能缺报，不等于撤站**）/ 变更（站名、经纬度；`src` 不计入）；全部为 0 时显示“已是最新”。结果框同时给出“下载实时列表 JSON”链接（`GET /api/stations/snapshot/live?datetime=…`）与刷新指引（01 §4.5 节的脚本流程）。**只报告，不写回** `stations_meta/`。
- 指标表的字段在前端显式登记（气块 / 稳定度与湿度 / 层次 / 风场），与 03 第 5 节的 JSON 字段一一对应；数值在浏览器端按显示单位换算（与 `render.style` 的换算系数一致）。
- 深链接：`/?station=45004&datetime=2026-11-30 00:00:00&src=BUFR&wind_unit=kt&dpi=72` 会切到在线页签、预填并自动分析；可带的选项键与 2.2 节同名（DEC-40）。
- 启动后用浏览器打开 `http://127.0.0.1:<port>/`。

### 2.7 站点快照（R2/M7，已实现）

快照文件见 01 §4.5（`stations_meta/wyoming/wyoming-stations.json`）。三个端点均不改变服务端状态：**不会写回**快照文件（DEC-49），响应带 `Cache-Control: no-store`。

`GET /api/stations/snapshot`

- `200 {"snapshot_datetime": "YYYY-MM-DD HH:MM:SS", "station_count": <N>, "stations": [{"station_id", "name", "lat", "lon", "src"}]}`；离线读取快照，**无上游请求**。`src` 为快照时点的值，仅供参阅，前端下拉不显示它。
- 快照缺失或不可读 → `404 snapshot_not_found`。

`GET /api/stations/snapshot/check?datetime=YYYY-MM-DD HH:00:00`

- 行为：读取快照 + `GET /api/stations?datetime=` 的实时列表（1 次上游请求，缓存 TTL 1 h）→ 按 `station_id` 比对。
- `200`：

  ```json
  {
    "snapshot_datetime": "2026-12-01 00:00:00", "live_datetime": "2026-12-02 00:00:00",
    "snapshot_count": 592, "live_count": 594,
    "added":   [{"station_id": "...", "name": "...", "lat": 0.0, "lon": 0.0, "src": "BUFR"}],
    "missing": [{"station_id": "...", "name": "...", "lat": 0.0, "lon": 0.0, "src": "FM35"}],
    "changed": [{"station_id": "...", "snapshot": {"name": "...", "lat": 0.0, "lon": 0.0}, "live": {"name": "...", "lat": 0.0, "lon": 0.0}}]
  }
  ```

  `added` = 实时有、快照无；`missing` = 快照有、实时无（可能缺报，不等于撤站）；`changed` = 站名、纬度、经度任一不同（`src` 不计入）。各列表按 `station_id` 升序；重复站号取首次出现，`snapshot_count` / `live_count` / `station_count` 均按唯一站号计（01 §4.5）。
- 错误：`404 snapshot_not_found`、`422 invalid_datetime`、`502`、`503`、`504`。

`GET /api/stations/snapshot/live?datetime=YYYY-MM-DD HH:00:00`

- `200` 原始 Wyoming JSON 字节（`application/json`；`Content-Disposition: attachment; filename="wyoming-stations.json"`；`Cache-Control: no-store`），与快照文件同格式，供用户下载后按 01 §4.5 重新登记。与 check 共用同一份原始字节缓存：先 check 后 live 只产生 1 次上游请求。
- 错误：同 check（无 `snapshot_not_found`：不依赖快照文件）。

更新流程（人工，DEC-49）：下载或运行 `scripts/vendored/capture_wyoming_stations.py` → 覆盖 `stations_meta/wyoming/wyoming-stations.json` → 回填 01 §4.5 与 `tests/test_fixtures_integrity.py` 的 sha256/站数 → 提交。

---

## 3. 错误码表

| HTTP | `code` | 触发 |
|---|---|---|
| 400 | `missing_file` | `POST /api/analyze` 未带文件字段 `file` |
| 404 | `not_found` | 路由不存在 |
| 405 | `method_not_allowed` | 方法不允许 |
| 404 | `sounding_not_found` | Wyoming 无该站该时次数据 |
| 404 | `cache_expired` / `figure_not_found` | 取图 |
| 404 | `snapshot_not_found` | 2.7 节的 `snapshot` / `snapshot/check`：快照文件缺失或不可读 |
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
