// @ts-check
/** @typedef {import("/static/gen/openapi").components["schemas"]} Schemas */
// Вкладка «Датасеты» GenFacade Lab (gf#741): паспорт корпуса, распределения,
// единый браузер (фильтры + пагинация) и 4-режимная карточка дома (2D / 3D / план / исходники).

import { api } from "/static/gen/api.js";
import { HouseStage } from "/static/house3d.js";
import { SvgStage } from "/static/stage.js";

const PAGE_SIZE = 24;

/** @type {{
 *   source: string, split: string, floors: string, roof: string,
 *   stepped: string, facadebench: string, q: string, offset: number,
 *   overview: Schemas["DatasetOverviewResponse"] | null,
 *   modalStage: HouseStage | null,
 * }} */
const dsState = {
  source: "manual",
  split: "",
  floors: "",
  roof: "",
  stepped: "",
  facadebench: "",
  q: "",
  offset: 0,
  overview: null,
  modalStage: null,
};

/** @type {(tag: string, attrs?: Record<string, any>, ...children: any[]) => any} */
let el;

function fmtNum(n) {
  return Number(n || 0).toLocaleString("ru-RU");
}

function badgeClassForFb(status) {
  const s = String(status || "").toLowerCase();
  if (s === "pass") return "lab-tag-ok";
  if (s === "fail" || s === "refusal") return "lab-tag-err";
  if (s === "warning") return "lab-tag-warn";
  return "";
}

function badgeLabelForFb(status) {
  const s = String(status || "").toLowerCase();
  if (s === "pass") return "FB PASS";
  if (s === "fail") return "FB FAIL";
  if (s === "na") return "FB n/a";
  return "FB ···";
}

function splitTagClass(split) {
  if (split === "train") return "lab-tag-ok";
  if (split === "val") return "lab-tag-warn";
  if (split === "test") return "lab-tag-accent";
  return "";
}

function disposeModalStage() {
  if (dsState.modalStage) {
    dsState.modalStage.dispose?.();
    dsState.modalStage = null;
  }
}

export function closeDatasetModal() {
  disposeModalStage();
  document.getElementById("ds-modal-backdrop")?.remove();
}

/** @param {string} title @param {Schemas["DistributionBin"][]} bins */
function buildDistCard(title, bins) {
  const rows = bins.slice(0, 6).map((b) => {
    const pct = Math.round((b.share || 0) * 100);
    return el("div", { className: "ds-bar-row" },
      el("div", {},
        el("div", { className: "ds-bar-head" },
          el("span", { className: "ds-bar-label", title: b.label }, b.label),
        ),
        el("div", { className: "ds-bar-track" },
          el("div", { className: "ds-bar-fill", style: `width:${Math.max(pct, 2)}%` }),
        ),
      ),
      el("div", { className: "ds-bar-val" }, `${b.count} · ${pct}%`),
    );
  });
  return el("div", { className: "ds-dist-card" },
    el("h4", { className: "lab-h", style: "margin-bottom:2px" }, title),
    ...(rows.length ? rows : [el("div", { className: "lab-card-meta" }, "Нет данных")]),
  );
}

