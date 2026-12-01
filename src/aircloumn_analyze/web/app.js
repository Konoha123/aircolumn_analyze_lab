(() => {
  "use strict";

  const WIND_FACTOR = { "m/s": 1, kt: 1.9438444924406046, "km/h": 3.6 };
  const HEIGHT_FACTOR = { m: 1, ft: 3.280839895013123 };
  const FIGURE_LABELS = { skewt: "温度对数压力图", hodograph: "风速矢端图", wind_profile: "风廓线", indices_table: "指标表（成图）" };
  const DISPLAY_KEYS = ["lang", "wind_unit", "height_unit", "barb", "dpi", "parcel", "show_wetbulb", "show_frostpoint", "show_corfidi", "show_critical_angle"];
  const ANALYSIS_KEYS = ["virtual_correction", "storm_motion", "elev_m"];
  const OPTION_KEYS = DISPLAY_KEYS.concat(ANALYSIS_KEYS, ["format"]);

  const byId = (id) => document.getElementById(id);
  const els = {
    uploadForm: byId("upload-form"),
    onlineForm: byId("online-form"),
    datetime: byId("datetime"),
    station: byId("station"),
    stationList: byId("station-list"),
    stationsHint: byId("stations-hint"),
    status: byId("status"),
    errorBox: byId("error-box"),
    resultCard: byId("result-card"),
    resultTitle: byId("result-title"),
    resultMeta: byId("result-meta"),
    warnings: byId("warnings"),
    figures: byId("figures"),
    tables: byId("tables"),
    applyDisplay: byId("apply-display"),
    version: document.querySelector('[data-bind="version"]'),
  };
  const optionsBox = document.querySelector(".options");
  let lastResult = null;

  function readOptions() {
    const out = {};
    for (const key of OPTION_KEYS) {
      const input = optionsBox.querySelector(`[name="${key}"]`);
      if (!input) continue;
      out[key] = input.type === "checkbox" ? (input.checked ? "true" : "false") : input.value.trim();
    }
    const motionSelect = optionsBox.querySelector('[name="storm_motion"]');
    const uvInput = optionsBox.querySelector('[name="storm_motion_uv"]');
    if (motionSelect.value === "user") {
      const parts = uvInput.value.split(",").map((s) => s.trim());
      if (parts.length !== 2 || parts.some((s) => s === "" || Number.isNaN(Number(s)))) {
        throw new Error("自定义风暴运动需写成 U,V（m/s），例如 1.5,-2.5");
      }
      out.storm_motion = parts.join(",");
    }
    for (const key of ["dpi", "elev_m"]) {
      if (out[key] === "") delete out[key];
    }
    return out;
  }

  function displayParams() {
    const options = readOptions();
    const params = new URLSearchParams();
    for (const key of DISPLAY_KEYS) {
      if (options[key] !== undefined && options[key] !== "") params.set(key, options[key]);
    }
    return params;
  }

  function analysisParams(options) {
    const params = new URLSearchParams();
    for (const key of ANALYSIS_KEYS) {
      if (options[key] !== undefined && options[key] !== "") params.set(key, options[key]);
    }
    return params;
  }

  function optionParams(options) {
    const params = analysisParams(options);
    for (const key of DISPLAY_KEYS.concat(["format"])) {
      if (options[key] !== undefined && options[key] !== "") params.set(key, options[key]);
    }
    return params;
  }

  async function requestJSON(url, init) {
    const response = await fetch(url, init);
    const text = await response.text();
    let body = null;
    try {
      body = text ? JSON.parse(text) : null;
    } catch (err) {
      throw new Error(`HTTP ${response.status}：响应不是 JSON`);
    }
    if (!response.ok) {
      const error = body && body.error ? body.error : { code: "http_error", message: text.slice(0, 200), details: [] };
      const detail = error.details && error.details.length ? `\n${error.details.join("\n")}` : "";
      throw new Error(`${error.code}: ${error.message}${detail}`);
    }
    return body;
  }

  function showError(err) {
    els.errorBox.innerHTML = "";
    const title = document.createElement("h3");
    title.textContent = "请求失败";
    const pre = document.createElement("pre");
    pre.textContent = err && err.message ? err.message : String(err);
    els.errorBox.append(title, pre);
    els.errorBox.classList.remove("hidden");
  }

  function setStatus(text) {
    els.status.textContent = text;
  }

  function setBusy(busy) {
    for (const button of document.querySelectorAll("button.primary")) button.disabled = busy;
    setStatus(busy ? "处理中…" : "");
  }

  async function loadStations() {
    const datetime = els.datetime.value.trim();
    if (!datetime) return;
    els.stationList.innerHTML = "";
    els.stationsHint.textContent = "正在加载站点列表…";
    try {
      const query = new URLSearchParams({ datetime });
      const stations = await requestJSON(`/api/stations?${query}`);
      for (const station of stations) {
        const option = document.createElement("option");
        option.value = station.station_id;
        option.label = `${station.name}（${station.src}）`;
        els.stationList.append(option);
      }
      els.stationsHint.textContent = `该时次共 ${stations.length} 个站点，输入站号时可在下拉中选择。`;
    } catch (err) {
      els.stationsHint.textContent = `站点列表加载失败：${err.message}`;
    }
  }

  function convert(value, kind, display) {
    if (kind === "wind") return value * WIND_FACTOR[display.wind_unit || "m/s"];
    if (kind === "height") return value * HEIGHT_FACTOR[display.height_unit || "m"];
    return value;
  }

  function displayUnit(unit, kind, display) {
    if (kind === "wind") return display.wind_unit || "m/s";
    if (kind === "height") return display.height_unit || "m";
    return unit;
  }

  function formatValue(entry, decimals, kind, display, formatter) {
    if (!entry || entry.status !== "ok" || entry.value === null) return { text: "—", na: true, title: entry ? entry.status : "missing" };
    const value = convert(entry.value, kind, display);
    const text = formatter ? formatter(value) : value.toFixed(decimals);
    return { text, na: false, title: "" };
  }

  const ROWS = {
    气块: [
      ["CAPE 地表（SB）", (r) => r.parcels.sb.cape, 0, "J/kg"], ["CIN 地表（SB）", (r) => r.parcels.sb.cin, 0, "J/kg"],
      ["LCL 离地（SB）", (r) => r.parcels.sb.lcl_z_agl, 0, "m", "height"], ["LI（SB）", (r) => r.parcels.sb.li, 1, "K"],
      ["CAPE 混合层（ML）", (r) => r.parcels.ml.cape, 0, "J/kg"], ["CIN 混合层（ML）", (r) => r.parcels.ml.cin, 0, "J/kg"],
      ["LCL 离地（ML）", (r) => r.parcels.ml.lcl_z_agl, 0, "m", "height"], ["LI（ML）", (r) => r.parcels.ml.li, 1, "K"],
      ["CAPE 最不稳定（MU）", (r) => r.parcels.mu.cape, 0, "J/kg"], ["CIN 最不稳定（MU）", (r) => r.parcels.mu.cin, 0, "J/kg"],
      ["LCL 离地（MU）", (r) => r.parcels.mu.lcl_z_agl, 0, "m", "height"], ["MU 气块起始气压", (r) => r.parcels.mu.p0, 0, "hPa"],
    ],
    稳定度与湿度: [
      ["肖尔特指数", (r) => r.indices.showalter, 1, "K"], ["K 指数", (r) => r.indices.k_index, 1, "K"],
      ["垂直总量 VT", (r) => r.indices.vertical_totals, 1, "K"], ["横向总量 CT", (r) => r.indices.cross_totals, 1, "K"],
      ["总总量 TT", (r) => r.indices.total_totals, 1, "K"], ["SWEAT", (r) => r.indices.sweat_index, 1, ""],
      ["可降水量 PWAT", (r) => r.indices.pwat, 1, "mm"], ["DCAPE", (r) => r.indices.dcape, 0, "J/kg"],
      ["DCAPE 下沉源气压", (r) => r.indices.dcape_source_p, 0, "hPa"],
    ],
    层次: [
      ["LCL 气压", (r) => r.levels.lcl.pressure_hpa, 0, "hPa"], ["LCL 高度（AGL）", (r) => r.levels.lcl.height_m_agl, 0, "m", "height"],
      ["LFC 气压", (r) => r.levels.lfc.pressure_hpa, 0, "hPa"], ["LFC 高度（AGL）", (r) => r.levels.lfc.height_m_agl, 0, "m", "height"],
      ["EL 气压", (r) => r.levels.el.pressure_hpa, 0, "hPa"], ["EL 高度（AGL）", (r) => r.levels.el.height_m_agl, 0, "m", "height"],
      ["CCL 气压", (r) => r.levels.ccl.pressure_hpa, 0, "hPa"], ["对流温度", (r) => r.levels.convective_temperature, 1, "℃"],
      ["0 ℃ 层高度（AGL）", (r) => r.levels.hgt_0c.height_m_agl, 0, "m", "height"],
      ["−10 ℃ 层高度（AGL）", (r) => r.levels.hgt_m10c.height_m_agl, 0, "m", "height"],
      ["−20 ℃ 层高度（AGL）", (r) => r.levels.hgt_m20c.height_m_agl, 0, "m", "height"],
      ["湿球 0 ℃ 层高度（AGL）", (r) => r.levels.wbz.height_m_agl, 0, "m", "height"],
      ["冰雹区厚度", (r) => r.levels.hail_zone_depth, 0, "m", "height"],
      ["暖鼻", (r) => r.levels.warm_nose.present, 0, "", null, (v) => (v === 1 ? "有" : "无")],
    ],
    风场: [
      ["0–1 km 深层剪切", (r) => r.wind.bulk_shear_1km.magnitude, 1, "m/s", "wind"],
      ["0–3 km 深层剪切", (r) => r.wind.bulk_shear_3km.magnitude, 1, "m/s", "wind"],
      ["0–6 km 深层剪切", (r) => r.wind.bulk_shear_6km.magnitude, 1, "m/s", "wind"],
      ["0–8 km 深层剪切", (r) => r.wind.bulk_shear_8km.magnitude, 1, "m/s", "wind"],
      ["0–6 km 平均风", (r) => r.wind.mean_wind_0_6km.magnitude, 1, "m/s", "wind"],
      ["RM 风暴运动", (r) => r.wind.storm_motion_rm.magnitude, 1, "m/s", "wind"],
      ["LM 风暴运动", (r) => r.wind.storm_motion_lm.magnitude, 1, "m/s", "wind"],
      ["0–1 km SRH", (r) => r.wind.srh_1km.total, 0, "m²/s²"], ["0–3 km SRH", (r) => r.wind.srh_3km.total, 0, "m²/s²"],
      ["有效入流层底（气压）", (r) => r.wind.effective_inflow_layer.bottom_pressure_hpa, 0, "hPa"],
      ["有效入流层顶（气压）", (r) => r.wind.effective_inflow_layer.top_pressure_hpa, 0, "hPa"],
      ["有效 SRH", (r) => r.wind.srh_effective.total, 0, "m²/s²"],
      ["有效深层剪切", (r) => r.wind.bulk_shear_effective.magnitude, 1, "m/s", "wind"],
      ["0–1 km 风暴相对风", (r) => r.wind.srw_1km.magnitude, 1, "m/s", "wind"],
      ["临界角", (r) => r.wind.critical_angle, 0, "°"],
    ],
  };

  function renderTables(result, display) {
    els.tables.innerHTML = "";
    for (const [group, rows] of Object.entries(ROWS)) {
      const block = document.createElement("section");
      const heading = document.createElement("h3");
      heading.textContent = group;
      const table = document.createElement("table");
      table.className = "indices";
      const header = document.createElement("tr");
      for (const text of ["指标", "", "单位"]) {
        const th = document.createElement("th");
        th.textContent = text;
        th.className = text === "单位" ? "unit" : "";
        header.append(th);
      }
      table.append(header);
      for (const [label, pick, decimals, unit, kind, formatter] of rows) {
        const formatted = formatValue(pick(result), decimals, kind, display, formatter);
        const tr = document.createElement("tr");
        if (formatted.na) tr.className = "na";
        const name = document.createElement("td");
        name.textContent = label;
        const value = document.createElement("td");
        value.className = "num";
        value.textContent = formatted.text;
        value.title = formatted.title;
        const unitCell = document.createElement("td");
        unitCell.className = "unit";
        unitCell.textContent = formatted.na ? "" : displayUnit(unit, kind, display);
        tr.append(name, value, unitCell);
        table.append(tr);
      }
      block.append(heading, table);
      els.tables.append(block);
    }
  }

  function figureSource(base, extension, display) {
    const query = displayParams();
    return `${base}.${extension}${query.toString() ? `?${query}` : ""}`;
  }

  function renderFigures(result, display) {
    els.figures.innerHTML = "";
    for (const figure of result.figures) {
      const base = figure.url.replace(/\.[a-z]+$/, "");
      const figureEl = document.createElement("figure");
      const img = document.createElement("img");
      img.alt = FIGURE_LABELS[figure.id] || figure.id;
      img.src = figureSource(base, display.format || figure.format, display);
      const caption = document.createElement("figcaption");
      const name = document.createElement("span");
      name.textContent = img.alt;
      const link = document.createElement("a");
      link.href = img.src;
      link.target = "_blank";
      link.rel = "noopener";
      link.textContent = "新窗口打开";
      caption.append(name, link);
      figureEl.append(img, caption);
      els.figures.append(figureEl);
    }
  }

  function formatUtc(iso) {
    return iso ? `${iso.slice(0, 10)} ${iso.slice(11, 16)} UTC` : "";
  }

  function render(result, display) {
    lastResult = result;
    els.resultTitle.textContent = `${result.source.station_id || "未知站点"} ${result.source.station_name || ""}`.trim();
    const source = result.source.src ? `来源 ${result.source.src}` : "上传文件";
    els.resultMeta.textContent = `施放 ${formatUtc(result.source.launch_time_utc)} · ${source} · ${result.profile_stats.n_levels} 层 · ${result.profile_stats.granularity === "highres" ? "高分辨率" : "规定层/特征层"} · 地面基准 ${result.ground.elev_m} m（${result.ground.source}）`;
    els.warnings.innerHTML = "";
    for (const warning of result.warnings) {
      const li = document.createElement("li");
      li.textContent = `[${warning.code}] ${warning.message}`;
      els.warnings.append(li);
    }
    renderFigures(result, display);
    renderTables(result, display);
    els.resultCard.classList.remove("hidden");
  }

  function refreshDisplay() {
    if (!lastResult) {
      setStatus("尚无结果可刷新");
      return;
    }
    try {
      const options = readOptions();
      renderFigures(lastResult, options);
      renderTables(lastResult, options);
      setStatus("显示已刷新");
    } catch (err) {
      showError(err);
    }
  }

  async function analyzeUpload(event) {
    event.preventDefault();
    els.errorBox.classList.add("hidden");
    setBusy(true);
    try {
      const options = readOptions();
      const body = new FormData(els.uploadForm);
      for (const [key, value] of optionParams(options)) body.set(key, value);
      const result = await requestJSON("/api/analyze", { method: "POST", body });
      render(result, options);
      setStatus("完成");
    } catch (err) {
      showError(err);
    } finally {
      setBusy(false);
    }
  }

  async function analyzeOnline(event) {
    event.preventDefault();
    els.errorBox.classList.add("hidden");
    setBusy(true);
    try {
      const station = els.station.value.trim();
      const datetime = els.datetime.value.trim();
      if (!/^\d{5}$/.test(station)) throw new Error("站号须为五位 WMO 编号，例如 45004");
      const options = readOptions();
      const src = els.onlineForm.querySelector('[name="src"]').value;
      const params = optionParams(options);
      params.set("datetime", datetime);
      if (src !== "UNKNOWN") params.set("src", src);
      const result = await requestJSON(`/api/soundings/${encodeURIComponent(station)}?${params}`);
      render(result, options);
      setStatus("完成");
    } catch (err) {
      showError(err);
    } finally {
      setBusy(false);
    }
  }

  function initTabs() {
    for (const tab of document.querySelectorAll(".tab")) {
      tab.addEventListener("click", () => {
        for (const other of document.querySelectorAll(".tab")) other.classList.toggle("active", other === tab);
        for (const panel of document.querySelectorAll(".panel")) panel.classList.toggle("active", panel.dataset.panel === tab.dataset.tab);
      });
    }
  }

  function initOptions() {
    const motion = optionsBox.querySelector('[name="storm_motion"]');
    const uv = optionsBox.querySelector('[name="storm_motion_uv"]');
    motion.addEventListener("change", () => {
      uv.disabled = motion.value !== "user";
    });
  }

  function initDatetime() {
    const now = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    els.datetime.value = `${now.getUTCFullYear()}-${pad(now.getUTCMonth() + 1)}-${pad(now.getUTCDate())} 00:00:00`;
    els.datetime.addEventListener("change", loadStations);
  }

  async function initVersion() {
    try {
      const health = await requestJSON("/api/health");
      els.version.textContent = `v${health.version}`;
    } catch (err) {
      els.version.textContent = "";
    }
  }

  function activateTab(name) {
    for (const tab of document.querySelectorAll(".tab")) tab.classList.toggle("active", tab.dataset.tab === name);
    for (const panel of document.querySelectorAll(".panel")) panel.classList.toggle("active", panel.dataset.panel === name);
  }

  async function applyDeepLink() {
    const params = new URLSearchParams(window.location.search);
    const station = params.get("station");
    const datetime = params.get("datetime");
    if (!station || !datetime) return;
    for (const key of OPTION_KEYS) {
      const input = optionsBox.querySelector(`[name="${key}"]`);
      if (input && params.has(key)) {
        if (input.type === "checkbox") input.checked = params.get(key) === "true";
        else input.value = params.get(key);
      }
    }
    els.datetime.value = datetime;
    els.station.value = station;
    if (params.has("src")) els.onlineForm.querySelector('[name="src"]').value = params.get("src");
    activateTab("online");
    await loadStations();
    els.onlineForm.requestSubmit();
  }

  els.uploadForm.addEventListener("submit", analyzeUpload);
  els.onlineForm.addEventListener("submit", analyzeOnline);
  els.applyDisplay.addEventListener("click", refreshDisplay);
  initTabs();
  initOptions();
  initDatetime();
  initVersion();
  applyDeepLink();
})();
