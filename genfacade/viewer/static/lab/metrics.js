// @ts-check
/** @typedef {import("/static/gen/openapi").components["schemas"]} Schemas */
// Вкладка «Метрики» в GenFacade Lab (gf#739): 6 подвкладок поверх канонического
// `metrics_hub.json` и тонких маршрутов `/api/lab/metrics/*`. Никаких расчётов метрик в JS.

import { api } from "/static/gen/api.js";
import { HouseStage } from "/static/house3d.js";
import { SvgStage } from "/static/stage.js";

/**
 * @template {keyof HTMLElementTagNameMap} K
 * @param {K} tag
 * @param {Record<string, any>} [attrs]
 * @param {...any} children
 * @returns {HTMLElementTagNameMap[K]}
 */
export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k.startsWith("data-") || k.startsWith("aria-")) node.setAttribute(k, String(v));
    else node[k] = v;
  }
  for (const ch of children.flat()) {
    if (ch == null || ch === "" || ch === false) continue;
    node.append(ch instanceof Node ? ch : document.createTextNode(String(ch)));
  }
  return node;
}

const SUBTABS = [
  ["summary", "① Главная сводка (Test 64)"],
  ["compare", "② Сравнение домов"],
  ["blender", "③ Blender vs GPT (12)"],
  ["diffusion", "④ Диффузия и фото-домен"],
  ["step1", "⑤ Шаг 1 и пилот e2e (17)"],
  ["facadebench", "⑥ FacadeBench 0.2.1 и 2AFC"],
];

const SLICE_LABELS = [
  ["all64", "Все 64"],
  ["common_valid", "common-valid"],
  ["stroim_rf", "stroim РФ (15)"],
  ["freefarmhouse", "freefarmhouse (27)"],
  ["solar_decathlon", "solar-decathlon (22)"],
];

const HOUSE_FILTERS = [
  ["all", "Все 64"],
  ["gpt_better", "GPT лучше"],
  ["gpt_refused", "Отказы GPT"],
  ["manual_fail", "FAIL эталона"],
];

const DIFF_METHOD_PAIRS = [
  ["owl", "owl-snap", "OWLv2 → + привязка"],
  ["seg", "seg-snap", "CMP PNG → + привязка"],
  ["svgseg", "svgseg-snap", "CMP SVG → + привязка"],
];

const mState = {
  subtab: "summary",
  mode: /** @type {"blind" | "with_openings"} */ ("with_openings"),
  slice: "all64",
  realism: /** @type {"all23" | "openings"} */ ("all23"),
  houseFilter: "all",
  houseId: "",
  leftMethod: "gpt",
  rightMethod: "manual",
  compareView: /** @type {"2d" | "3d"} */ ("2d"),
  diffOnlyChanged: true,
  blenderHouse: "",
  blenderView: /** @type {"3d" | "2d"} */ ("3d"),
  diffMode: /** @type {"blind" | "with_openings"} */ ("with_openings"),
  diffHouse: "",
  diffPairIdx: 0,
  e2eView: "2d",
  e2eCaseId: "e2e-01",
  light: /** @type {"day" | "sunset"} */ ("day"),
  /** @type {HouseStage[]} */
  stages: [],
  /** @type {Schemas["MetricsHubResponse"] | null} */
  hub: null,
};

export function disposeMetricsStages() {
  for (const st of mState.stages) st.dispose?.();
  mState.stages = [];
}

function statusTag(status) {
  const cls = status === "PASS"
    ? "lab-tag-ok"
    : (status === "REFUSED" || status === "FAIL" ? "lab-tag-err" : "lab-tag-warn");
  return el("span", { className: `lab-tag lab-mono ${cls}` }, status || "—");
}

function fmtNum(val, digits = 3) {
  return typeof val === "number" ? val.toFixed(digits) : "—";
}

function fmtCiCell(val, ci, digits = 3, cls = "") {
  const main = fmtNum(val, digits);
  const sub = Array.isArray(ci) && ci.length === 2
    ? el("div", { className: "lab-muted-cell", style: "font-size:10.5px;white-space:nowrap" },
      `[${Number(ci[0]).toFixed(digits)}, ${Number(ci[1]).toFixed(digits)}]`)
    : null;
  return el("td", { className: `lab-num ${cls}`.trim() }, main, sub);
}

function pillsGroup(items, current, onPick) {
  const wrap = el("div", { className: "lab-pills" });
  for (const [val, label] of items) {
    const btn = el("button", {
      className: `lab-pill${current === val ? " active" : ""}`,
      type: "button",
    }, label);
    btn.addEventListener("click", () => onPick(val));
    wrap.append(btn);
  }
  return wrap;
}

function wrapTable(headers, tbody, numericFrom = 999) {
  const thead = el("thead", {}, el("tr", {},
    ...headers.map((h, i) => el("th", { className: i >= numericFrom ? "lab-num" : "" }, h)),
  ));
  return el("div", { className: "lab-table-wrap" }, el("table", { className: "lab-table" }, thead, tbody));
}

function buildSimpleTable(headers, rows, numericFrom = 1) {
  const tbody = el("tbody", {},
    ...rows.map((r) => el("tr", {},
      ...r.map((cell, i) => el("td", { className: i >= numericFrom ? "lab-num" : "lab-mono" }, cell)),
    )),
  );
  return wrapTable(headers, tbody, numericFrom);
}

function kpiCard(label, value, sub = null) {
  return el("div", { className: "lab-kpi" },
    el("div", { className: "lab-kpi-label" }, label),
    el("div", { className: "lab-kpi-val" }, value),
    sub ? el("div", { className: "lab-kpi-sub lab-mono" }, sub) : null,
  );
}

function labCard(title, badge, ...content) {
  const head = el("div", { className: "lab-card-title" }, el("span", { className: "lab-mono" }, title), badge);
  const body = el("div", { className: "lab-card-body" }, head, ...content);
  return el("div", { className: "lab-card" }, body);
}

