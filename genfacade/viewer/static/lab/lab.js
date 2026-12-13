// GenFacade Lab — внутренний инженерный пульт (gf#536).
// 4 вкладки: Прогоны (список + инспектор 3D/АР/I-O/валидатор), Датасеты, Каталог, Метрики.

import { toast } from "/static/dom.js";
import { HouseStage } from "/static/house3d.js";
import { SvgStage } from "/static/stage.js";

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k.startsWith("data-")) node.setAttribute(k, v);
    else node[k] = v;
  }
  for (const ch of children.flat()) {
    if (ch == null || ch === "" || ch === false) continue;
    node.append(ch instanceof Node ? ch : document.createTextNode(String(ch)));
  }
  return node;
}

const root = document.getElementById("lab-root");
const nav = document.getElementById("lab-nav");
const state = {
  tab: "runs", runId: null, subtab: "overview",
  dsSource: "synthetic", dsMode: "", dsQuery: "",
  catTab: "styles", stage3d: null,
  runsCache: [],
};

async function getJson(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

function setActiveNav(tab) {
  state.tab = tab;
  nav.querySelectorAll(".lab-nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tab);
  });
}

function dispose3D() {
  if (state.stage3d) {
    state.stage3d.dispose?.();
    state.stage3d = null;
  }
}

function swatches(colors) {
  const wrap = el("div", { className: "lab-swatches" });
  for (const hex of colors || []) {
    wrap.append(el("span", { className: "lab-sw", style: `background:${hex}`, title: hex }));
  }
  return wrap;
}

// ===== 1. ПРОГОНЫ (СПИСОК) =====

async function renderRuns() {
  dispose3D();
  state.runId = null;
  root.replaceChildren(el("div", { className: "lab-panel lab-glass lab-empty" }, "Загрузка прогонов…"));
  const data = await getJson("/api/lab/runs");
  state.runsCache = data.runs || [];

  const panel = el("div", { className: "lab-panel lab-glass" });
  const search = el("input", { className: "lab-input", type: "search", placeholder: "Поиск по ID, промпту, стилю…" });
  const tbody = el("tbody");

  const drawRows = () => {
    const q = search.value.trim().toLowerCase();
    const list = state.runsCache.filter((r) =>
      !q || `${r.id} ${r.prompt} ${r.style} ${r.plan}`.toLowerCase().includes(q)
    );
    tbody.replaceChildren();
    if (!list.length) {
      tbody.append(el("tr", {}, el("td", { colSpan: 7, className: "lab-empty" }, "Прогонов не найдено")));
      return;
    }
    for (const r of list) {
      const valCls = r.errors > 0 ? "lab-tag-err" : (r.warnings > 0 ? "lab-tag-warn" : "lab-tag-ok");
      const tr = el("tr", { className: "clickable" },
        el("td", {},
          el("div", { className: "lab-mono", style: "font-weight:600" }, r.id),
          el("div", { className: "lab-mono", style: "font-size:11px;color:var(--lab-muted)" }, r.date || "—"),
        ),
        el("td", {},
          el("div", {}, r.plan || "—"),
          r.mode ? el("span", { className: "lab-tag" }, r.mode) : "",
        ),
        el("td", {},
          el("div", {}, r.prompt || "—"),
          el("div", { className: "lab-mono", style: "font-size:11px;color:var(--lab-accent)" }, `версий: ${r.versions}`),
        ),
        el("td", {},
          el("div", { style: "margin-bottom:4px" }, [r.style, r.roof, r.floors ? `${r.floors} эт.` : ""].filter(Boolean).join(" · ") || "—"),
          swatches(r.palette),
        ),
        el("td", {},
          el("span", { className: "lab-tag lab-tag-accent" }, r.step1_model), " ",
          el("span", { className: "lab-tag" }, r.step4_model),
        ),
        el("td", {}, el("span", { className: `lab-tag lab-mono ${valCls}` }, `${r.errors} ош. · ${r.warnings} пред.`)),
        el("td", { className: `lab-num ${r.harmony >= 0.8 ? "lab-best" : ""}` }, r.harmony != null ? r.harmony.toFixed(2) : "—"),
      );
      tr.addEventListener("click", () => openRun(r.id));
      tbody.append(tr);
    }
  };
  search.addEventListener("input", drawRows);

  const table = el("table", { className: "lab-table" },
    el("thead", {}, el("tr", {},
      el("th", {}, "Прогон"), el("th", {}, "План / Режим"), el("th", {}, "Промпт и версии"),
      el("th", {}, "Стиль и палитра"), el("th", {}, "Модели (Ш1 / Ш4)"),
      el("th", {}, "Валидатор"), el("th", { className: "lab-num" }, "OKLCH"),
    )),
    tbody,
  );
  panel.append(
    el("div", { className: "lab-toolbar" },
      el("div", { className: "lab-filters" }, search),
      el("div", { className: "lab-pills" },
        el("span", { className: "lab-tag" }, "Всего: ", el("strong", { className: "lab-mono" }, String(data.total))),
        el("span", { className: "lab-tag lab-tag-ok" }, "Без ошибок: ", el("strong", { className: "lab-mono" }, String(data.ok))),
      ),
    ),
    el("div", { className: "lab-table-wrap" }, table),
  );
  drawRows();
  root.replaceChildren(panel);
}

