// @ts-check
/** @typedef {import("/static/gen/openapi").components["schemas"]} Schemas */
// Вкладка «Метрики» в GenFacade Lab (gf#739): подвкладки поверх канонического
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
  ["frontier", "GPT и LLM"],
  ["compare", "② Сравнение домов"],
  ["blender", "③ Blender vs GPT (12)"],
  ["diffusion", "④ Диффузия и фото-домен"],
  ["step1", "⑤ Шаг 1 и пилот e2e (17)"],
  ["facadebench", "⑥ FacadeBench 0.2.1 и 2AFC"],
];

const CONTEXT = {
  frontier: "Шаг 4 · те же 64 дома manual/test, одинаковые параметры и планы. До пяти попыток на часть дома.",
  compare: "Два метода на одном доме в 2D или 3D и различия в проверках FacadeBench.",
  blender: "Фасады Blender и GPT + Страж на 12 домах с одинаковыми планами.",
  diffusion: "Проёмы до и после привязки к сетке и качество изображений на фотографиях.",
  step1: "Как модель извлекает параметры из текста и как весь модуль справляется с 17 домами.",
  facadebench: "Какие дефекты находит FacadeBench и какие фасады выбирают люди в парных сравнениях.",
};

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
  subtab: new URLSearchParams(location.search).get("study") === "llm" ? "frontier" : "summary",
  mode: /** @type {"blind" | "with_openings"} */ ("with_openings"),
  slice: "all64",
  showCi: false,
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

const GROUPS = [
  ["★ Наш метод", ["gpt", "axes"]],
  ["Эвристики и правила", ["grid", "genplan", "anchor"]],
  ["Диффузия · растр + парсер", ["owl-snap"]],
  ["Ориентиры", ["manual", "random"]],
];

const BADGES = { gpt: "НАШ МЕТОД", axes: "ablation", manual: "эталон", random: "нижний контроль" };

function methodName(row) {
  return { axes: "Гибрид dev_axes", manual: "Ручная разметка" }[row.method] || row.label;
}

function columns(open) {
  return [
    { key: "pass_pct", name: "FacadeBench PASS", digits: 1, help: "Доля домов, прошедших все обязательные проверки." },
    { key: "window_f1", name: "F1 окон", digits: 4, help: "Насколько точно найдены окна разметки с учётом пропусков и лишних окон." },
    { key: open ? "opening_fid" : "fid", name: open ? "open-FID" : "FID", digits: 3, lower: true,
      help: "Расстояние между распределениями признаков генерации и разметки по их средним и разбросу." },
    { key: open ? "group_loo_c2st" : "c2st", name: open ? "c2st 17" : "c2st", digits: 3, lower: true,
      help: "Как точно классификатор отличает генерацию от разметки. 0,5 = как реальные дома." + (open ? " Оценка group-LOO." : "") },
    { key: open ? "opening_kid" : "kid", name: open ? "open-KID" : "KID", digits: 6, lower: true,
      help: "Различие распределений по попарному сходству признаков сгенерированных и реальных фасадов." },
    { key: "upper_f1", name: "F1 верх", digits: 4, help: "Совпадение окон верхних этажей с разметкой." },
    { key: "door_f1", name: "F1 дверей", digits: 4, help: "Совпадение дверей с разметкой с учётом пропусков и лишних дверей." },
  ];
}

function heading(col) {
  const title = col.help + (col.lower ? " ↓ Ниже лучше." : " ↑ Выше лучше.");
  return el("span", { className: "mb-help", title }, col.name, col.lower ? " ↓" : " ↑", el("sup", {}, "?"));
}