function modeToolbar(extraLeft, rightNode, rerender) {
  const mp = pillsGroup([["with_openings", "with_openings"], ["blind", "blind"]], mState.mode, (v) => {
    mState.mode = v; rerender();
  });
  return el("div", { className: "lab-toolbar" },
    el("div", { className: "lab-filters" }, mp, ...extraLeft),
    rightNode,
  );
}

function metaRows(pairs) {
  const nodes = [];
  for (const [k, v] of pairs) {
    nodes.push(el("span", { className: "lab-meta-k" }, k), el("span", { className: "lab-meta-v lab-mono" }, v));
  }
  return el("div", { className: "lab-meta", style: "margin-top:6px" }, ...nodes);
}

// ===== ① ГЛАВНАЯ СВОДКА (TEST 64) =====

/** @param {Schemas["MetricsHubResponse"]} hub */
function renderSummaryTab(hub, rerender) {
  const t64 = hub.test64;
  const modeData = t64.modes[mState.mode];
  const sliceData = modeData?.slices[mState.slice];
  const rows = sliceData?.rows || [];
  const best = sliceData?.best || {};

  const isBest = (col, method) => (best[col] || []).includes(method);
  const gptRow = rows.find((r) => r.method === "gpt");
  const manualRow = rows.find((r) => r.method === "manual");

  const openOnly = mState.realism === "openings";
  const kpis = el("div", { className: "lab-kpis" },
    kpiCard(
      "GPT + Страж · PASS",
      gptRow ? `${gptRow.pass_count}/${gptRow.total}` : "—",
      gptRow ? `${gptRow.pass_pct.toFixed(1)}% [${gptRow.pass_ci_low}–${gptRow.pass_ci_high}%]` : "—",
    ),
    kpiCard(
      "GPT + Страж · F1 окон / дверей",
      gptRow ? `${gptRow.window_f1.toFixed(3)} / ${gptRow.door_f1.toFixed(3)}` : "—",
      gptRow ? `верхние этажи: ${gptRow.upper_f1.toFixed(3)}` : "—",
    ),
    kpiCard(
      openOnly ? "GPT + Страж · open-FID / c2st 17" : "GPT + Страж · FID / c2st 23",
      gptRow
        ? (openOnly
          ? `${fmtNum(gptRow.opening_fid, 2)} / ${fmtNum(gptRow.group_loo_c2st, 3)}`
          : `${fmtNum(gptRow.fid, 2)} / ${fmtNum(gptRow.c2st, 3)}`)
        : "—",
      gptRow
        ? (openOnly ? `open-KID: ${fmtNum(gptRow.opening_kid, 6)}` : `KID: ${fmtNum(gptRow.kid, 6)}`)
        : "—",
    ),
    kpiCard(
      "Эталон (Разметка) · PASS",
      manualRow ? `${manualRow.pass_count}/${manualRow.total}` : "—",
      `срез: ${sliceData?.count ?? 0} домов · режим ${mState.mode}`,
    ),
  );

  const toolbar = modeToolbar(
    [pillsGroup(SLICE_LABELS, mState.slice, (v) => { mState.slice = v; rerender(); })],
    pillsGroup(
      [["all23", "Реализм: Все 23"], ["openings", "Только проёмы (group-LOO + opening FID/KID)"]],
      mState.realism,
      (v) => { mState.realism = v; rerender(); },
    ),
    rerender,
  );

  const headers = openOnly
    ? ["Метод", "PASS", "95% ДИ (Wilson)", "FAIL / Отк.", "F1 окон", "Верх", "F1 дверей", "c2st 17 ↓ (95% ДИ)", "open-FID ↓ (95% ДИ)", "open-KID ↓ (95% ДИ)"]
    : ["Метод", "PASS", "95% ДИ (Wilson)", "FAIL / Отк.", "F1 окон", "Верх", "F1 дверей", "Окон / slope", "FID все ↓ (95% ДИ)", "KID все ↓ (95% ДИ)", "c2st 23 ↓ (95% ДИ)"];

  const tbody = el("tbody");
  for (const r of rows) {
    const rowCls = r.is_reference ? "lab-m-ref-row" : "";
    const cells = [
      el("td", {},
        el("strong", {}, r.label), " ",
        r.is_reference ? el("span", { className: "lab-tag" }, "эталон") : "",
      ),
      el("td", { className: `lab-num ${isBest("pass_pct", r.method) ? "lab-best" : ""}` },
        `${r.pass_count}/${r.total} (${r.pass_pct.toFixed(1)}%)`),
      el("td", { className: "lab-num lab-muted-cell" }, `[${r.pass_ci_low.toFixed(1)}–${r.pass_ci_high.toFixed(1)}%]`),
      el("td", { className: "lab-num" }, `${r.fail_count} / ${r.refused_count}`),
      el("td", { className: `lab-num ${isBest("window_f1", r.method) ? "lab-best" : ""}` }, r.window_f1.toFixed(4)),
      el("td", { className: `lab-num ${isBest("upper_f1", r.method) ? "lab-best" : ""}` }, r.upper_f1.toFixed(4)),
      el("td", { className: `lab-num ${isBest("door_f1", r.method) ? "lab-best" : ""}` }, r.door_f1.toFixed(4)),
    ];
    if (openOnly) {
      cells.push(
        fmtCiCell(r.group_loo_c2st, r.group_loo_c2st_ci, 3, isBest("group_loo_c2st", r.method) ? "lab-best" : ""),
        fmtCiCell(r.opening_fid, r.opening_fid_ci, 3, isBest("opening_fid", r.method) ? "lab-best" : ""),
        fmtCiCell(r.opening_kid, r.opening_kid_ci, 6, isBest("opening_kid", r.method) ? "lab-best" : ""),
      );
    } else {
      cells.push(
        el("td", { className: "lab-num" }, `${r.windows} / ${r.slope}`),
        fmtCiCell(r.fid, r.fid_ci, 3, isBest("fid", r.method) ? "lab-best" : ""),
        fmtCiCell(r.kid, r.kid_ci, 6, isBest("kid", r.method) ? "lab-best" : ""),
        fmtCiCell(r.c2st, r.c2st_ci, 3, isBest("c2st", r.method) ? "lab-best" : ""),
      );
    }
    tbody.append(el("tr", { className: rowCls }, ...cells));
  }

  const note = openOnly && !t64.has_opening_only
    ? el("div", { className: "lab-m-note" },
      "Метрики «Только проёмы» (group-LOO c2st + opening-only FID/KID из gf#730) подхватятся автоматически, как только файл opening_only.json появится в индексе metrics_hub.json.")
    : null;

  const pairedBlock = sliceData?.paired_headers?.length && sliceData?.paired_rows?.length
    ? el("details", { style: "margin-top:14px" },
      el("summary", { className: "lab-h", style: "cursor:pointer;margin-bottom:8px" },
        "Парные разности GPT + Страж минус конкурент · 95 % bootstrap-ДИ и p (gf#730)"),
      buildSimpleTable(sliceData.paired_headers, sliceData.paired_rows, 1),
    )
    : null;

  return el("div", { className: "lab-panel lab-glass" },
    toolbar,
    kpis,
    note,
    wrapTable(headers, tbody, 1),
    pairedBlock,
  );
}

