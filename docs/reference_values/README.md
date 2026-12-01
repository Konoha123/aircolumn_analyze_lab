# reference_values：金标参考值

本目录存放从独立来源采集、用于交叉校验本项目实现的参考值。**只读**：更新任一文件须重新记录 sha256、在 08 登记，并同步 `docs/specs/01-数据格式规范.md`（样本）或本文。

采集时间：2026-12-01 04:55–04:57 UTC（R0/M2）。采集方式：Python 标准库 `urllib`，请求头 `User-Agent: aircloumn-analyze/0.1.0 (+docs reference collection; contact via repository)`，相邻请求间隔 ≥ 5 s，503/5xx 指数退避、总次数 ≤ 4（本次全部 200，无重试）。

## 1. 文件清单

| 文件 | 大小（B） | sha256 | 来源 `type` | 说明 |
|---|---|---|---|---|
| `2026113000-48839.indices.html` | 5 970 | `58038bfe42de292d955a315e7527ed44f6b0e678e852c6f67fe6f74b22f3304d` | `INDICES` | 原件（HTML） |
| `2026113000-48839.indices.json` | 2 755 | `19f9b8babbd2f442337eb2d4b3075c8e9e1fa183281dd2e4e3cdec6487a59a5d` | 由上者解析 | 结构化值 |
| `2026113000-48839.list.txt` | 16 556 | `f0c9a7d546419e6bbb0af9c1c19ba5e4e7e0dc9848a8eca12a82fcd8f52ec7b7` | `TEXT:LIST` | 原件（HTML，含廓线表与指数） |
| `2026113000-45004.indices.html` | 5 970 | `f74286a2859154f05dc175173db3b1b65511d9ad4198e7ce54e6d8133136046f` | `INDICES` | 原件（HTML） |
| `2026113000-45004.indices.json` | 2 755 | `134d35a123432b317dec02b686f28ea208f3f053a1b5336324b0c0c437679807` | 由上者解析 | 结构化值 |
| `2026113000-45004.list.txt` | 201 889 | `0ecaabdf0010cd5e307954762db28102c24a7a11f2b3c764339e9482e2b8dd6b` | `TEXT:LIST` | 原件（HTML） |
| `2026113000-stations.json` | 537 | `551540b4ff5560693a9568e95f03e3d2fae80f4cba48c41c5d22443f84f37f04` | `/cgi-bin/sounding_json` | 该时次站点列表中两站的快照（站号、站名、经纬度、`src`） |

来源 URL 模板（`datetime=2026-11-30 00:00:00`，`src=UNKNOWN`）：

```
https://weather.uwyo.edu/wsgi/sounding?datetime=2026-11-30%2000%3A00%3A00&id=<站号>&src=UNKNOWN&type=INDICES
https://weather.uwyo.edu/wsgi/sounding?datetime=2026-11-30%2000%3A00%3A00&id=<站号>&src=UNKNOWN&type=TEXT%3ALIST
https://weather.uwyo.edu/cgi-bin/sounding_json?datetime=2026-11-30%2000%3A00%3A00
```

## 2. INDICES 的解析规则

`INDICES` 页是四列表格：代码 | 名称 | 数值 | 单位。解析后写入 JSON：

```json
{
  "schema": "aircloumn-analyze/reference-values/indices@1",
  "source": {"kind": "wyoming", "type": "INDICES", "url": "...", "station_id": "48839",
             "datetime_utc": "2026-11-30 00:00:00", "src": "UNKNOWN", "fetched_utc": "...", "user_agent": "..."},
  "indices": {"SHOW": {"name": "Showalter Index", "value": 4.0, "unit": "delta_degree_Celsius"}, "...": {}}
}
```

数值能转为浮点数的存为数字，否则存原字符串。单位沿用 Wyoming 的 CF 风格写法（`delta_degree_Celsius`、`joule / kilogram`、`hectopascal`、`meter`、`millimeter`、`dimensionless`）。

## 3. 两样本的指数值

| 代码 | 48839（FM35，coarse） | 45004（BUFR，highres） |
|---|---|---|
| SELV | 56 | 66 |
| SHOW | 4.0 | 8.8 |
| LFVT | 0.2 | 7.7 |
| SWET | 278.1 | 108.6 |
| KINX | 29.8 | 18.8 |
| CTOT / VTOT / TOTL | 18.3 / 18.9 / 37.2 | 14.6 / 18.9 / 33.5 |
| DCAPE | 962.5 | 737.9 |
| MUCAPE / MUCIN | 137.9 / 0 | 0 / 0 |
| LCLP / LCLT / LCLZ | 969.0 / 20.4 / 459.0 | 907.0 / 11.9 / 1039.0 |
| CCLP / CCLT / CCLC | 949.1 / 20.0 / 26.2 | 714.8 / 8.3 / 38.1 |
| PWAT | 47.8 | 33.8 |

## 4. 采集时确认的事实

- **`SELV` 等于文件首行高度**（48839：56 m；45004：66 m），不是台站海拔（IGRAv2：7.0 m / 64.8 m）。这支持 01 第 5 节的判断：Wyoming 的 SELV 即“文件最低层”口径。
- **Wyoming 的 LCL / CCL / MUCAPE 不对应地表气块**，也不对应 MetPy 的 ML(100 hPa) 气块：48839 的 LCLP 969.0 介于 SB（1004.6）与 ML（950.0）之间，其 CCL 所用混合比（≈15.7 g/kg）与地表混合比（16.8 g/kg）不同；45004 的 CCLP 714.8 hPa 远高于地表露点对应的 ≈850 hPa。其气块定义未知，见 `docs/references/指标定义对照.md` TBD-06。
- `TEXT:LIST` 输出是 HTML 文档，廓线表与指数表都在其中；本目录只保存原件，解析留给 R0/M8 的 `io.sources`。

## 5. 配对样本

同时采集了 45004 在相同时次的 FM35（规定层 + 特征层）版本，加入 `docs/example_csv/2026113000-45004-fm35.csv`（106 行，时间恒定 2026-11-29 23:20:00，气压 1016.0 → 10.6 hPa 严格递减，末行风缺失），用于 04 第 6 节的两粒度一致性测试。登记见 01 第 6 节。