function takeaway(slice, cols, byId) {
  const gpt = byId.get("gpt");
  const ref = byId.get("manual");
  const mode = mState.mode === "blind" ? "без заданных проёмов" : "с проёмами из плана";
  const card = el("section", { className: "lab-panel lab-glass mb-take" },
    el("h3", {}, "Главный вывод"),
    el("div", {}, `manual/test · Домов в срезе — ${slice.count} · Сравниваем GPT + Страж, правила и диффузию ${mode}.`));
  if (!gpt) return card;
  const pass = `PASS ${gpt.pass_count}/${gpt.total}`;
  const comparison = !ref ? "" : gpt.pass_pct === ref.pass_pct
    ? ", как у эталона" : ` против ${ref.pass_count}/${ref.total} у эталона`;
  const leaders = (col) => (slice.best[col.key] || []).map(id => byId.get(id)).filter(Boolean);
  const wins = new Map();
  for (const col of [cols[2], cols[4], cols[3]]) {
    const top = leaders(col).map(methodName).join(" и ");
    if (top) wins.set(top, [...(wins.get(top) || []), col.name]);
  }
  const highlights = Array.from(wins, ([name, metrics]) => `По ${metrics.join(", ")} впереди ${name}.`);
  card.append(el("div", {}, el("strong", {}, "GPT + Страж"), ` · ${pass}${comparison}. `, highlights.join(" ")));
  const f1 = leaders(cols[1]);
  if (f1.length) card.append(el("div", {}, `По F1 окон впереди ${f1.map(methodName).join(" и ")} (${fmtNum(f1[0].window_f1, 4)}), у GPT — ${fmtNum(gpt.window_f1, 4)}.`));
  return card;
}

function chart(cols, byId) {
  const methods = ["gpt", "grid", "genplan", "owl-snap", "manual"].map(id => byId.get(id)).filter(Boolean);
  const panels = cols.slice(0, 4).map(col => {
    const max = col.key === "pass_pct" ? 100 : col.key.endsWith("fid")
      ? Math.max(...methods.map(r => r[col.key]), Number.EPSILON) : 1;
    return el("div", { className: "mb-plot" }, heading(col), methods.map(row => {
      const value = row[col.key];
      const name = { manual: "Эталон", "owl-snap": "Диффузия OWLv2" }[row.method] || methodName(row);
      return el("div", { className: "mb-bar", "data-method": row.method },
        el("span", {}, name),
        value == null ? el("span") : el("progress", { max, value, title: name }),
        el("span", {}, fmtNum(value, col.digits) + (value != null && col.key === "pass_pct" ? "%" : "")));
    }));
  });
  return el("section", { className: "lab-panel lab-glass" },
    el("h3", {}, "Наш метод и ключевые бейзлайны"), el("div", { className: "mb-chart" }, panels));
}

// Ранжируем только опубликованные оценки методов. Эталон и нижний контроль вне конкурса.
function podium(slice, col) {
  const first = slice.best[col.key] || [];
  const rest = slice.rows.filter(r => !r.is_reference && !first.includes(r.method) && r[col.key] != null);
  const second = (col.lower ? Math.min : Math.max)(...rest.map(r => r[col.key]));
  return row => {
    if (row.is_reference || !first.length) return "";
    if (first.includes(row.method)) return "mb-best";
    return row[col.key] === second ? "mb-second" : "";
  };
}

function score(row, col) {
  const pass = col.key === "pass_pct";
  const value = row[col.key];
  const ci = pass ? [row.pass_ci_low, row.pass_ci_high] : row[col.key + "_ci"];
  const interval = ci?.length === 2 ? `[${ci.map(n => fmtNum(n, col.digits)).join(", ")}]${pass ? "%" : ""}` : "";
  const title = interval ? `95% ДИ${pass ? " (Wilson)" : ""} ${interval}` : "";
  return el("td", { className: col.rank(row), title, "data-label": col.name },
    el("span", {}, pass ? `${row.pass_count}/${row.total} · ${fmtNum(value, 1)}%` : fmtNum(value, col.digits)),
    pass ? el("progress", { value, max: 100 }) : null,
    interval ? el("small", { className: "mb-ci" }, interval) : null);
}