// ===== ОБЩИЙ СИНХРОННЫЙ 3D vs 3D / 2D vs 2D ИНСПЕКТОР + 47-СТРОЧНЫЙ ДИФФ =====

function missingMedia(media, fallback = "Нет сохранённого листа") {
  return el("div", { className: "lab-m-note lab-m-missing" }, media?.refused ? "Отказ модели" : fallback);
}

async function loadStage(box, url, look) {
  const st = new HouseStage(box, look);
  mState.stages.push(st);
  try {
    await st.load(url);
    st.setMode("presentation");
    st.setAtmosphere(mState.light);
    return st;
  } catch (err) {
    box.append(el("div", { className: "lab-empty" }, `3D недоступен: ${err.message}`));
    return null;
  }
}

async function mountSyncedPair(container, opts) {
  disposeMetricsStages();
  const { leftLabel, rightLabel, leftUrl3d, rightUrl3d, leftUrlSvg, rightUrlSvg, viewMode, getLook } = opts;
  const leftBox = el("div", { className: "lab-viewport lab-m-viewport" },
    el("span", { className: "lab-viewport-label" }, leftLabel));
  const rightBox = el("div", { className: "lab-viewport lab-m-viewport" },
    el("span", { className: "lab-viewport-label" }, rightLabel));
  container.replaceChildren(el("div", { className: "lab-split" }, leftBox, rightBox));

  const available = (media) => viewMode === "3d" ? media?.has_3d : media?.has_sheet;
  const left = available(opts.leftMedia);
  const right = available(opts.rightMedia);
  if (!left) leftBox.append(missingMedia(opts.leftMedia));
  if (!right) rightBox.append(missingMedia(opts.rightMedia));
  if (!left && !right) return null;

  if (viewMode === "3d") {
    const look = await getLook();
    const [stL, stR] = await Promise.all([
      left ? loadStage(leftBox, leftUrl3d, look) : null,
      right ? loadStage(rightBox, rightUrl3d, look) : null,
    ]);
    if (stL && stR) {
      stL.setCameraSync((v, o) => stR.applyCamera(v, o));
      stR.setCameraSync((v, o) => stL.applyCamera(v, o));
    }
    return { stL, stR };
  }

  const loadSvg = async (box, url) => {
    try {
      const stage = new SvgStage(box, {});
      await stage.load(url);
    } catch (err) {
      box.append(el("div", { className: "lab-empty" }, `SVG недоступен: ${err.message}`));
    }
  };
  await Promise.all([left && loadSvg(leftBox, leftUrlSvg), right && loadSvg(rightBox, rightUrlSvg)]);
  return null;
}

/** @param {Schemas["SideMetricsSummary"]} side */
function renderSideCard(side, title) {
  const items = [
    el("div", { className: "lab-card-title" }, el("span", { className: "lab-mono" }, title), statusTag(side.status)),
  ];
  if (side.window_f1 != null || side.door_f1 != null) {
    items.push(el("div", { className: "lab-card-meta lab-mono" },
      `F1 окон: ${side.window_f1 != null ? side.window_f1.toFixed(4) : "—"} · F1 дверей: ${side.door_f1 != null ? side.door_f1.toFixed(4) : "—"}`));
  }
  if (side.fails?.length) {
    items.push(el("div", { className: "lab-card-meta" },
      ...side.fails.map((f) => el("span", { className: "lab-tag lab-tag-err lab-mono" }, f))));
  }
  if (side.refusal_code) {
    items.push(el("div", { className: "lab-m-refusal" },
      el("span", { className: "lab-tag lab-tag-err lab-mono" }, side.refusal_code), " ",
      side.refusal_text || "",
      side.refusal_detail ? el("div", { className: "lab-mono lab-m-detail" }, side.refusal_detail) : null,
    ));
  }
  return el("div", { className: "lab-card" }, el("div", { className: "lab-card-body" }, ...items));
}