// ===== 1B. ИНСПЕКТОР ПРОГОНА =====

async function openRun(runId) {
  dispose3D();
  state.runId = runId;
  state.subtab = "overview";
  root.replaceChildren(el("div", { className: "lab-panel lab-glass lab-empty" }, `Загрузка ${runId}…`));
  const detail = await getJson(`/api/lab/runs/${encodeURIComponent(runId)}`);
  const s = detail.summary;

  const backBtn = el("button", { className: "lab-btn", type: "button" }, "← Все прогоны");
  backBtn.addEventListener("click", () => renderRuns());

  const crumb = el("div", { className: "lab-crumb" },
    backBtn,
    el("span", { className: "lab-mono", style: "font-size:14px;font-weight:600" }, s.id),
    el("span", { className: `lab-tag lab-mono ${s.errors ? "lab-tag-err" : "lab-tag-ok"}` }, `${s.errors} ош. · ${s.warnings} пред.`),
    el("span", { className: "lab-tag lab-tag-accent" }, `${s.step1_model} + ${s.step4_model}`),
  );
  if (detail.ifc_url) {
    crumb.append(el("a", { className: "lab-btn", href: detail.ifc_url, style: "margin-left:auto" }, "IFC4"));
  }
  if (detail.dxf_url) {
    crumb.append(el("a", { className: "lab-btn", href: detail.dxf_url }, "DXF"));
  }

  // Левая колонка: мета + переписка версий
  const metaPanel = el("div", { className: "lab-panel lab-glass" },
    el("h3", { className: "lab-h" }, "Мета-информация"),
    el("div", { className: "lab-meta" },
      el("span", { className: "lab-meta-k" }, "План"), el("span", { className: "lab-meta-v lab-mono" }, s.plan || "—"),
      el("span", { className: "lab-meta-k" }, "Режим"), el("span", { className: "lab-meta-v" }, s.mode || "—"),
      el("span", { className: "lab-meta-k" }, "Стиль / Крыша"), el("span", { className: "lab-meta-v" }, `${s.style || "—"} · ${s.roof || "—"} · ${s.floors || "—"} эт.`),
      el("span", { className: "lab-meta-k" }, "Шаг 1 / Шаг 4"), el("span", { className: "lab-meta-v lab-mono" }, `${s.step1_model} / ${s.step4_model}`),
      el("span", { className: "lab-meta-k" }, "OKLCH"), el("span", { className: "lab-meta-v lab-mono lab-best" }, s.harmony != null ? s.harmony.toFixed(2) : "—"),
      el("span", { className: "lab-meta-k" }, "Палитра"), swatches(s.palette),
    ),
  );

  const chatPanel = el("div", { className: "lab-panel lab-glass" },
    el("h3", { className: "lab-h" }, "Сообщения и версии", el("span", { className: "lab-mono" }, `v${(detail.history?.versions || []).length || 1}`)),
  );
  const versions = detail.history?.versions || [];
  if (versions.length) {
    for (const v of versions) {
      if (v.prompt) {
        chatPanel.append(el("div", { className: "lab-chat-item lab-chat-u" },
          el("div", { className: "lab-chat-ver" }, `v${v.version}`), v.prompt));
      }
      if (v.reply) {
        const box = el("div", { className: "lab-chat-item lab-chat-b" }, v.reply);
        if (v.unsupported?.length) {
          box.append(el("div", { style: "margin-top:4px" },
            el("span", { className: "lab-tag lab-tag-warn" }, `unsupported: ${v.unsupported.join(", ")}`)));
        }
        chatPanel.append(box);
      }
    }
  } else if (s.prompt) {
    chatPanel.append(el("div", { className: "lab-chat-item lab-chat-u" }, s.prompt));
  }

  // Правая колонка с подвкладками
  const rightPanel = el("div", { className: "lab-panel lab-glass" });
  const subHost = el("div");
  const subBar = el("div", { className: "lab-subtabs" });
  const subs = [
    ["overview", "3D и Чертёж АР"],
    ["step1", "Шаг 1 · Spec JSON"],
    ["step4", "Шаг 4–5 · Модель и Валидатор"],
    ["trace", "Трасса 1 → 6"],
  ];

  const renderSub = async (key) => {
    dispose3D();
    subBar.querySelectorAll(".lab-subtab").forEach((b) => b.classList.toggle("active", b.dataset.sub === key));
    if (key === "overview") {
      const box3d = el("div", { className: "lab-viewport" }, el("span", { className: "lab-viewport-label" }, "3D-модель (Three.js)"));
      const boxAr = el("div", { className: "lab-viewport" }, el("span", { className: "lab-viewport-label" }, "Чертёж АР (SVG)"));
      subHost.replaceChildren(el("div", { className: "lab-split" }, box3d, boxAr));
      if (detail.house3d_url) {
        try {
          const h3d = await getJson(detail.house3d_url);
          state.stage3d = new HouseStage(box3d, { mode: "presentation" });
          state.stage3d.load(h3d);
        } catch (err) {
          box3d.append(el("div", { className: "lab-empty" }, `3D недоступен: ${err.message}`));
        }
      }
      const svgUrl = detail.ar_svg_url || detail.sheet_svg_url;
      if (svgUrl) {
        try {
          const r = await fetch(svgUrl);
          if (r.ok) {
            const stage = new SvgStage(boxAr);
            stage.setSvg(await r.text());
          }
        } catch (err) {
          boxAr.append(el("div", { className: "lab-empty" }, `SVG недоступен: ${err.message}`));
        }
      }
    } else if (key === "step1") {
      subHost.replaceChildren(
        el("div", { className: "lab-h" }, "Параметры дома (spec.json)"),
        el("pre", { className: "lab-code" }, JSON.stringify(detail.spec || {}, null, 2)),
      );
    } else if (key === "step4") {
      subHost.replaceChildren(
        el("div", { className: "lab-split" },
          el("div", {},
            el("div", { className: "lab-h" }, "Шаг 4 · Раскладка (layout + фасады)"),
            el("pre", { className: "lab-code" }, JSON.stringify({ layout: detail.layout, facades: detail.facades }, null, 2)),
          ),
          el("div", {},
            el("div", { className: "lab-h" }, `Шаг 5 · Валидатор (${detail.violations.length})`),
            el("pre", { className: "lab-code" }, JSON.stringify(detail.violations, null, 2)),
          ),
        ),
      );
    } else {
      const wrap = el("div");
      for (const st of detail.steps || []) {
        wrap.append(el("div", { className: "lab-step-row" },
          el("div", { className: "lab-step-num" }, String(st.n ?? "?")),
          el("strong", {}, st.title || st.name || "Шаг"),
          el("span", { className: "lab-mono" }, st.json || st.svg || "—"),
          el("span", { className: "lab-tag lab-tag-ok" }, "ok"),
        ));
      }
      if (!detail.steps?.length) wrap.append(el("div", { className: "lab-empty" }, "Шаги трассы не записаны"));
      subHost.replaceChildren(wrap);
    }
  };

  for (const [k, label] of subs) {
    const btn = el("button", { className: "lab-subtab", type: "button", "data-sub": k }, label);
    btn.addEventListener("click", () => renderSub(k));
    subBar.append(btn);
  }
  rightPanel.append(subBar, subHost);

  root.replaceChildren(
    crumb,
    el("div", { className: "lab-inspector" },
      el("div", { style: "display:flex;flex-direction:column;gap:14px" }, metaPanel, chatPanel),
      rightPanel,
    ),
  );
  await renderSub("overview");
}

