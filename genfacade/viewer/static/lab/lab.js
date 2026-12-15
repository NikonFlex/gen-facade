// @ts-check
/** @typedef {import("/static/gen/openapi").components["schemas"]} Schemas */
// GenFacade Lab — внутренний инженерный пульт (gf#536).
// 4 вкладки: Прогоны (превью + инспектор 3D/АР/I-O/валидатор), Датасеты (пагинация + 3D),
// Каталог (все элементы с SVG + 3D), Метрики.

import { api } from "/static/gen/api.js";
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
const PAGE_SIZE = 24;
const state = {
  tab: "runs", runId: null,
  dsSource: "synthetic", dsMode: "", dsQuery: "", dsOffset: 0,
  catTab: "styles", stage3d: null, modalStage: null, house3dLook: null,
  /** @type {Schemas["Summary"][]} */
  runsCache: [],
};

async function getHouse3dLook() {
  if (!state.house3dLook) {
    const opts = await api("GET", "/api/options", { signal: tabAbort?.signal });
    state.house3dLook = opts.house3d || {};
  }
  return state.house3dLook;
}

let tabSeq = 0;
let tabAbort = null;

function isCurrentTab(seq) {
  return seq == null || seq === tabSeq;
}

function setActiveNav(tab) {
  state.tab = tab;
  nav.querySelectorAll(".lab-nav-btn").forEach((b) => {
    b.classList.toggle("active", b.getAttribute("data-tab") === tab);
  });
}

function dispose3D() {
  if (state.stage3d) {
    state.stage3d.dispose?.();
    state.stage3d = null;
  }
}

function closeModal() {
  if (state.modalStage) {
    state.modalStage.dispose?.();
    state.modalStage = null;
  }
  document.getElementById("lab-modal-backdrop")?.remove();
}

async function open3DModal(title, house3dUrl, svgUrl, envOverride = null) {
  closeModal();
  const body = el("div", { className: "lab-modal-body" });
  let light = "day";
  const lightBtn = el("button", { className: "lab-btn", type: "button" }, "Закат");
  const viewBtn = svgUrl ? el("button", { className: "lab-btn", type: "button" }, "Чертёж SVG") : null;
  const closeBtn = el("button", { className: "lab-btn", type: "button" }, "Закрыть ✕");
  closeBtn.addEventListener("click", closeModal);

  const modal = el("div", { className: "lab-modal lab-glass" },
    el("div", { className: "lab-modal-head" },
      el("span", { className: "lab-mono", style: "font-weight:600" }, title),
      el("div", { style: "display:flex;gap:6px" }, lightBtn, viewBtn, closeBtn),
    ),
    body,
  );
  const backdrop = el("div", { id: "lab-modal-backdrop", className: "lab-modal-backdrop" }, modal);
  backdrop.addEventListener("click", (e) => { if (e.target === backdrop) closeModal(); });
  document.body.append(backdrop);

  let mode = "3d";
  const showMode = async (next) => {
    mode = next;
    if (state.modalStage) {
      state.modalStage.dispose?.();
      state.modalStage = null;
    }
    const vp = el("div", { className: "lab-viewport" });
    body.replaceChildren(vp);
    if (mode === "3d") {
      lightBtn.hidden = false;
      if (viewBtn) viewBtn.textContent = "Чертёж SVG";
      state.modalStage = new HouseStage(vp, await getHouse3dLook());
      await state.modalStage.load(house3dUrl);
      state.modalStage.setMode("presentation");
      state.modalStage.setAtmosphere(light);
      if (envOverride) state.modalStage.setEnvironment?.(envOverride);
    } else {
      lightBtn.hidden = true;
      if (viewBtn) viewBtn.textContent = "3D-модель";
      const svgStage = new SvgStage(vp, {});
      await svgStage.load(svgUrl);
    }
  };

  lightBtn.addEventListener("click", () => {
    light = light === "day" ? "sunset" : "day";
    lightBtn.textContent = light === "day" ? "Закат" : "День";
    state.modalStage?.setAtmosphere(light);
  });
  if (viewBtn) viewBtn.addEventListener("click", () => showMode(mode === "3d" ? "svg" : "3d"));
  try {
    await showMode("3d");
  } catch (err) {
    body.replaceChildren(el("div", { className: "lab-empty" }, `Не удалось загрузить 3D: ${err.message}`));
  }
}