/** @param {Schemas["HouseDiffResponse"]} diff */
function renderChecksDiffSection(diff, leftTitle, rightTitle) {
  const details = el("details", { className: "lab-m-details", open: true });
  const summary = el("summary", { className: "lab-h", style: "cursor:pointer;margin-bottom:10px" },
    el("span", {}, `FacadeBench 0.2.1 · ${diff.total_checks} проверок (различий: ${diff.changed_checks})`),
  );
  const toggleBtn = el("button", { className: "lab-btn", type: "button" },
    mState.diffOnlyChanged ? "Показать все 47" : "Только различия");
  const tbody = el("tbody");

  const draw = () => {
    const list = mState.diffOnlyChanged ? diff.checks.filter((c) => c.changed) : diff.checks;
    toggleBtn.textContent = mState.diffOnlyChanged ? `Показать все (${diff.total_checks})` : `Только различия (${diff.changed_checks})`;
    tbody.replaceChildren();
    if (!list.length) {
      const emptyCell = el("td", { colSpan: 5, className: "lab-empty" }, "Все проверки совпадают");
      tbody.append(el("tr", {}, emptyCell));
      return;
    }
    for (const c of list) {
      const tierTag = c.hard
        ? el("span", { className: "lab-tag lab-tag-accent" }, "обяз.")
        : el("span", { className: "lab-tag" }, "мягк./info");
      tbody.append(el("tr", { className: c.changed ? "lab-m-diff-changed" : "" },
        el("td", {}, el("div", { className: "lab-mono", style: "font-weight:600" }, c.id),
          el("div", { style: "font-size:11px;color:var(--lab-muted)" }, c.title)),
        el("td", {}, tierTag),
        el("td", {}, statusTag(c.left_status), " ", el("span", { className: "lab-mono" }, c.left_value)),
        el("td", {}, statusTag(c.right_status), " ", el("span", { className: "lab-mono" }, c.right_value)),
        el("td", { className: "lab-mono", style: "font-size:11px;color:var(--lab-muted)" },
          [...c.left_issues, ...c.right_issues].slice(0, 2).join("; ") || "—"),
      ));
    }
  };
  toggleBtn.addEventListener("click", (e) => {
    e.preventDefault();
    mState.diffOnlyChanged = !mState.diffOnlyChanged;
    draw();
  });
  draw();

  details.append(
    summary,
    el("div", { className: "lab-toolbar", style: "margin-bottom:8px" },
      el("span", { className: "lab-mono", style: "font-size:11.5px;color:var(--lab-muted)" }, `${leftTitle} vs ${rightTitle}`),
      toggleBtn,
    ),
    wrapTable(["Проверка", "Тип", leftTitle, rightTitle, "Замечания"], tbody),
  );
  return details;
}

// ===== ② СРАВНЕНИЕ ДОМОВ БОК-О-БОК =====

/** @param {Schemas["MetricsHubResponse"]} hub */
async function renderCompareTab(hub, host, getLook, signal, rerender) {
  const houses = hub.houses.filter((h) => {
    const hm = h.modes[mState.mode];
    if (!hm) return false;
    if (mState.houseFilter === "gpt_better") return hm.gpt_better;
    if (mState.houseFilter === "gpt_refused") return hm.gpt_refused;
    if (mState.houseFilter === "manual_fail") return hm.manual_fail;
    return true;
  });
  if (!houses.some((h) => h.id === mState.houseId)) mState.houseId = houses[0]?.id || "";

  const houseSel = el("select", { className: "lab-select", "aria-label": "Дом" },
    ...houses.map((h) => el("option", { value: h.id, selected: h.id === mState.houseId },
      `${h.id} (${h.origin})`)),
  );
  houseSel.addEventListener("change", () => { mState.houseId = houseSel.value; rerender(); });

  const methods = hub.test64.methods;
  const makeMethodSel = (cur, label, onSet) => {
    const s = el("select", { className: "lab-select", "aria-label": label },
      ...methods.map((m) => el("option", { value: m.id, selected: m.id === cur }, m.label)),
    );
    s.addEventListener("change", () => { onSet(s.value); rerender(); });
    return s;
  };
  const leftSel = makeMethodSel(mState.leftMethod, "Левый метод", (v) => { mState.leftMethod = v; });
  const rightSel = makeMethodSel(mState.rightMethod, "Правый метод", (v) => { mState.rightMethod = v; });

  const resetCamBtn = el("button", { className: "lab-btn", type: "button", hidden: mState.compareView !== "3d" }, "Сброс камеры");
  const lightBtn = el("button", { className: "lab-btn", type: "button", hidden: mState.compareView !== "3d" },
    mState.light === "day" ? "Закат" : "День");

  const toolbar = modeToolbar(
    [pillsGroup(HOUSE_FILTERS, mState.houseFilter, (v) => { mState.houseFilter = v; rerender(); })],
    el("div", { className: "lab-filters" },
      houseSel, leftSel, el("span", { className: "lab-mono" }, "vs"), rightSel,
      pillsGroup([["2d", "2D-листы (SVG)"], ["3d", "3D vs 3D"]], mState.compareView, (v) => {
        mState.compareView = v; rerender();
      }),
      resetCamBtn, lightBtn,
    ),
    rerender,
  );

  const stageWrap = el("div", { style: "margin-bottom:14px" });
  const cardsWrap = el("div", { className: "lab-split", style: "margin-bottom:14px" });
  const diffWrap = el("div");
  const panel = el("div", { className: "lab-panel lab-glass" }, toolbar, stageWrap, cardsWrap, diffWrap);
  host.replaceChildren(panel);

  if (!mState.houseId) {
    stageWrap.replaceChildren(el("div", { className: "lab-empty" }, "Нет домов по выбранному фильтру"));
    return;
  }

  const cells = houses.find((h) => h.id === mState.houseId)?.modes[mState.mode].methods;
  const leftLbl = methods.find((m) => m.id === mState.leftMethod)?.label || mState.leftMethod;
  const rightLbl = methods.find((m) => m.id === mState.rightMethod)?.label || mState.rightMethod;
  const base = `/api/lab/metrics/house/${mState.mode}`;

  const [diff, pair] = await Promise.all([
    api("GET", "/api/lab/metrics/house/{mode}/{house_id}/diff", {
      params: { mode: mState.mode, house_id: mState.houseId },
      query: { left: mState.leftMethod, right: mState.rightMethod },
      signal,
    }),
    mountSyncedPair(stageWrap, {
      leftMedia: cells?.[mState.leftMethod],
      rightMedia: cells?.[mState.rightMethod],
      leftLabel: `${leftLbl} · ${mState.houseId}`,
      rightLabel: `${rightLbl} · ${mState.houseId}`,
      leftUrl3d: `${base}/${mState.leftMethod}/${mState.houseId}/house3d`,
      rightUrl3d: `${base}/${mState.rightMethod}/${mState.houseId}/house3d`,
      leftUrlSvg: `${base}/${mState.leftMethod}/${mState.houseId}/sheet.svg`,
      rightUrlSvg: `${base}/${mState.rightMethod}/${mState.houseId}/sheet.svg`,
      viewMode: mState.compareView,
      getLook,
    }),
  ]);

  if (pair) {
    resetCamBtn.addEventListener("click", () => { (pair.stL || pair.stR)?.fit(); });
    lightBtn.addEventListener("click", () => {
      mState.light = mState.light === "day" ? "sunset" : "day";
      lightBtn.textContent = mState.light === "day" ? "Закат" : "День";
      pair.stL?.setAtmosphere(mState.light);
      pair.stR?.setAtmosphere(mState.light);
    });
  }

  cardsWrap.replaceChildren(
    renderSideCard(diff.left, leftLbl),
    renderSideCard(diff.right, rightLbl),
  );
  diffWrap.replaceChildren(renderChecksDiffSection(diff, leftLbl, rightLbl));
}