function makeInfoCard(titleText, rightNode, extraNodes, thumbNode) {
  const body = el("div", { className: "lab-card-body" },
    el("div", { className: "lab-card-title" }, el("span", { className: "lab-mono" }, titleText), rightNode || ""),
    ...(extraNodes || []),
  );
  return thumbNode
    ? el("div", { className: "lab-card" }, thumbNode, body)
    : el("div", { className: "lab-card" }, body);
}

function makeThumbCard(imgUrl, altText, titleText, badgeText, badgeCls, metaText) {
  const badge = badgeText ? el("span", { className: `lab-tag lab-mono ${badgeCls || ""}` }, badgeText) : null;
  const extra = metaText ? [el("div", { className: "lab-card-meta lab-mono" }, metaText)] : [];
  const thumb = el("div", { className: "lab-thumb" }, el("img", { src: imgUrl, alt: altText, loading: "lazy" }));
  return makeInfoCard(titleText, badge, extra, thumb);
}

async function renderDatasets() {
  dispose3D();
  const url = `/api/lab/datasets?source=${encodeURIComponent(state.dsSource)}&mode=${encodeURIComponent(state.dsMode)}&q=${encodeURIComponent(state.dsQuery)}`;
  const data = await getJson(url);

  const panel = el("div", { className: "lab-panel lab-glass" });
  const pills = el("div", { className: "lab-pills" });
  const sources = [
    ["synthetic", "Синтетика шага 4", data.counts.synthetic],
    ["step1", "Корпус шага 1", data.counts.step1],
    ["stroim", "строим.дом.рф", data.counts.stroim],
    ["buildingnet", "BuildingNet", data.counts.buildingnet],
  ];
  for (const [k, label, cnt] of sources) {
    const btn = el("button", {
      className: `lab-pill${state.dsSource === k ? " active" : ""}`, type: "button",
    }, label, el("span", { className: "lab-cnt" }, String(cnt)));
    btn.addEventListener("click", () => { state.dsSource = k; state.dsMode = ""; renderDatasets(); });
    pills.append(btn);
  }

  const search = el("input", {
    className: "lab-input", type: "search", value: state.dsQuery, placeholder: "Фильтр по ID, стилю, тексту…",
  });
  search.addEventListener("change", () => { state.dsQuery = search.value; renderDatasets(); });

  const body = el("div");
  if (!data.items.length) {
    body.append(el("div", { className: "lab-empty" }, "Нет элементов по текущему фильтру"));
  } else if (state.dsSource === "step1") {
    const tb = el("tbody");
    for (const r of data.items) {
      tb.append(el("tr", {},
        el("td", { className: "lab-mono" }, r.id),
        el("td", {}, el("span", { className: "lab-tag lab-tag-accent" }, r.mode)),
        el("td", { className: "lab-mono" }, r.lang),
        el("td", {}, r.prompt),
        el("td", { className: "lab-mono", style: "max-width:440px;word-break:break-word" }, JSON.stringify(r.response.patch || r.response)),
      ));
    }
    body.append(el("div", { className: "lab-table-wrap" },
      el("table", { className: "lab-table" },
        el("thead", {}, el("tr", {}, el("th", {}, "ID"), el("th", {}, "Режим"), el("th", {}, "Язык"), el("th", {}, "Промпт"), el("th", {}, "Эталонный JSON"))),
        tb,
      ),
    ));
  } else if (state.dsSource === "stroim") {
    const grid = el("div", { className: "lab-cards-4" });
    for (const it of data.items) {
      grid.append(makeThumbCard(it.thumb_url, it.id, `#${it.id}`, `${it.facades}ф · ${it.plans}п`, "lab-tag-ok", ""));
    }
    body.append(grid);
  } else {
    const grid = el("div", { className: "lab-cards-4" });
    for (const it of data.items) {
      const meta = [it.style, it.roof, `${it.floors} эт.`, `${it.openings} пр.`].filter(Boolean).join(" · ");
      grid.append(makeThumbCard(it.preview_url, it.id, it.id, it.split, "", meta));
    }
    body.append(grid);
  }

  panel.append(el("div", { className: "lab-toolbar" }, pills, el("div", { className: "lab-filters" }, search)), body);
  root.replaceChildren(panel);
}