/** @param {Schemas["DatasetOverviewResponse"]} overview @param {(src: string) => void} onSelectSource */
function buildPassportPanel(overview, onSelectSource) {
  const manual = overview.sources.find((s) => s.id === "manual");
  const kpis = el("div", { className: "lab-kpis" },
    el("div", { className: "lab-kpi" },
      el("div", { className: "lab-kpi-label" }, "Всего в корпусе"),
      el("div", { className: "lab-kpi-val" }, fmtNum(overview.total_houses)),
      el("div", { className: "lab-kpi-sub" }, `${overview.sources.length} источников`),
    ),
    el("div", { className: "lab-kpi" },
      el("div", { className: "lab-kpi-label" }, "Manual (манифест)"),
      el("div", { className: "lab-kpi-val" }, fmtNum(manual?.total || 0)),
      el("div", { className: "lab-kpi-sub" },
        `${manual?.train || 0} train · ${manual?.val || 0} val · ${manual?.test || 0} test`),
    ),
    el("div", { className: "lab-kpi" },
      el("div", { className: "lab-kpi-label" }, `Статус ${overview.dev82.edition}`),
      el("div", { className: "lab-kpi-val" }, `${overview.dev82.clean} / ${overview.dev82.total}`),
      el("div", { className: "lab-kpi-sub" },
        `${overview.dev82.train} train · ${overview.dev82.val} val · ${overview.dev82.failed} ош.`),
    ),
    el("div", { className: "lab-kpi" },
      el("div", { className: "lab-kpi-label" }, "Профиль синтетики"),
      el("div", { className: "lab-kpi-val" }, `${overview.synthetic_profile.styles_count} стилей`),
      el("div", { className: "lab-kpi-sub" }, `${overview.synthetic_profile.roof_kinds.length} типов крыш`),
    ),
  );

  const tbody = el("tbody");
  for (const src of overview.sources) {
    const originsRow = src.origins?.length
      ? el("div", { className: "ds-origins-inline" }, ...src.origins.map((o) =>
        el("span", { className: "lab-tag lab-mono" },
          `${o.name} ${o.total}${o.train ? ` (${o.train}/${o.val}/${o.test})` : ""}`)))
      : "";
    const diskBadge = src.on_disk
      ? el("span", { className: "lab-tag lab-mono lab-tag-ok" }, `${fmtNum(src.disk_count)} на диске`)
      : el("span", { className: "lab-tag lab-mono lab-tag-warn" }, "не загружено");
    const tr = el("tr", { className: "clickable" },
      el("td", {},
        el("div", { style: "font-weight:600" }, src.title),
        originsRow,
      ),
      el("td", {}, src.role),
      el("td", { className: "lab-num" }, src.train ? fmtNum(src.train) : "—"),
      el("td", { className: "lab-num" }, src.val ? fmtNum(src.val) : "—"),
      el("td", { className: "lab-num" }, src.test ? fmtNum(src.test) : "—"),
      el("td", { className: "lab-num", style: "font-weight:600" }, fmtNum(src.total)),
      el("td", {}, diskBadge),
    );
    tr.addEventListener("click", () => onSelectSource(src.id));
    tbody.append(tr);
  }

  const table = el("div", { className: "lab-table-wrap" },
    el("table", { className: "lab-table" },
      el("thead", {}, el("tr", {},
        el("th", {}, "Источник"),
        el("th", {}, "Роль в пайплайне"),
        el("th", { className: "lab-num" }, "Train"),
        el("th", { className: "lab-num" }, "Val"),
        el("th", { className: "lab-num" }, "Test"),
        el("th", { className: "lab-num" }, "Всего"),
        el("th", {}, "Доступность"),
      )),
      tbody,
    ),
  );

  const dists = el("div", { className: "ds-dist-grid" },
    buildDistCard(`Этажность (n=${overview.distributions.sample_size})`, overview.distributions.floors),
    buildDistCard("Типы крыш (Manual)", overview.distributions.roofs),
    buildDistCard("Контуры (Manual)", overview.distributions.stepped),
    buildDistCard("Профиль контуров (Synthetic)", overview.synthetic_profile.contour_weights),
  );

  return el("section", { className: "lab-panel lab-glass" },
    el("h3", { className: "lab-h" }, "Паспорт корпуса и распределения"),
    kpis,
    table,
    dists,
  );
}

