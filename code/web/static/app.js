/* LitMerge 前端：无构建依赖，直接由 FastAPI 提供。 */

const state = {
  source: "builtin",
  result: null,
  tab: "groups",
  query: "",
};

const el = (tag, attrs = {}, children = []) => {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on") && typeof value === "function") {
      node.addEventListener(key.slice(2), value);
    } else node.setAttribute(key, value);
  }
  for (const child of [].concat(children)) {
    if (child === null || child === undefined || child === false) continue;
    node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
  }
  return node;
};

const setStatus = (text, kind = "") => {
  const pill = document.getElementById("status-pill");
  pill.textContent = text;
  pill.className = `pill ${kind}`;
};

const formatAuthors = (authors) =>
  (authors || []).map((author) => author.display).join("、") || "—";

const matches = (record, query) => {
  if (!query) return true;
  const haystack = [
    record.title || "",
    record.doi || "",
    record.source || "",
    record.venue || "",
    (record.authors || []).map((a) => a.display).join(" "),
  ]
    .join(" ")
    .toLowerCase();
  return haystack.includes(query.toLowerCase());
};

async function loadDatasets() {
  const meta = document.getElementById("dataset-meta");
  try {
    const response = await fetch("/api/datasets");
    const payload = await response.json();
    const dataset = (payload.datasets || [])[0];
    if (!dataset) {
      meta.textContent = "未找到内置数据集";
      return;
    }
    meta.textContent = [
      `主题：${dataset.topic}`,
      `年份：${dataset.start_year}–${dataset.end_year}`,
      `原始响应文件：${dataset.files} 个`,
      `构建时间：${dataset.built_at}`,
    ].join("\n");
  } catch (error) {
    meta.textContent = `加载失败：${error.message}`;
  }
}

function collectParameters() {
  return {
    title_similarity_threshold: Number(document.getElementById("param-similarity").value),
    max_year_gap: Number(document.getElementById("param-year-gap").value),
    identifier_title_floor: Number(document.getElementById("param-floor").value),
  };
}

async function runAnalyze() {
  const button = document.getElementById("run-button");
  button.disabled = true;
  setStatus("分析中…", "busy");
  try {
    const body = { source: state.source, parameters: collectParameters() };
    if (state.source === "text") {
      body.text = document.getElementById("text-input").value;
      body.filename = document.getElementById("filename-input").value || "inline.txt";
    }
    const response = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.detail || `请求失败（${response.status}）`);
    }
    state.result = payload;
    render();
    setStatus(`完成 · ${payload.stats.input_records} 条输入`);
  } catch (error) {
    setStatus(`失败：${error.message}`, "error");
  } finally {
    button.disabled = false;
  }
}

function renderStats(stats) {
  const dedup = stats.dedup || {};
  const items = [
    { label: "输入记录", value: stats.input_records, note: "全部来源记录" },
    { label: "质量门保留", value: stats.kept_records, note: "进入去重" },
    { label: "质量门过滤", value: stats.filtered_records, note: "非研究记录" },
    { label: "合并组", value: dedup.merged_groups, note: `涉及 ${dedup.records_in_merged_groups} 条记录` },
    { label: "疑似重复组", value: dedup.suspected_groups, note: `涉及 ${dedup.records_in_suspected_groups} 条记录` },
    { label: "输出记录", value: stats.output_records, note: `压缩比 ${(stats.reduction_ratio * 100).toFixed(1)}%` },
  ];
  const grid = document.getElementById("stat-grid");
  grid.replaceChildren(
    ...items.map((item) =>
      el("div", { class: "stat" }, [
        el("div", { class: "stat-label", text: item.label }),
        el("div", { class: "stat-value", text: String(item.value ?? "—") }),
        el("div", { class: "stat-note", text: item.note }),
      ])
    )
  );
}

function renderBars(containerId, data, total) {
  const container = document.getElementById(containerId);
  const entries = Object.entries(data || {});
  if (!entries.length) {
    container.replaceChildren(el("div", { class: "muted", text: "无数据" }));
    return;
  }
  const max = Math.max(...entries.map(([, value]) => value), 1);
  container.replaceChildren(
    ...entries.map(([name, value]) =>
      el("div", { class: "bar-row" }, [
        el("div", { text: name }),
        el("div", { class: "bar-track" }, [
          el("div", { class: "bar-fill", style: `width:${(value / max) * 100}%` }),
        ]),
        el("div", { class: "bar-value", text: String(value) }),
      ])
    )
  );
  if (total) {
    document.getElementById("source-total").textContent = total;
  }
}