// ===== ③ ВНЕШНИЙ 3D-ГЕНЕРАТОР (BLENDER VS GPT, 12 ДОМОВ) =====

/** @param {Schemas["MetricsHubResponse"]} hub */
async function renderBlenderTab(hub, host, getLook, signal, rerender) {
  const b12 = hub.blender12;
  if (!b12.houses.some((h) => h.id === mState.blenderHouse)) {
    mState.blenderHouse = b12.houses[0]?.id || "";
  }
  const sel = el("select", { className: "lab-select", "aria-label": "Дом Blender" },
    ...b12.houses.map((h) => el("option", { value: h.id, selected: h.id === mState.blenderHouse },
      `${h.id} (${h.width_m}×${h.depth_m} м · ${h.floors} эт. · ${h.roof})`)),
  );
  sel.addEventListener("change", () => { mState.blenderHouse = sel.value; rerender(); });

  const resetBtn = el("button", { className: "lab-btn", type: "button", hidden: mState.blenderView !== "3d" }, "Сброс камеры");
  const stageWrap = el("div", { style: "margin-bottom:14px" });
  const diffWrap = el("div");

  const summaryPanel = el("div", { className: "lab-panel lab-glass" },
    el("h3", { className: "lab-h" }, "Blender building_tools vs GPT + Страж · 12 домов (FacadeBench 0.2.1)"),
    b12.summary_headers.length
      ? buildSimpleTable(b12.summary_headers, b12.summary_rows, 1)
      : el("div", { className: "lab-empty" }, "Сводная таблица недоступна"),
  );

  const inspectPanel = el("div", { className: "lab-panel lab-glass" },
    el("div", { className: "lab-toolbar" },
      el("div", { className: "lab-filters" }, sel),
      el("div", { className: "lab-filters" },
        pillsGroup([["3d", "3D vs 3D"], ["2d", "2D-развёртки (SVG)"]], mState.blenderView, (v) => {
          mState.blenderView = v; rerender();
        }),
        resetBtn,
      ),
    ),
    stageWrap,
    diffWrap,
  );
  host.replaceChildren(el("div", { className: "lab-m-stack" }, summaryPanel, inspectPanel));

  const entry = b12.houses.find((h) => h.id === mState.blenderHouse);
  if (entry?.has_blender || entry?.has_gpt) {
    const [diff, pair] = await Promise.all([
      api("GET", "/api/lab/metrics/blender/{house_id}/diff", {
        params: { house_id: mState.blenderHouse },
        signal,
      }),
      mountSyncedPair(stageWrap, {
        leftMedia: { has_3d: entry.has_blender, has_sheet: entry.has_blender },
        rightMedia: { has_3d: entry.has_gpt, has_sheet: entry.has_gpt },
        leftLabel: `Blender building_tools · ${mState.blenderHouse}`,
        rightLabel: `GPT + Страж · ${mState.blenderHouse}`,
        leftUrl3d: `/api/lab/metrics/blender/blender/${mState.blenderHouse}/house3d`,
        rightUrl3d: `/api/lab/metrics/blender/gpt/${mState.blenderHouse}/house3d`,
        leftUrlSvg: `/api/lab/metrics/blender/blender/${mState.blenderHouse}/sheet.svg`,
        rightUrlSvg: `/api/lab/metrics/blender/gpt/${mState.blenderHouse}/sheet.svg`,
        viewMode: mState.blenderView,
        getLook,
      }),
    ]);
    if (pair) resetBtn.addEventListener("click", () => (pair.stL || pair.stR)?.fit());
    diffWrap.replaceChildren(renderChecksDiffSection(diff, "building_tools", "GPT + Страж"));
  } else {
    stageWrap.replaceChildren(el("div", { className: "lab-empty" }, "Локальные JSON Blender не найдены"));
  }
}

// ===== ④ ДИФФУЗИЯ И ФОТО-ДОМЕН =====