/** @param {Schemas["DatasetItemDetail"]} detail */
function buildRawTab(detail) {
  const fb = detail.facadebench;
  const fbBox = el("div", { className: "ds-raw-box" },
    el("h4", { className: "lab-h" }, fb.profile || "FacadeBench"),
    el("div", { className: "ds-card-badges", style: "margin-bottom:8px" },
      el("span", { className: `lab-tag lab-mono ${badgeClassForFb(fb.status)}` }, fb.status),
      el("span", { className: "lab-tag lab-mono" }, `проверок: ${fb.checks_total}`),
      fb.checks_failed ? el("span", { className: "lab-tag lab-mono lab-tag-err" }, `ошибок: ${fb.checks_failed}`) : "",
    ),
    fb.note ? el("div", { className: "lab-card-meta" }, fb.note) : "",
    fb.failed_checks?.length
      ? el("div", { className: "lab-card-meta lab-mono" }, `Замечания: ${fb.failed_checks.join(", ")}`)
      : "",
  );

  const d82 = detail.dev82_info;
  const infoBox = el("div", { className: "ds-raw-box" },
    el("h4", { className: "lab-h" }, "Метаданные и dev82-v2"),
    el("div", { className: "lab-meta" },
      el("div", { className: "lab-meta-k" }, "Источник"),
      el("div", { className: "lab-meta-v lab-mono" }, `${detail.item.source} · ${detail.item.origin}`),
      el("div", { className: "lab-meta-k" }, "Сплит"),
      el("div", { className: "lab-meta-v lab-mono" }, detail.item.split),
      ...(d82 ? [
        el("div", { className: "lab-meta-k" }, "dev82-v2"),
        el("div", { className: "lab-meta-v lab-mono" },
          `${d82.clean ? "clean" : "ошибки"} · IoU(open)=${d82.with_openings_iou ?? "—"} · IoU(blind)=${d82.blind_iou ?? "—"}`),
      ] : []),
      ...(detail.prompt ? [
        el("div", { className: "lab-meta-k" }, "Промпт"),
        el("div", { className: "lab-meta-v" }, detail.prompt),
      ] : []),
    ),
  );

  const photosBox = detail.source_images?.length
    ? el("div", { className: "ds-raw-box" },
      el("h4", { className: "lab-h" }, `Исходные фото и чертежи (${detail.source_images.length})`),
      el("div", { className: "ds-photo-grid" }, ...detail.source_images.map((img) =>
        el("a", { className: "ds-photo-card", href: img.url, target: "_blank", rel: "noopener" },
          el("img", { src: img.url, alt: img.name, loading: "lazy" }),
          el("div", { className: "ds-photo-cap" }, `${img.kind} · ${img.name}`),
        ),
      )),
    )
    : "";

  const specBox = detail.spec
    ? el("div", { className: "ds-raw-box" },
      el("h4", { className: "lab-h" }, "Параметры HouseSpec (JSON)"),
      el("pre", { className: "lab-code" }, JSON.stringify(detail.spec, null, 2)),
    )
    : "";

  const rawBox = el("div", { className: "ds-raw-box" },
    el("h4", { className: "lab-h" }, `Исходный файл (${detail.raw_format.toUpperCase()})`),
    el("pre", { className: "lab-code" }, detail.raw_text || "—"),
  );

  return el("div", { className: "ds-raw-view" },
    el("div", { className: "ds-raw-grid" }, fbBox, infoBox),
    photosBox,
    specBox,
    rawBox,
  );
}