// ===== 3. КАТАЛОГ =====

async function renderCatalog() {
  dispose3D();
  const data = await getJson("/api/lab/catalog");
  const panel = el("div", { className: "lab-panel lab-glass" });
  const tabs = [
    ["styles", "Стили и палитры", data.styles.length],
    ["environments", "Окружения", data.environments.length],
    ["doors", "Двери", data.doors.length],
    ["window_grids", "Раскладки окон", data.window_grids.length],
    ["roofs", "Крыши", data.roofs.length],
    ["wall_decor", "Декор стен", data.wall_decor.length],
    ["materials", "Материалы", data.materials.length],
  ];
  const pills = el("div", { className: "lab-pills" });
  for (const [k, label, cnt] of tabs) {
    const btn = el("button", { className: `lab-pill${state.catTab === k ? " active" : ""}`, type: "button" },
      label, el("span", { className: "lab-cnt" }, String(cnt)));
    btn.addEventListener("click", () => { state.catTab = k; renderCatalog(); });
    pills.append(btn);
  }

  const grid = el("div", { className: "lab-cards-4" });
  if (state.catTab === "styles") {
    for (const s of data.styles) {
      const badge = s.harmony != null ? el("span", { className: "lab-tag lab-mono lab-tag-ok" }, s.harmony.toFixed(2)) : "";
      grid.append(makeInfoCard(s.id, badge, [swatches(s.palette), el("div", { className: "lab-card-meta lab-mono" }, s.roofs.join(" · "))]));
    }
  } else if (state.catTab === "materials") {
    for (const m of data.materials) {
      grid.append(makeInfoCard(m.id, swatches([m.color]), [el("div", { className: "lab-card-meta lab-mono" }, m.color)]));
    }
  } else {
    for (const val of data[state.catTab] || []) {
      grid.append(makeInfoCard(String(val), null, []));
    }
  }

  panel.append(el("div", { className: "lab-toolbar" }, pills), grid);
  root.replaceChildren(panel);
}