/** @param {Schemas["MetricsHubResponse"]} hub */
async function renderDiffusionTab(hub, signal, rerender) {
  const houses = hub.houses;
  if (!houses.some((h) => h.id === mState.diffHouse)) mState.diffHouse = houses[0]?.id || "";
  const [rawM, snapM, pairLbl] = DIFF_METHOD_PAIRS[mState.diffPairIdx] || DIFF_METHOD_PAIRS[0];

  const houseSel = el("select", { className: "lab-select", "aria-label": "Дом диффузии" },
    ...houses.map((h) => el("option", { value: h.id, selected: h.id === mState.diffHouse }, h.id)),
  );
  houseSel.addEventListener("change", () => { mState.diffHouse = houseSel.value; rerender(); });

  const pairPills = pillsGroup(
    DIFF_METHOD_PAIRS.map((p, i) => [String(i), p[2]]),
    String(mState.diffPairIdx),
    (v) => { mState.diffPairIdx = Number(v); rerender(); },
  );

  const previewWrap = el("div", { className: "lab-split", style: "margin-bottom:14px" });
  const errWrap = el("div", { style: "margin-bottom:14px" });

  if (mState.diffHouse) {
    const cells = houses.find((h) => h.id === mState.diffHouse)?.modes[mState.diffMode].methods;
    const raw = cells?.[rawM];
    const snap = cells?.[snapM];
    const pngUrl = `/api/lab/metrics/house/${mState.diffMode}/${rawM}/${mState.diffHouse}/preview.png`;
    const svgUrl = `/api/lab/metrics/house/${mState.diffMode}/${snapM}/${mState.diffHouse}/sheet.svg`;
    const leftCard = labCard(
      `Исходный PNG (${rawM})`,
      el("span", { className: "lab-tag" }, mState.diffMode),
      raw?.has_preview
        ? el("img", { className: "lab-m-media", src: pngUrl, alt: `${mState.diffHouse} ${rawM}`, loading: "lazy" })
        : missingMedia(raw, "Нет сохранённого PNG"),
    );
    const svgBox = el("div", { className: "lab-viewport lab-m-viewport-sm" },
      el("span", { className: "lab-viewport-label" }, `Векторный лист (${snapM})`));
    const rightCard = labCard(
      `После парсера и привязки (${snapM})`,
      el("span", { className: "lab-tag lab-tag-accent" }, pairLbl),
      svgBox,
    );
    previewWrap.replaceChildren(leftCard, rightCard);

    const [diff] = await Promise.all([
      api("GET", "/api/lab/metrics/house/{mode}/{house_id}/diff", {
        params: { mode: mState.diffMode, house_id: mState.diffHouse },
        query: { left: rawM, right: snapM },
        signal,
      }),
      (async () => {
        try {
          if (!snap?.has_sheet) return svgBox.append(missingMedia(snap));
          const st = new SvgStage(svgBox, {});
          await st.load(svgUrl);
        } catch (err) {
          svgBox.append(el("div", { className: "lab-empty" }, `SVG недоступен: ${err.message}`));
        }
      })(),
    ]);
    errWrap.replaceChildren(el("div", { className: "lab-split" },
      renderSideCard(diff.left, `До привязки (${rawM})`),
      renderSideCard(diff.right, `После привязки (${snapM})`),
    ));
  }

  const drawPanel = el("div", { className: "lab-panel lab-glass" },
    el("h3", { className: "lab-h" }, "Чертёжный домен · диффузия (SDXL / ControlNet) и парсеры"),
    el("div", { className: "lab-toolbar" },
      el("div", { className: "lab-filters" },
        pillsGroup([["with_openings", "ControlNet (with_openings)"], ["blind", "SDXL (blind)"]], mState.diffMode, (v) => {
          mState.diffMode = v; rerender();
        }),
        pairPills,
      ),
      houseSel,
    ),
    previewWrap,
    errWrap,
    hub.diffusion.fail_headers.length
      ? el("div", {},
        el("h4", { className: "lab-h", style: "margin-top:8px" }, "Обязательные проверки с FAIL (blind / with_openings)"),
        buildSimpleTable(hub.diffusion.fail_headers, hub.diffusion.fail_rows, 1))
      : null,
  );

  // Блок B: Фото-домен (3 дома dev)
  const photo = hub.photo3;
  const photoCards = el("div", { className: "lab-m-stack", style: "margin-top:14px" });
  for (const h of photo.houses) {
    /** @type {[string, string | undefined, Schemas["PhotoConditionScore"] | null][]} */
    const conds = [
      ["Маска плана", h.has_plan_mask ? h.plan_mask_url : undefined, null],
      ["Маска GPT + Страж", h.has_gpt_mask ? h.gpt_mask_url : undefined, null],
      ["SDXL (текст)", h.conditions.sdxl?.image_url, h.conditions.sdxl ?? null],
      ["ControlNet (план)", h.conditions.control?.image_url, h.conditions.control ?? null],
      ["ControlNet (GPT + Страж)", h.conditions.gpt?.image_url, h.conditions.gpt ?? null],
    ];
    const grid = el("div", { className: "lab-m-photo-grid" },
      ...conds.map(([lbl, url, sc]) => el("div", { className: "lab-card" },
        el("div", { className: "lab-thumb" },
          url && (!sc || sc.has_preview) ? el("img", { src: url, alt: `${h.id} ${lbl}`, loading: "lazy" }) : el("span", {}, "—")),
        el("div", { className: "lab-card-body" },
          el("div", { className: "lab-card-title" }, el("span", { className: "lab-mono", style: "font-size:11.5px" }, lbl)),
          sc ? el("div", { className: "lab-card-meta lab-mono" },
            `CLIP ${fmtNum(sc.clipscore, 2)} · Aes ${fmtNum(sc.aesthetic, 2)} · Pick ${fmtNum(sc.pick_probability, 3)}`) : null,
        ),
      )),
    );
    photoCards.append(el("div", { className: "lab-input-card" },
      el("div", { className: "lab-input-head" },
        el("span", { className: "lab-tag lab-tag-accent lab-mono" }, h.id),
        el("span", { style: "color:var(--lab-muted)" }, h.prompt),
      ),
      grid,
    ));
  }

  const photoPanel = el("div", { className: "lab-panel lab-glass" },
    el("h3", { className: "lab-h" }, "Фото-домен · пилот на dev (CLIPScore / PickScore / HPSv2 / Aesthetic)"),
    photo.summary_headers.length ? buildSimpleTable(photo.summary_headers, photo.summary_rows, 1) : null,
    photo.houses.length ? photoCards : el("div", { className: "lab-empty" }, "Изображения фото-домена не загружены"),
  );

  return el("div", { className: "lab-m-stack" }, drawPanel, photoPanel);
}