/** @param {Schemas["DatasetItemCard"]} card @param {{ getHouse3dLook: () => Promise<any> }} ctx */
async function openHouseModal(card, ctx) {
  closeDatasetModal();
  const body = el("div", { className: "lab-modal-body" },
    el("div", { className: "lab-empty" }, "Загрузка карточки дома…"),
  );
  const subbar = el("div", { className: "ds-modal-subbar" });
  const closeBtn = el("button", { className: "lab-btn", type: "button" }, "Закрыть ✕");
  closeBtn.addEventListener("click", closeDatasetModal);

  const headBadges = el("div", { className: "ds-card-badges" },
    el("span", { className: "lab-mono", style: "font-weight:600" }, card.id),
    el("span", { className: "lab-tag lab-mono" }, card.origin),
    el("span", { className: `lab-tag lab-mono ${splitTagClass(card.split)}` }, card.split),
    card.dev82 ? el("span", { className: "lab-tag lab-mono lab-tag-accent" }, "dev82") : "",
  );
  const modal = el("div", { className: "lab-modal lab-glass" },
    el("div", { className: "lab-modal-head" }, headBadges, closeBtn),
    subbar,
    body,
  );
  const backdrop = el("div", { id: "ds-modal-backdrop", className: "lab-modal-backdrop" }, modal);
  backdrop.addEventListener("click", (e) => { if (e.target === backdrop) closeDatasetModal(); });
  document.body.append(backdrop);

  /** @type {Schemas["DatasetItemDetail"]} */
  let detail;
  try {
    detail = await api("GET", "/api/lab/datasets/item/{source}/{item_id}", {
      params: { source: card.source, item_id: card.id },
    });
  } catch (err) {
    body.replaceChildren(el("div", { className: "lab-empty" }, `Ошибка загрузки: ${err.message}`));
    return;
  }

  let isSunset = false;
  const lightBtn = el("button", { className: "lab-btn", type: "button", hidden: true }, "Закат");
  lightBtn.addEventListener("click", () => {
    isSunset = !isSunset;
    lightBtn.textContent = isSunset ? "День" : "Закат";
    dsState.modalStage?.setAtmosphere(isSunset ? "sunset" : "day");
  });

  /** @type {[string, string, boolean][]} */
  const modes = [
    ["sheet", "2D-лист фасадов", Boolean(detail.sheet_svg_url)],
    ["3d", "3D-дом", Boolean(detail.house3d_url)],
    ["plan", "План этажа", Boolean(detail.plan_svg_url)],
    ["raw", "Исходные данные", true],
  ];
  const tabsWrap = el("div", { className: "lab-subtabs" });
  /** @type {Record<string, HTMLButtonElement>} */
  const tabButtons = {};

  const showMode = async (mode) => {
    disposeModalStage();
    for (const [key, btn] of Object.entries(tabButtons)) {
      btn.classList.toggle("active", key === mode);
    }
    lightBtn.hidden = mode !== "3d";
    if (mode === "raw") {
      body.replaceChildren(buildRawTab(detail));
      return;
    }
    const vp = el("div", { className: "lab-viewport" });
    body.replaceChildren(vp);
    try {
      if (mode === "sheet" && detail.sheet_svg_url) {
        const stage = new SvgStage(vp, {});
        await stage.load(detail.sheet_svg_url);
      } else if (mode === "plan" && detail.plan_svg_url) {
        const stage = new SvgStage(vp, {});
        await stage.load(detail.plan_svg_url);
      } else if (mode === "3d" && detail.house3d_url) {
        dsState.modalStage = new HouseStage(vp, await ctx.getHouse3dLook());
        await dsState.modalStage.load(detail.house3d_url);
        dsState.modalStage.setMode("presentation");
        dsState.modalStage.setAtmosphere(isSunset ? "sunset" : "day");
      } else {
        body.replaceChildren(el("div", { className: "lab-empty" }, "Режим недоступен для этого объекта"));
      }
    } catch (err) {
      body.replaceChildren(el("div", { className: "lab-empty" }, `Не удалось отобразить: ${err.message}`));
    }
  };

  for (const [key, label, enabled] of modes) {
    const btn = el("button", {
      className: "lab-subtab",
      type: "button",
      disabled: !enabled,
      "data-ds-mode": key,
    }, label);
    btn.addEventListener("click", () => showMode(key));
    tabButtons[key] = btn;
    tabsWrap.append(btn);
  }
  subbar.replaceChildren(tabsWrap, lightBtn);

  const initialMode = detail.sheet_svg_url ? "sheet" : (detail.plan_svg_url ? "plan" : "raw");
  await showMode(initialMode);
}

function buildSelect(options, value, onChange) {
  const select = el("select", { className: "lab-select", "aria-label": options[0][1] });
  for (const [val, label] of options) {
    const opt = el("option", { value: val }, label);
    if (val === value) opt.selected = true;
    select.append(opt);
  }
  select.addEventListener("change", () => onChange(select.value));
  return select;
}