function swatches(colors) {
  const wrap = el("div", { className: "lab-swatches" });
  for (const hex of colors || []) {
    wrap.append(el("span", { className: "lab-sw", style: `background:${hex}`, title: hex }));
  }
  return wrap;
}

// ===== 1. ПРОГОНЫ (СПИСОК С МИНИ-ПРЕВЬЮ) =====

async function renderRuns(seq = tabSeq) {
  dispose3D();
  state.runId = null;
  if (!isCurrentTab(seq)) return;
  root.replaceChildren(el("div", { className: "lab-panel lab-glass lab-empty" }, "Загрузка прогонов…"));
  const data = await api("GET", "/api/lab/runs", { signal: tabAbort?.signal });
  if (!isCurrentTab(seq)) return;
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
      tbody.append(el("tr", {}, el("td", { colSpan: 8, className: "lab-empty" }, "Прогонов не найдено")));
      return;
    }
    for (const r of list) {
      const valCls = r.errors > 0 ? "lab-tag-err" : (r.warnings > 0 ? "lab-tag-warn" : "lab-tag-ok");
      const thumb = el("div", { className: "lab-run-thumb" },
        r.thumb_url ? el("img", { src: r.thumb_url, alt: r.id, loading: "lazy" }) : el("span", { className: "lab-mono" }, "—"),
      );
      const tr = el("tr", { className: "clickable" },
        el("td", {}, thumb),
        el("td", {},
          el("div", { className: "lab-mono", style: "font-weight:600" }, r.id),
          el("div", { className: "lab-mono", style: "font-size:11px;color:var(--lab-muted)" }, r.date || "—"),
        ),
        el("td", {},
          el("div", {}, r.plan || "—"),
          r.mode ? el("span", { className: "lab-tag" }, r.mode) : "", " ",
          r.input_kind ? el("span", { className: `lab-tag ${r.input_kind === "photo" ? "lab-tag-accent" : ""}` },
            ({ photo: "фото", obj3d: "3D OBJ", raster: "PNG", svg: "SVG" })[r.input_kind] || r.input_kind) : "",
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
      el("th", {}, "Фасад"), el("th", {}, "Прогон"), el("th", {}, "План / Режим"),
      el("th", {}, "Промпт и версии"), el("th", {}, "Стиль и палитра"),
      el("th", {}, "Модели (Ш1 / Ш4)"), el("th", {}, "Валидатор"), el("th", { className: "lab-num" }, "OKLCH"),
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

function mountObjCanvas(box, objInfo) {
  const pos = objInfo.positions || [];
  const tris = objInfo.triangles || [];
  if (!pos.length) {
    box.append(el("div", { className: "lab-empty" }, "Нет геометрии в OBJ"));
    return;
  }
  const canvas = el("canvas", { className: "lab-obj-canvas", width: 320, height: 210 });
  box.append(canvas);
  const ctx = canvas.getContext("2d");

  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity, minZ = Infinity, maxZ = -Infinity;
  for (const [x, y, z] of pos) {
    if (x < minX) minX = x; if (x > maxX) maxX = x;
    if (y < minY) minY = y; if (y > maxY) maxY = y;
    if (z < minZ) minZ = z; if (z > maxZ) maxZ = z;
  }
  const cx = (minX + maxX) / 2, cy = (minY + maxY) / 2, cz = (minZ + maxZ) / 2;
  const span = Math.max(maxX - minX, maxY - minY, maxZ - minZ, 0.1);
  let yaw = 0.62, pitch = 0.38;

  const draw = () => {
    const w = canvas.width, h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = "#f5f1ea";
    ctx.fillRect(0, 0, w, h);
    const cyaw = Math.cos(yaw), syaw = Math.sin(yaw);
    const cp = Math.cos(pitch), sp = Math.sin(pitch);
    const scale = Math.min(w, h) * 0.72 / span;
    const proj = pos.map(([x, y, z]) => {
      const dx = x - cx, dy = y - cy, dz = z - cz;
      const rx = dx * cyaw - dz * syaw;
      const rz = dx * syaw + dz * cyaw;
      const ry = dy * cp - rz * sp;
      const rz2 = dy * sp + rz * cp;
      return [w / 2 + rx * scale, h / 2 - ry * scale, rz2];
    });
    const sorted = tris.map(([a, b, c]) => {
      const pa = proj[a], pb = proj[b], pc = proj[c];
      const depth = (pa[2] + pb[2] + pc[2]) / 3;
      const ux = pb[0] - pa[0], uy = pb[1] - pa[1];
      const vx = pc[0] - pa[0], vy = pc[1] - pa[1];
      const nz = ux * vy - uy * vx;
      return { pa, pb, pc, depth, shade: Math.min(1, Math.max(0.35, 0.58 + (nz > 0 ? 0.18 : -0.14))) };
    }).sort((a, b) => a.depth - b.depth);

    ctx.lineJoin = "round";
    for (const f of sorted) {
      const l = Math.round(f.shade * 225);
      ctx.fillStyle = `rgb(${Math.min(255, l + 16)},${Math.min(255, l + 6)},${Math.max(0, l - 12)})`;
      ctx.strokeStyle = "rgba(68, 56, 40, 0.42)";
      ctx.lineWidth = 0.9;
      ctx.beginPath();
      ctx.moveTo(f.pa[0], f.pa[1]);
      ctx.lineTo(f.pb[0], f.pb[1]);
      ctx.lineTo(f.pc[0], f.pc[1]);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    }
  };

  let dragging = false, lastX = 0, lastY = 0;
  canvas.addEventListener("pointerdown", (e) => { dragging = true; lastX = e.clientX; lastY = e.clientY; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    yaw += (e.clientX - lastX) * 0.012;
    pitch = Math.max(-1.2, Math.min(1.2, pitch + (e.clientY - lastY) * 0.012));
    lastX = e.clientX; lastY = e.clientY;
    draw();
  });
  canvas.addEventListener("pointerup", () => { dragging = false; });
  draw();
}

/** @param {Schemas["Inputs"]} inputs */
function buildInputsPanel(inputs) {
  if (!inputs) return null;
  const { reference_image: refImg, plan, model_obj: obj } = inputs;
  if (!refImg && !plan && !obj) return null;
  const wrap = el("div", { className: "lab-panel lab-glass" },
    el("h3", { className: "lab-h" }, "Входные данные"),
  );
  const items = el("div", { className: "lab-inputs-list" });
  const mediaCard = (tagCls, label, item, imgCls) => el("div", { className: "lab-input-card" },
    el("div", { className: "lab-input-head" },
      el("span", { className: tagCls }, label),
      el("a", { className: "lab-mono", href: item.url, target: "_blank", rel: "noopener" }, item.name),
    ),
    el("a", { href: item.url, target: "_blank", rel: "noopener" },
      el("img", { className: imgCls, src: item.url, alt: item.name }),
    ),
  );
  if (refImg) items.append(mediaCard("lab-tag lab-tag-accent", "Фото-референс", refImg, "lab-input-img"));
  if (obj) {
    const objBox = el("div", { className: "lab-obj-wrap" });
    mountObjCanvas(objBox, obj);
    const metaText = obj.bbox_m
      ? `${obj.bbox_m[0]}×${obj.bbox_m[1]}×${obj.bbox_m[2]} м · ${obj.vertices} v · ${obj.faces} f`
      : "3D OBJ";
    items.append(el("div", { className: "lab-input-card" },
      el("div", { className: "lab-input-head" },
        el("span", { className: "lab-tag lab-tag-accent" }, "Вход 3D OBJ"),
        el("a", { className: "lab-mono", href: obj.url, download: obj.name }, obj.name),
      ),
      objBox,
      el("div", { className: "lab-mono", style: "font-size:11px;color:var(--lab-muted);margin-top:4px" }, `${metaText} (крутите мышкой)`),
    ));
  }
  if (plan) {
    items.append(mediaCard("lab-tag", plan.is_raster ? "Растровый план" : "Входной чертёж / план", plan, "lab-input-plan"));
  }
  wrap.append(items);
  return wrap;
}

async function openRun(runId) {
  dispose3D();
  state.runId = runId;
  root.replaceChildren(el("div", { className: "lab-panel lab-glass lab-empty" }, `Загрузка ${runId}…`));
  const detail = await api("GET", "/api/lab/runs/{run_id}", { params: { run_id: runId }, signal: tabAbort?.signal });
  const s = detail.summary;

  const backBtn = el("button", { className: "lab-btn", type: "button" }, "← Все прогоны");
  backBtn.addEventListener("click", () => renderRuns());

  const crumb = el("div", { className: "lab-crumb" },
    backBtn,
    el("span", { className: "lab-mono", style: "font-size:14px;font-weight:600" }, s.id),
    el("span", { className: `lab-tag lab-mono ${s.errors ? "lab-tag-err" : "lab-tag-ok"}` }, `${s.errors} ош. · ${s.warnings} пред.`),
    el("span", { className: "lab-tag lab-tag-accent" }, `${s.step1_model} + ${s.step4_model}`),
  );
  if (detail.ifc_url) crumb.append(el("a", { className: "lab-btn", href: detail.ifc_url, style: "margin-left:auto" }, "IFC4"));
  if (detail.dxf_url) crumb.append(el("a", { className: "lab-btn", href: detail.dxf_url }, "DXF"));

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
          state.stage3d = new HouseStage(box3d, await getHouse3dLook());
          await state.stage3d.load(detail.house3d_url);
          state.stage3d.setMode("presentation");
          state.stage3d.setAtmosphere("day");
        } catch (err) {
          box3d.append(el("div", { className: "lab-empty" }, `3D недоступен: ${err.message}`));
        }
      }
      const svgUrl = detail.ar_svg_url || detail.sheet_svg_url;
      if (svgUrl) {
        try {
          const svgStage = new SvgStage(boxAr, {});
          await svgStage.load(svgUrl);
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
          el("strong", {}, st.title || "Шаг"),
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

  const inputsPanel = buildInputsPanel(detail.inputs);
  root.replaceChildren(
    crumb,
    el("div", { className: "lab-inspector" },
      el("div", { style: "display:flex;flex-direction:column;gap:14px" }, metaPanel, inputsPanel, chatPanel),
      rightPanel,
    ),
  );
  await renderSub("overview");
}

function makeCard(titleText, rightNode, extraNodes, thumbNode, onClick) {
  const body = el("div", { className: "lab-card-body" },
    el("div", { className: "lab-card-title" }, el("span", { className: "lab-mono" }, titleText), rightNode || ""),
    ...(extraNodes || []),
  );
  const cls = onClick ? "lab-card clickable" : "lab-card";
  const card = thumbNode ? el("div", { className: cls }, thumbNode, body) : el("div", { className: cls }, body);
  if (onClick) card.addEventListener("click", onClick);
  return card;
}

// ===== 2. ДАТАСЕТЫ (ПАГИНАЦИЯ + 3D + ФОРМАТИРОВАННЫЙ JSON) =====

async function renderDatasets(seq = tabSeq) {
  dispose3D();
  if (isCurrentTab(seq)) {
    root.replaceChildren(el("div", { className: "lab-panel lab-glass lab-empty" }, "Загрузка датасетов…"));
  }
  const data = await api("GET", "/api/lab/datasets", {
    signal: tabAbort?.signal,
    query: { source: state.dsSource, mode: state.dsMode, q: state.dsQuery, offset: state.dsOffset, limit: PAGE_SIZE },
  });
  if (!isCurrentTab(seq)) return;

  const panel = el("div", { className: "lab-panel lab-glass" });
  const pills = el("div", { className: "lab-pills" });
  /** @type {[string, string, number][]} */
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
    btn.addEventListener("click", () => {
      state.dsSource = k; state.dsMode = ""; state.dsOffset = 0; switchTab("datasets");
    });
    pills.append(btn);
  }

  const search = el("input", {
    className: "lab-input", type: "search", value: state.dsQuery, placeholder: "Фильтр по ID, стилю, тексту…",
  });
  search.addEventListener("change", () => { state.dsQuery = search.value; state.dsOffset = 0; switchTab("datasets"); });

  const modeBar = el("div", { className: "lab-pills", style: "margin-bottom:12px" });
  if (state.dsSource === "step1") {
    for (const [mVal, mLabel] of [["", "Все режимы"], ["create", "create"], ["edit", "edit"], ["unsupported", "unsupported"], ["mixed", "mixed"], ["safety", "safety"]]) {
      const b = el("button", { className: `lab-pill${state.dsMode === mVal ? " active" : ""}`, type: "button" }, mLabel);
      b.addEventListener("click", () => { state.dsMode = mVal; state.dsOffset = 0; switchTab("datasets"); });
      modeBar.append(b);
    }
  }

  const body = el("div");
  if (!data.items.length) {
    body.append(el("div", { className: "lab-empty" }, "Нет элементов по текущему фильтру"));
  } else if (state.dsSource === "step1") {
    const tb = el("tbody");
    for (const r of data.items) {
      if (!("response" in r)) throw new Error("Неожиданный формат примера");
      tb.append(el("tr", {},
        el("td", { style: "width:32%;vertical-align:top" },
          el("div", { style: "display:flex;gap:6px;align-items:center;margin-bottom:6px" },
            el("span", { className: "lab-mono", style: "font-weight:600" }, r.id),
            el("span", { className: "lab-tag lab-tag-accent" }, r.mode),
            el("span", { className: "lab-tag lab-mono" }, r.lang),
          ),
          el("div", { style: "line-height:1.45" }, r.prompt),
        ),
        el("td", { style: "width:68%;vertical-align:top" },
          el("pre", { className: "lab-code", style: "max-height:220px" }, JSON.stringify(r.response, null, 2)),
        ),
      ));
    }
    body.append(el("div", { className: "lab-table-wrap" },
      el("table", { className: "lab-table" },
        el("thead", {}, el("tr", {}, el("th", {}, "Запрос и режим"), el("th", {}, "Эталонный Step1Response JSON"))),
        tb,
      ),
    ));
  } else if (state.dsSource === "stroim") {
    const grid = el("div", { className: "lab-cards-4" });
    for (const it of data.items) {
      if (!("marked" in it)) throw new Error("Неожиданный формат примера");
      const thumb = el("div", { className: "lab-thumb" }, el("img", { src: it.thumb_url, alt: it.id, loading: "lazy" }));
      const badge = el("span", { className: `lab-tag lab-mono ${it.marked ? "lab-tag-ok" : "lab-tag-accent"}` },
        it.marked ? "3D · размечен" : `Фото · без разметки`);
      grid.append(makeCard(
        `#${it.id}`,
        badge,
        [el("div", { className: "lab-card-meta lab-mono" }, `${it.facades} фасадов · ${it.plans} планов`)],
        thumb,
        it.marked
          ? () => open3DModal(`строим.дом.рф #${it.id}`, it.house3d_url, it.sheet_svg_url || null)
          : () => window.open(it.thumb_url, "_blank", "noopener"),
      ));
    }
    body.append(grid);
  } else {
    const grid = el("div", { className: "lab-cards-4" });
    for (const it of data.items) {
      if (!("preview_url" in it)) throw new Error("Неожиданный формат примера");
      const meta = [it.style, it.roof, `${it.floors} эт.`, `${it.openings} пр.`].filter(Boolean).join(" · ");
      const thumb = el("div", { className: "lab-thumb" }, el("img", { className: "svg-fit", src: it.preview_url, alt: it.id, loading: "lazy" }));
      grid.append(makeCard(
        it.id,
        el("span", { className: "lab-tag lab-mono" }, it.split),
        [el("div", { className: "lab-card-meta lab-mono" }, meta)],
        thumb,
        () => open3DModal(`${it.id} · ${meta}`, it.house3d_url, it.preview_url),
      ));
    }
    body.append(grid);
  }

  const totalPages = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
  const curPage = Math.floor(state.dsOffset / PAGE_SIZE) + 1;
  const prevBtn = el("button", { className: "lab-btn", type: "button", disabled: curPage <= 1 }, "← Пред.");
  const nextBtn = el("button", { className: "lab-btn", type: "button", disabled: curPage >= totalPages }, "След. →");
  prevBtn.addEventListener("click", () => { state.dsOffset = Math.max(0, state.dsOffset - PAGE_SIZE); switchTab("datasets"); });
  nextBtn.addEventListener("click", () => { state.dsOffset += PAGE_SIZE; switchTab("datasets"); });

  const pager = el("div", { className: "lab-pager" },
    el("span", { className: "lab-mono" }, `Показано ${data.items.length ? state.dsOffset + 1 : 0}–${state.dsOffset + data.items.length} из ${data.total}`),
    el("div", { className: "lab-pager-btns" }, prevBtn, el("span", { className: "lab-mono" }, `Стр. ${curPage} / ${totalPages}`), nextBtn),
  );

  panel.append(
    el("div", { className: "lab-toolbar" }, pills, el("div", { className: "lab-filters" }, search)),
    state.dsSource === "step1" ? modeBar : "",
    body,
    pager,
  );
  root.replaceChildren(panel);
}

// ===== 3. КАТАЛОГ (ВСЕ ЭЛЕМЕНТЫ С SVG И 3D) =====

async function renderCatalog(seq = tabSeq) {
  dispose3D();
  const data = await api("GET", "/api/lab/catalog", { signal: tabAbort?.signal });
  if (!isCurrentTab(seq)) return;
  const sections = data.sections || [];
  if (!sections.some((s) => s.id === state.catTab) && sections.length) state.catTab = sections[0].id;

  const panel = el("div", { className: "lab-panel lab-glass" });
  const pills = el("div", { className: "lab-pills" });
  for (const sec of sections) {
    const btn = el("button", {
      className: `lab-pill${state.catTab === sec.id ? " active" : ""}`, type: "button",
    }, sec.title, el("span", { className: "lab-cnt" }, String(sec.items.length)));
    btn.addEventListener("click", () => { state.catTab = sec.id; renderCatalog(); });
    pills.append(btn);
  }

  const active = sections.find((s) => s.id === state.catTab) || { id: "", items: [], title: "" };
  const grid = el("div", { className: "lab-cards-4" });
  for (const it of active.items) {
    const thumb = it.image_url
      ? el("div", { className: "lab-thumb" }, el("img", { className: "svg-fit", src: it.image_url, alt: it.name, loading: "lazy" }))
      : null;
    const right = it.harmony != null
      ? el("span", { className: "lab-tag lab-mono lab-tag-ok" }, it.harmony.toFixed(2))
      : el("span", { className: "lab-tag lab-tag-accent" }, "3D");
    const extra = [];
    if (it.palette?.length) extra.push(swatches(it.palette));
    if (it.meta) extra.push(el("div", { className: "lab-card-meta lab-mono" }, it.meta));
    else if (it.title && it.title !== it.name) extra.push(el("div", { className: "lab-card-meta" }, it.title));
    grid.append(makeCard(
      it.name,
      right,
      extra,
      thumb,
      it.house3d_url
        ? () => open3DModal(
          `${active.title} · ${it.title || it.name}`,
          it.house3d_url,
          it.image_url || null,
          active.id === "environments" ? it.name : null,
        )
        : null,
    ));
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
    c.setAttribute("cx", x.toFixed(1)); c.setAttribute("cy", y.toFixed(1));
    c.setAttribute("r", "4"); c.setAttribute("fill", "#a16207");
    svg.append(c);
    const t = document.createElementNS(ns, "text");
    t.setAttribute("x", (x - 16).toFixed(1)); t.setAttribute("y", "160");
    t.setAttribute("font-family", "JetBrains Mono"); t.setAttribute("font-size", "10");
    t.setAttribute("fill", "#695f54"); t.textContent = `ep ${p.epoch} (${p.loss})`;
    svg.append(t);
  }
  return svg;
}

/**
 * Разбирает inline-разметку **bold** и `code` в DOM-узлы без innerHTML.
 * @param {string} text
 * @returns {(Node|string)[]}
 */
function renderMdCell(text) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0;
  for (const m of text.matchAll(re)) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const tok = m[0];
    if (tok.startsWith("**")) out.push(el("strong", {}, ...renderMdCell(tok.slice(2, -2))));
    else out.push(el("code", {}, tok.slice(1, -1)));
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

async function renderMetrics(seq = tabSeq) {
  dispose3D();
  const data = await api("GET", "/api/lab/metrics", { signal: tabAbort?.signal });
  if (!isCurrentTab(seq)) return;
  const frag = el("div", { style: "display:flex;flex-direction:column;gap:14px" });

  const allTables = [
    ...(data.step1_tables || []),
    ...(data.reference_tables || []),
    ...(data.doc_tables || []),
  ];
  for (const item of allTables) {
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
        el("td", { className: idx > 0 ? "lab-num" : "lab-mono" }, ...renderMdCell(cell)))));
    }
    const tbl = el("table", { className: "lab-table" },
      el("thead", {}, el("tr", {}, ...parsed.headers.map((h, idx) =>
        el("th", { className: idx > 0 ? "lab-num" : "" }, ...renderMdCell(h))))),
      tb,
    );
    frag.append(el("div", { className: "lab-panel lab-glass" },
      el("div", { className: "lab-toolbar", style: "margin-bottom:10px" },
        el("h3", { className: "lab-h", style: "margin:0" }, el("span", {}, ...renderMdCell(item.name))),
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
  const seq = ++tabSeq;
  if (tabAbort) tabAbort.abort();
  tabAbort = new AbortController();
  setActiveNav(tab);
  try {
    if (tab === "runs") await renderRuns(seq);
    else if (tab === "datasets") await renderDatasets(seq);
    else if (tab === "catalog") await renderCatalog(seq);
    else if (tab === "metrics") await renderMetrics(seq);
  } catch (err) {
    if (err?.name === "AbortError" || !isCurrentTab(seq)) return;
    root.replaceChildren(el("div", { className: "lab-panel lab-glass lab-empty" }, `Ошибка: ${err.message}`));
  }
}

nav.querySelectorAll(".lab-nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.getAttribute("data-tab")));
});
document.getElementById("lab-brand").addEventListener("click", (e) => {
  e.preventDefault();
  switchTab("runs");
});
window.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });

switchTab("runs");