function renderMember(record) {
  return el("div", { class: "member" }, [
    el("div", {}, [
      el("strong", { text: record.source }),
      ` · ${record.year ?? "年份缺失"} · ${record.doi || record.arxiv_id || "无标识符"}`,
    ]),
    el("div", { text: record.title || "（无题名）" }),
    el("div", { text: `作者：${formatAuthors(record.authors)}` }),
  ]);
}

function renderGroup(group, index) {
  const members = group.member_ids.map((id) => index[id]).filter(Boolean);
  const head = el("div", { class: "item-head" }, [
    el("span", { class: `tag ${group.kind === "merged" ? "ok" : "warn"}`, text: group.kind === "merged" ? "合并组" : "疑似重复" }),
    el("span", { class: "tag", text: group.group_id }),
    ...group.rules.map((rule) => el("span", { class: "tag rule", text: rule })),
    el("span", { class: "tag", text: `${members.length} 条记录` }),
  ]);
  const body = [
    el("div", { class: "item-title", text: members[0] ? members[0].title || "（无题名）" : "" }),
    ...members.map(renderMember),
  ];
  if (group.notes && group.notes.length) {
    body.push(el("div", { class: "member", text: `说明：${group.notes.join("；")}` }));
  }
  if (group.evidence) {
    body.push(
      el("div", { class: "evidence", text: `证据：${JSON.stringify(group.evidence)}` })
    );
  }
  return el("div", { class: "item" }, [head, ...body]);
}

function renderTable(columns, rows) {
  return el("div", { class: "table-wrap" }, [
    el("table", {}, [
      el("thead", {}, [el("tr", {}, columns.map((column) => el("th", { text: column.label })))]),
      el(
        "tbody",
        {},
        rows.map((row) =>
          el(
            "tr",
            {},
            columns.map((column) => el("td", { text: column.value(row) }))
          )
        )
      ),
    ]),
  ]);
}

function renderTab() {
  const container = document.getElementById("tab-body");
  const result = state.result;
  if (!result) return;
  const index = Object.fromEntries(result.records.map((record) => [record.record_id, record]));
  const query = state.query.trim();

  if (state.tab === "groups" || state.tab === "suspected") {
    const kind = state.tab === "groups" ? "merged" : "suspected";
    const groups = result.groups.filter((group) => group.kind === kind);
    const filtered = groups.filter((group) =>
      group.member_ids.some((id) => index[id] && matches(index[id], query))
    );
    if (!filtered.length) {
      container.replaceChildren(el("div", { class: "muted", text: "没有符合条件的组" }));
      return;
    }
    container.replaceChildren(...filtered.map((group) => renderGroup(group, index)));
    return;
  }

  if (state.tab === "filtered") {
    const rows = result.filter_decisions
      .filter((decision) => !decision.kept)
      .map((decision) => ({ decision, record: index[decision.record_id] }))
      .filter((item) => item.record && matches(item.record, query));
    if (!rows.length) {
      container.replaceChildren(el("div", { class: "muted", text: "没有被过滤的记录" }));
      return;
    }
    container.replaceChildren(
      renderTable(
        [
          { label: "来源", value: (item) => item.record.source },
          { label: "类型", value: (item) => item.record.record_type || "—" },
          { label: "题名", value: (item) => item.record.title || "—" },
          { label: "年份", value: (item) => String(item.record.year ?? "—") },
          { label: "DOI", value: (item) => item.record.doi || "—" },
          { label: "过滤原因", value: (item) => item.decision.reasons.join("、") },
        ],
        rows
      )
    );
    return;
  }

  if (state.tab === "merged") {
    const rows = result.merged.filter((item) =>
      matches(
        {
          title: item.title,
          doi: item.doi,
          source: item.sources.join(" "),
          venue: item.venue,
          authors: item.authors,
        },
        query
      )
    );
    if (!rows.length) {
      container.replaceChildren(el("div", { class: "muted", text: "没有符合条件的记录" }));
      return;
    }
    container.replaceChildren(
      renderTable(
        [
          { label: "题名", value: (item) => item.title || "—" },
          { label: "作者", value: (item) => formatAuthors(item.authors) },
          { label: "年份", value: (item) => String(item.year ?? "—") },
          { label: "DOI", value: (item) => item.doi || item.arxiv_id || "—" },
          { label: "来源", value: (item) => item.sources.join(" + ") },
          { label: "合并自", value: (item) => `${item.merged_from.length} 条` },
        ],
        rows
      )
    );
    return;
  }

  const exports = [
    { fmt: "json", label: "导出 JSON" },
    { fmt: "groups", label: "导出分组 CSV" },
    { fmt: "filtered", label: "导出质量门 CSV" },
    { fmt: "merged", label: "导出统一记录 CSV" },
    { fmt: "markdown", label: "导出 Markdown 报告" },
  ];
  container.replaceChildren(
    el("div", { class: "item" }, [
      el("div", { class: "item-head" }, [
        el("span", { class: "tag", text: `数据集：${result.dataset}` }),
        el("span", { class: "tag", text: `结果编号：${result.result_id}` }),
      ]),
      el("div", { class: "export-row" }, [
        ...exports.map((item) =>
          el("button", {
            text: item.label,
            onclick: () => downloadExport(item.fmt),
          })
        ),
      ]),
      el("p", {
        class: "hint",
        text: "结果只保存在服务内存中，导出完成后可以继续分析其他数据。",
      }),
    ]),
    el("div", { class: "item" }, [
      el("div", { class: "item-title", text: "本次参数" }),
      el("pre", { class: "code", text: JSON.stringify(result.parameters, null, 2) }),
    ]),
    el("div", { class: "item" }, [
      el("div", { class: "item-title", text: "统计明细" }),
      el("pre", { class: "code", text: JSON.stringify(result.stats, null, 2) }),
    ])
  );
}