/** @param {Schemas["DatasetItemCard"]} it @param {{ getHouse3dLook: () => Promise<any> }} ctx */
function buildItemCard(it, ctx) {
  const thumb = el("div", { className: "lab-thumb" },
    it.preview_url
      ? el("img", { className: "svg-fit", src: it.preview_url, alt: it.id, loading: "lazy" })
      : el("span", { className: "lab-mono", style: "color:var(--lab-muted)" }, it.origin),
  );
  const metaParts = [
    it.floors != null ? `${it.floors} эт.` : "",
    it.roof || "",
    it.stepped ? "ступ." : "",
    it.openings != null ? `${it.openings} пр.` : "",
  ].filter(Boolean);
  const badges = el("div", { className: "ds-card-badges" },
    el("span", { className: "lab-tag lab-mono" }, it.origin),
    it.dev82 ? el("span", { className: "lab-tag lab-mono lab-tag-accent" }, "dev82") : "",
    el("span", { className: `lab-tag lab-mono ${badgeClassForFb(it.facadebench_status)}` },
      badgeLabelForFb(it.facadebench_status)),
  );
  const card = el("div", { className: "lab-card clickable", "data-item-id": it.id },
    thumb,
    el("div", { className: "lab-card-body" },
      el("div", { className: "lab-card-title" },
        el("span", { className: "lab-mono" }, it.id),
        el("span", { className: `lab-tag lab-mono ${splitTagClass(it.split)}` }, it.split),
      ),
      badges,
      el("div", { className: "lab-card-meta lab-mono" }, metaParts.join(" · ") || "—"),
    ),
  );
  card.addEventListener("click", () => openHouseModal(it, ctx));
  return card;
}

/**
 * Отрисовать вкладку «Датасеты» целиком.
 * @param {HTMLElement} root
 * @param {{
 *   el: (tag: string, attrs?: Record<string, any>, ...children: any[]) => any,
 *   seq: number,
 *   isCurrentTab: (seq: number) => boolean,
 *   getSignal: () => AbortSignal | undefined,
 *   getHouse3dLook: () => Promise<any>,
 * }} ctx
 */