// ===== 4. МЕТРИКИ =====

function parseMdTable(md) {
  const lines = md.split("\n").map((l) => l.trim()).filter((l) => l.startsWith("|"));
  if (lines.length < 3) return null;
  const splitRow = (line) => line.slice(1, -1).split("|").map((c) => c.trim());
  return { headers: splitRow(lines[0]), rows: lines.slice(2).map(splitRow) };
}

function buildLossSvg(points) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 420 170");
  svg.style.cssText = "width:100%;height:170px;background:#fffdf9;border:1px solid var(--lab-border-in);border-radius:11px";
  const losses = points.map((p) => Number(p.loss || 0));
  const maxL = Math.max(...losses, 0.5);
  const coords = points.map((p, i) => {
    const x = 44 + (points.length > 1 ? (i / (points.length - 1)) * 348 : 174);
    const y = 142 - (Number(p.loss || 0) / maxL) * 116;
    return [x, y, p];
  });
  const poly = document.createElementNS(ns, "polyline");
  poly.setAttribute("fill", "none");
  poly.setAttribute("stroke", "#a16207");
  poly.setAttribute("stroke-width", "2.5");
  poly.setAttribute("points", coords.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" "));
  svg.append(poly);
  for (const [x, y, p] of coords) {
    const c = document.createElementNS(ns, "circle");
    c.setAttribute("cx", x.toFixed(1));
    c.setAttribute("cy", y.toFixed(1));
    c.setAttribute("r", "4");
    c.setAttribute("fill", "#a16207");
    svg.append(c);
    const t = document.createElementNS(ns, "text");
    t.setAttribute("x", (x - 16).toFixed(1));
    t.setAttribute("y", "160");
    t.setAttribute("font-family", "JetBrains Mono");
    t.setAttribute("font-size", "10");
    t.setAttribute("fill", "#695f54");
    t.textContent = `ep ${p.epoch} (${p.loss})`;
    svg.append(t);
  }
  return svg;
}