// ===== ⑤ ШАГ 1 (QWEN3-4B) + СКВОЗНОЙ ПИЛОТ (E2E, 17 ДОМОВ) =====

/** @param {Schemas["MetricsHubResponse"]} hub */
function renderStep1E2eTab(hub, rerender) {
  const s1 = hub.step1;
  const e2e = hub.e2e17;
  const curCase = e2e.cases.find((c) => c.id === mState.e2eCaseId) || e2e.cases[0];

  const step1Panel = el("div", { className: "lab-panel lab-glass" },
    el("h3", { className: "lab-h" }, "Шаг 1 · Qwen3-4B QLoRA (500 контрольных сценариев)"),
    s1.exam_headers.length ? buildSimpleTable(s1.exam_headers, s1.exam_rows, 2) : null,
    s1.text_headers.length ? el("div", { style: "margin-top:14px" },
      el("h4", { className: "lab-h" }, "Соответствие тексту: векторная prompt.score vs CLIP-T и VQAScore (N = 30)"),
      buildSimpleTable(s1.text_headers, s1.text_rows, 1)) : null,
  );

  const tb = el("tbody");
  for (const c of e2e.cases) {
    const tr = el("tr", { className: `clickable${c.id === curCase?.id ? " lab-m-row-active" : ""}` },
      el("td", { className: "lab-mono", style: "font-weight:600" }, c.id),
      el("td", {}, c.footprint),
      el("td", { style: "max-width:340px" }, c.prompt),
      el("td", { className: "lab-mono" }, c.spec_summary),
      el("td", { className: "lab-mono" }, c.validator),
      el("td", {}, statusTag(c.passed ? "PASS" : "FAIL"), " ", el("span", { className: "lab-mono", style: "font-size:11px" }, c.passed ? "" : c.facadebench)),
      el("td", { className: "lab-num" }, c.time_s),
    );
    tr.addEventListener("click", () => { mState.e2eCaseId = c.id; rerender(); });
    tb.append(tr);
  }

  const caseInspect = curCase
    ? el("div", { className: "lab-split", style: "margin-bottom:14px" },
      labCard(
        `${curCase.id} · Входной SVG-план`,
        el("span", { className: "lab-tag" }, curCase.footprint),
        curCase.has_preview ? el("img", {
          className: "lab-input-plan",
          src: `/api/lab/metrics/e2e/${curCase.id}/plan.svg`,
          alt: curCase.id,
        }) : el("div", { className: "lab-empty" }, "Нет входного плана"),
      ),
      labCard(
        "Свободный русский текст → результат",
        statusTag(curCase.passed ? "PASS" : "FAIL"),
        el("div", { style: "font-size:13px;line-height:1.5" }, curCase.prompt),
        curCase.refused && curCase.has_sheet
          ? el("div", { className: "lab-m-note" }, "В пилоте отказ. Показан лист отдельного прогона.")
          : null,
        curCase.has_3d ? pillsGroup([["2d", "2D"], ["3d", "3D"]], mState.e2eView, (v) => {
          mState.e2eView = v; rerender();
        }) : null,
        curCase.has_3d && mState.e2eView === "3d"
          ? el("div", { className: "lab-viewport lab-m-viewport", "data-e2e": curCase.id })
          : curCase.has_sheet
            ? el("img", { className: "lab-m-media", src: `/api/lab/metrics/e2e/${curCase.id}/sheet.svg`, alt: curCase.id })
            : missingMedia(curCase, "Нет сохранённого листа e2e-pilot"),
        metaRows([
          ["План", curCase.plan],
          ["Сторон / проёмов", curCase.sides_openings],
          ["Параметры", curCase.spec_summary],
          ["Валидатор", curCase.validator],
          ["FacadeBench", curCase.facadebench],
        ]),
      ),
    )
    : null;

  const e2ePanel = el("div", { className: "lab-panel lab-glass" },
    el("div", { className: "lab-toolbar" },
      el("h3", { className: "lab-h", style: "margin:0" }, `Сквозной пилот e2e (17 независимых входов)`),
      el("div", { className: "lab-pills" },
        el("span", { className: `lab-tag lab-mono ${e2e.runner === "gpu" ? "lab-tag-accent" : ""}` },
          e2e.runner === "gpu" ? "GPU: Qwen3-4B + GPT-10.8M" : "CPU fallback"),
        el("span", { className: "lab-tag lab-mono" }, `Всего: ${e2e.total}`),
        el("span", { className: "lab-tag lab-tag-ok lab-mono" }, `PASS: ${e2e.passed}/${e2e.total}`),
      ),
    ),
    caseInspect,
    wrapTable(["Кейс", "Контур", "Свободный русский текст", "Параметры", "Валидатор", "FacadeBench 0.2.1", "Время, с"], tb, 6),
  );

  return el("div", { className: "lab-m-stack" }, step1Panel, e2ePanel);
}

// ===== ⑥ FACADEBENCH 0.2.1 И 2AFC =====