export async function renderDatasetsTab(root, ctx) {
  el = ctx.el;
  if (!root.childNodes.length) {
    root.replaceChildren(el("div", { className: "lab-panel lab-glass lab-empty" }, "Загрузка паспорта корпуса…"));
  }
  const signal = ctx.getSignal();
  if (!dsState.overview) {
    dsState.overview = await api("GET", "/api/lab/datasets/overview", { signal });
    if (!ctx.isCurrentTab(ctx.seq)) return;
  }
  const overview = dsState.overview;
  const query = {
    source: dsState.source,
    split: dsState.split,
    roof: dsState.roof,
    stepped: dsState.stepped,
    facadebench: dsState.facadebench,
    q: dsState.q,
    offset: dsState.offset,
    limit: PAGE_SIZE,
    ...(dsState.floors ? { floors: Number(dsState.floors) } : {}),
  };
  const listing = await api("GET", "/api/lab/datasets/items", { signal, query });
  if (!ctx.isCurrentTab(ctx.seq)) return;

  const reload = () => renderDatasetsTab(root, ctx);
  const selectSource = (srcId) => {
    dsState.source = srcId;
    dsState.offset = 0;
    reload();
  };

  const pills = el("div", { className: "lab-pills" });
  const pillDefs = [
    ["", "Все доступные", overview.sources.reduce((a, s) => a + s.disk_count, 0)],
    ...overview.sources.map((s) => [s.id, s.title.split(" (")[0], s.total]),
  ];
  for (const [id, label, cnt] of pillDefs) {
    const btn = el("button", {
      className: `lab-pill${dsState.source === id ? " active" : ""}`,
      type: "button",
      "data-ds-source": id || "all",
    }, label, el("span", { className: "lab-cnt" }, fmtNum(cnt)));
    btn.addEventListener("click", () => selectSource(String(id)));
    pills.append(btn);
  }

  const search = el("input", {
    className: "lab-input",
    type: "search",
    value: dsState.q,
    placeholder: "Поиск по ID, источнику, стилю…",
  });
  search.addEventListener("change", () => { dsState.q = search.value; dsState.offset = 0; reload(); });

  const splitSel = buildSelect([
    ["", "Все сплиты"],
    ["train", "train"],
    ["val", "val"],
    ["test", "test"],
    ["dev82", "dev82 (82 дома)"],
  ], dsState.split, (v) => { dsState.split = v; dsState.offset = 0; reload(); });

  const floorOpts = [["", "Все этажи"], ...listing.facets.floors.map((f) => [String(f), `${f} эт.`])];
  const floorSel = buildSelect(floorOpts, dsState.floors, (v) => { dsState.floors = v; dsState.offset = 0; reload(); });

  const roofOpts = [["", "Все крыши"], ...listing.facets.roofs.map((r) => [r, r])];
  const roofSel = buildSelect(roofOpts, dsState.roof, (v) => { dsState.roof = v; dsState.offset = 0; reload(); });

  const stepSel = buildSelect([
    ["", "Любой контур"],
    ["yes", "Ступенчатый"],
    ["no", "Обычный"],
  ], dsState.stepped, (v) => { dsState.stepped = v; dsState.offset = 0; reload(); });

  const fbSel = buildSelect([
    ["", "FacadeBench: все"],
    ["pass", "PASS"],
    ["fail", "FAIL"],
    ["pending", "Не проверен"],
    ["na", "N/A"],
  ], dsState.facadebench, (v) => { dsState.facadebench = v; dsState.offset = 0; reload(); });

  const hasFilters = Boolean(dsState.split || dsState.floors || dsState.roof || dsState.stepped || dsState.facadebench || dsState.q);
  const resetBtn = hasFilters ? el("button", { className: "lab-btn", type: "button" }, "Сбросить") : "";
  if (resetBtn) {
    resetBtn.addEventListener("click", () => {
      dsState.split = ""; dsState.floors = ""; dsState.roof = "";
      dsState.stepped = ""; dsState.facadebench = ""; dsState.q = ""; dsState.offset = 0;
      reload();
    });
  }

  const notice = !listing.source_on_disk && listing.source_notice
    ? el("div", { className: "ds-notice" }, listing.source_notice)
    : "";

  const gridOrEmpty = listing.items.length
    ? el("div", { className: "lab-cards-4" }, ...listing.items.map((it) => buildItemCard(it, ctx)))
    : el("div", { className: "lab-empty" },
      listing.source_on_disk ? "Нет домов по выбранным фильтрам" : "Локальные файлы этого источника не загружены на диск");

  const totalPages = Math.max(1, Math.ceil(listing.total / PAGE_SIZE));
  const curPage = Math.floor(dsState.offset / PAGE_SIZE) + 1;
  const prevBtn = el("button", { className: "lab-btn", type: "button", disabled: curPage <= 1 }, "← Пред.");
  const nextBtn = el("button", { className: "lab-btn", type: "button", disabled: curPage >= totalPages }, "След. →");
  prevBtn.addEventListener("click", () => { dsState.offset = Math.max(0, dsState.offset - PAGE_SIZE); reload(); });
  nextBtn.addEventListener("click", () => { dsState.offset += PAGE_SIZE; reload(); });

  const pager = el("div", { className: "lab-pager" },
    el("span", { className: "lab-mono" },
      `Показано ${listing.items.length ? dsState.offset + 1 : 0}–${dsState.offset + listing.items.length} из ${fmtNum(listing.total)}`),
    el("div", { className: "lab-pager-btns" },
      prevBtn,
      el("span", { className: "lab-mono" }, `Стр. ${curPage} / ${totalPages}`),
      nextBtn,
    ),
  );

  const browser = el("section", { className: "lab-panel lab-glass" },
    el("h3", { className: "lab-h" }, "Единый браузер датасета"),
    el("div", { className: "lab-toolbar" }, pills),
    el("div", { className: "lab-toolbar" },
      el("div", { className: "lab-filters" }, search, splitSel, floorSel, roofSel, stepSel, fbSel, resetBtn),
    ),
    notice,
    gridOrEmpty,
    pager,
  );

  root.replaceChildren(el("div", { className: "ds-stack" },
    buildPassportPanel(overview, selectSource),
    browser,
  ));
}