async function renderMetrics() {
  dispose3D();
  const data = await getJson("/api/lab/metrics");
  const frag = el("div", { style: "display:flex;flex-direction:column;gap:14px" });

  for (const item of [...data.step1_tables, ...data.reference_tables]) {
    const parsed = parseMdTable(item.markdown);
    if (!parsed) continue;
    const copyBtn = el("button", { className: "lab-btn", type: "button" }, "Копировать Markdown");
    copyBtn.addEventListener("click", async () => {
      await navigator.clipboard.writeText(item.markdown);
      toast("Markdown скопирован");
    });
    const tb = el("tbody");
    for (const row of parsed.rows) {
      tb.append(el("tr", {}, ...row.map((cell, idx) =>
        el("td", { className: idx > 0 ? "lab-num" : "lab-mono" }, cell))));
    }
    const tbl = el("table", { className: "lab-table" },
      el("thead", {}, el("tr", {}, ...parsed.headers.map((h, idx) =>
        el("th", { className: idx > 0 ? "lab-num" : "" }, h)))),
      tb,
    );
    frag.append(el("div", { className: "lab-panel lab-glass" },
      el("div", { className: "lab-toolbar", style: "margin-bottom:10px" },
        el("h3", { className: "lab-h", style: "margin:0" }, item.name),
        copyBtn,
      ),
      el("div", { className: "lab-table-wrap" }, tbl),
    ));
  }

  for (const curve of data.loss_curves) {
    if (!curve.points?.length) continue;
    frag.append(el("div", { className: "lab-panel lab-glass" },
      el("h3", { className: "lab-h" }, `Кривая обучения · ${curve.name}`),
      buildLossSvg(curve.points),
    ));
  }

  if (!frag.childNodes.length) {
    frag.append(el("div", { className: "lab-panel lab-glass lab-empty" }, "Артефакты метрик ещё не загружены в tmp/"));
  }
  root.replaceChildren(frag);
}

// ===== НАВИГАЦИЯ =====

async function switchTab(tab) {
  setActiveNav(tab);
  try {
    if (tab === "runs") await renderRuns();
    else if (tab === "datasets") await renderDatasets();
    else if (tab === "catalog") await renderCatalog();
    else if (tab === "metrics") await renderMetrics();
  } catch (err) {
    root.replaceChildren(el("div", { className: "lab-panel lab-glass lab-empty" }, `Ошибка: ${err.message}`));
  }
}

nav.querySelectorAll(".lab-nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});
document.getElementById("lab-brand").addEventListener("click", (e) => {
  e.preventDefault();
  switchTab("runs");
});

switchTab("runs");