async function downloadExport(format) {
  if (!state.result) return;
  setStatus("导出中…", "busy");
  try {
    const response = await fetch(`/api/export/${state.result.result_id}/${format}`);
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.detail || `导出失败（${response.status}）`);
    }
    const blob = await response.blob();
    const disposition = response.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="([^"]+)"/);
    const filename = match ? match[1] : `litmerge-${format}`;
    const url = URL.createObjectURL(blob);
    const anchor = el("a", { href: url, download: filename });
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
    setStatus("导出完成");
  } catch (error) {
    setStatus(`导出失败：${error.message}`, "error");
  }
}

function render() {
  const result = state.result;
  document.getElementById("empty-state").classList.add("hidden");
  document.getElementById("result").classList.remove("hidden");
  renderStats(result.stats);
  const bySource = result.stats.by_source || {};
  const total = Object.values(bySource).reduce((sum, value) => sum + value, 0);
  renderBars("source-bars", bySource, `共 ${total} 条`);
  renderBars("filter-bars", result.stats.filter_reasons || {});
  renderBars("rule-bars", result.stats.pair_rules || {});
  renderTab();
}

function bindEvents() {
  document.getElementById("run-button").addEventListener("click", runAnalyze);

  for (const button of document.querySelectorAll(".seg")) {
    button.addEventListener("click", () => {
      for (const other of document.querySelectorAll(".seg")) other.classList.remove("active");
      button.classList.add("active");
      state.source = button.dataset.source;
      document
        .getElementById("source-builtin")
        .classList.toggle("hidden", state.source !== "builtin");
      document.getElementById("source-text").classList.toggle("hidden", state.source !== "text");
    });
  }

  for (const button of document.querySelectorAll(".tab")) {
    button.addEventListener("click", () => {
      for (const other of document.querySelectorAll(".tab")) other.classList.remove("active");
      button.classList.add("active");
      state.tab = button.dataset.tab;
      renderTab();
    });
  }

  document.getElementById("search-input").addEventListener("input", (event) => {
    state.query = event.target.value;
    renderTab();
  });

  document.getElementById("file-input").addEventListener("change", async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    document.getElementById("filename-input").value = file.name;
    document.getElementById("text-input").value = await file.text();
  });
}

bindEvents();
loadDatasets();