function board(cols, groups, byId) {
  const headers = ["Метод", ...cols.map(heading), "FAIL / отказ", "Окон / slope"];
  const body = el("tbody");
  for (const [label, ids] of groups) {
    if (label) body.append(el("tr", { className: "mb-group" }, el("th", { colSpan: headers.length }, label)));
    for (const id of ids) {
      const row = byId.get(id);
      if (!row) continue;
      body.append(el("tr", { className: id === "gpt" ? "mb-ours" : "" },
        el("th", { scope: "row" }, methodName(row),
          BADGES[id] ? el("span", { className: "lab-tag" }, BADGES[id]) : null),
        cols.map(col => score(row, col)),
        el("td", { "data-label": "FAIL / отказ" }, `${row.fail_count} / ${row.refused_count}`),
        el("td", { "data-label": "Окон / slope" }, `${row.windows} / ${row.slope}`)));
    }
  }
  return el("div", { className: "mb-board" }, el("table", {},
    el("thead", {}, el("tr", {}, headers.map(h => el("th", {}, h)))), body));
}

function leaderboard(slice, cols, byId) {
  const toggle = el("input", { type: "checkbox", checked: mState.showCi });
  toggle.addEventListener("change", () => { mState.showCi = toggle.checked; });
  const ranked = cols.map(col => ({ ...col, rank: podium(slice, col) }));
  const parsers = DIFF_METHOD_PAIRS.flatMap(([raw, snap]) => [raw, snap]);
  const paired = slice.paired_headers?.length && slice.paired_rows?.length;
  return el("section", { className: "lab-panel lab-glass mb-results" },
    el("div", { className: "lab-toolbar" },
      el("h3", {}, "Все методы"),
      el("span", {}, el("b", { className: "mb-best" }, "Лучшее"), " · ", el("u", {}, "Второе место"), " · Без ориентиров"),
      el("label", {}, toggle, "Показать 95% ДИ")),
    board(ranked, GROUPS, byId),
    el("details", { className: "mb-parsers" },
      el("summary", {}, "Показать все 6 вариантов парсеров диффузии"),
      board(ranked, [["", parsers]], byId)),
    paired ? el("details", {},
      el("summary", {}, "Парные разности GPT + Страж минус конкурент · 95 % bootstrap-ДИ и p"),
      buildSimpleTable(slice.paired_headers, slice.paired_rows, 1)) : null);
}

/** @param {Schemas["MetricsHubResponse"]} hub */
function renderSummaryTab(hub, rerender) {
  const slice = hub.test64.modes[mState.mode]?.slices[mState.slice];
  const toolbar = modeToolbar(
    [pillsGroup(SLICE_LABELS, mState.slice, v => { mState.slice = v; rerender(); })],
    pillsGroup([["all23", "Все 23 признака"], ["openings", "Только проёмы"]],
      mState.realism, v => { mState.realism = v; rerender(); }), rerender);
  if (!slice?.rows.length) return el("div", {}, toolbar, "Нет данных для этого среза");
  const byId = new Map(slice.rows.map(r => [r.method, r]));
  const cols = columns(mState.realism === "openings");
  return el("div", { className: "lab-m-stack mb-summary" },
    takeaway(slice, cols, byId), toolbar,
    mState.realism === "openings" && !hub.test64.has_opening_only
      ? el("div", { className: "lab-m-note" }, "Оценки реализма только по проёмам недоступны.") : null,
    chart(cols, byId), leaderboard(slice, cols, byId));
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
  const context = el("div", { className: "mb-context" });
  const subHost = el("div");
  const shell = el("div", { className: "lab-m-stack" },
    el("div", { className: "lab-panel lab-glass", style: "padding:10px 14px" }, subBar, context),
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
    context.hidden = mState.subtab === "summary";
    context.replaceChildren(el("strong", {}, "Что сравниваем"), " · ", CONTEXT[mState.subtab] || "");
    if (mState.subtab === "summary") {
      subHost.replaceChildren(renderSummaryTab(hub, drawSub));
    } else if (mState.subtab === "frontier") {
      const area = el("div", {}, "Загрузка эксперимента…");
      subHost.replaceChildren(area);
      try {
        const { renderFrontier } = await import("/static/lab/frontier.js");
        await renderFrontier(area, mState, ctx.signal);
      } catch (error) {
        area.textContent = "Не удалось открыть эксперимент. " + error;
      }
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

export { buildSimpleTable, fmtNum, labCard, pillsGroup, statusTag };