/** @param {Schemas["MetricsHubResponse"]} hub */
function renderFacadeBenchTab(hub) {
  const fb = hub.facadebench;
  const afc = hub.two_afc;

  const hardCnt = fb.checks.filter((c) => c.tier === "hard").length;
  const softCnt = fb.checks.filter((c) => c.tier === "soft").length;
  const infoCnt = fb.checks.filter((c) => c.tier === "info").length;

  const defectsPanel = el("div", { className: "lab-panel lab-glass" },
    el("h3", { className: "lab-h" }, "Матрица чувствительности к 9 искусственным дефектам (gf#731)"),
    fb.defects_headers.length
      ? buildSimpleTable(fb.defects_headers, fb.defects_rows, 1)
      : el("div", { className: "lab-empty" }, "Таблица чувствительности недоступна"),
    fb.pass_sensitivity_headers.length
      ? el("div", { style: "margin-top:14px" },
        el("h4", { className: "lab-h" }, "Чувствительность PASS: 0.2.0 vs 0.2.1 vs жёсткий entry_fit"),
        buildSimpleTable(fb.pass_sensitivity_headers, fb.pass_sensitivity_rows, 1))
      : null,
  );

  const checksPanel = el("div", { className: "lab-panel lab-glass" },
    el("div", { className: "lab-toolbar" },
      el("h3", { className: "lab-h", style: "margin:0" }, `Раскладка ${fb.total_checks} проверок (${fb.profile})`),
      el("div", { className: "lab-pills" },
        el("span", { className: "lab-tag lab-tag-accent lab-mono" }, `Обязательных: ${hardCnt}`),
        el("span", { className: "lab-tag lab-tag-warn lab-mono" }, `Мягких: ${softCnt}`),
        el("span", { className: "lab-tag lab-mono" }, `INFO: ${infoCnt}`),
      ),
    ),
    wrapTable(
      ["ID", "Название", "Группа", "Уровень", "Ед."],
      el("tbody", {}, ...fb.checks.map((c) => el("tr", {},
        el("td", { className: "lab-mono", style: "font-weight:600" }, c.id),
        el("td", {}, c.title),
        el("td", { className: "lab-mono" }, c.group || "—"),
        el("td", {}, el("span", {
          className: `lab-tag ${c.tier === "hard" ? "lab-tag-accent" : (c.tier === "soft" ? "lab-tag-warn" : "")}`,
        }, c.tier)),
        el("td", { className: "lab-mono" }, c.unit || "—"),
      ))),
    ),
  );

  const afcPanel = el("div", { className: "lab-panel lab-glass" },
    el("div", { className: "lab-toolbar" },
      el("h3", { className: "lab-h", style: "margin:0" }, "Человеческая оценка 2AFC (Davidson BT · non-raster ROC-AUC · α Криппендорфа)"),
      el("span", { className: `lab-tag lab-mono ${afc.status === "ready" ? "lab-tag-ok" : "lab-tag-warn"}` },
        afc.status === "ready" ? "голоса загружены" : "ожидание голосов"),
    ),
    el("div", { className: "lab-kpis" },
      kpiCard("Пары 2AFC (panel24 / panel32)", `${afc.panel24_pairs} / ${afc.panel32_pairs}`),
      kpiCard("non-raster ROC-AUC", afc.non_raster_roc_auc != null ? afc.non_raster_roc_auc.toFixed(3) : "—"),
      kpiCard("α Криппендорфа", afc.krippendorff_alpha != null ? afc.krippendorff_alpha.toFixed(3) : "—"),
      kpiCard("Davidson BT строк", String((afc.davidson_bt || []).length)),
    ),
    afc.note ? el("div", { className: "lab-m-note" }, afc.note) : null,
    afc.davidson_bt?.length
      ? el("pre", { className: "lab-code" }, JSON.stringify({
        davidson_bt: afc.davidson_bt,
        itt_vs_conditional: afc.itt_vs_conditional,
      }, null, 2))
      : null,
  );

  return el("div", { className: "lab-m-stack" }, defectsPanel, afcPanel, checksPanel);
}

// ===== ТОЧКА ВХОДА ВКЛАДКИ «МЕТРИКИ» =====

/**
 * @param {HTMLElement} root
 * @param {{ getLook: () => Promise<any>, signal?: AbortSignal, isCurrent: () => boolean }} ctx
 */
export async function renderMetricsHub(root, ctx) {
  disposeMetricsStages();
  root.replaceChildren(el("div", { className: "lab-panel lab-glass lab-empty" }, "Загрузка сводки метрик…"));
  const hub = await api("GET", "/api/lab/metrics/hub", { signal: ctx.signal });
  if (!ctx.isCurrent()) return;
  mState.hub = hub;

  const subBar = el("div", { className: "lab-subtabs lab-m-subtabs" });
  const subHost = el("div");
  const shell = el("div", { className: "lab-m-stack" },
    el("div", { className: "lab-panel lab-glass", style: "padding:10px 14px" }, subBar),
    subHost,
  );
  root.replaceChildren(shell);

  let renderSeq = 0;
  const drawSub = async () => {
    const mySeq = ++renderSeq;
    disposeMetricsStages();
    subBar.querySelectorAll(".lab-subtab").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-sub") === mState.subtab);
    });
    if (mState.subtab === "summary") {
      subHost.replaceChildren(renderSummaryTab(hub, drawSub));
    } else if (mState.subtab === "compare") {
      await renderCompareTab(hub, subHost, ctx.getLook, ctx.signal, drawSub);
    } else if (mState.subtab === "blender") {
      await renderBlenderTab(hub, subHost, ctx.getLook, ctx.signal, drawSub);
    } else if (mState.subtab === "diffusion") {
      subHost.replaceChildren(el("div", { className: "lab-panel lab-glass lab-empty" }, "Загрузка диффузии и фото-домена…"));
      const node = await renderDiffusionTab(hub, ctx.signal, drawSub);
      if (mySeq === renderSeq && ctx.isCurrent()) subHost.replaceChildren(node);
    } else if (mState.subtab === "step1") {
      subHost.replaceChildren(renderStep1E2eTab(hub, drawSub));
      const box = subHost.querySelector("[data-e2e]");
      if (box) {
        const look = await ctx.getLook();
        if (mySeq !== renderSeq || !ctx.isCurrent()) return;
        await loadStage(box, `/api/lab/metrics/e2e/${box.getAttribute("data-e2e")}/house3d`, look);
      }
    } else {
      subHost.replaceChildren(renderFacadeBenchTab(hub));
    }
  };

  for (const [key, label] of SUBTABS) {
    const btn = el("button", { className: "lab-subtab", type: "button", "data-sub": key }, label);
    btn.addEventListener("click", () => { mState.subtab = key; drawSub(); });
    subBar.append(btn);
  }
  await drawSub();
}
