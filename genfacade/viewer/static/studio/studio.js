// Продуктовый сайт «GenFacade Studio» (gf#536): стартовый экран с генерацией и галереей,
// проект из трёх вкладок — 3D+BIM, чертёж АР, пайплайн — и общий экспорт в шапке.
// Своей геометрии и своих расчётов здесь нет: 3D — house3d.js/ifc.js, чертёж — stage.js,
// ведомости — schedule.js, переодевание — restyle.js; данные — те же API, что у смотрелки.

import { el, toast } from "/static/dom.js";
import { HouseStage } from "/static/house3d.js";
import { IfcStage } from "/static/ifc_view.js";
import { refusedFrom } from "/static/refusal.js";
import { mountRestyle } from "/static/restyle.js";
import { scheduleView } from "/static/schedule.js";
import { SvgStage } from "/static/stage.js";

const EXAMPLES = [
  { title: "Скандинавский деревянный дом",
    text: "A two-storey Scandinavian house with a gable roof, warm wood siding, white trim and large windows." },
  { title: "Кирпичная классика со ставнями",
    text: "A two-storey brick classic house with a hip roof, white pilasters, shutters and a panelled door." },
  { title: "Современный барнхаус",
    text: "A modern barnhouse with a steep gable roof, dark metal siding, huge glazing and a canopy over the entrance." },
  { title: "Альпийское шале",
    text: "An alpine chalet with a steep gable roof, stone plinth, wooden balconies and carved shutters." },
];
const PROGRESS = ["Читаем план…", "Параметры дома…", "Раскладка стен…", "Привязка и валидатор…",
  "Чертёж и ведомости…"];
const $ = (id) => document.getElementById(id);
const state = {
  options: null, runs: [], meta: null, runId: null, tab: "3d", view3d: "presentation",
  stage: null, restyleLatest: null, restyleInput: null, progress: null, arSvg: false,
};

// ——— запросы ———

async function api(path, body) {
  const init = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  const res = await fetch(path, init);
  if (!res.ok) throw await refusedFrom(res);
  return res.json();
}

const fileUrl = (name) => `/api/runs/${encodeURIComponent(state.runId)}/${name}`;
const staticFile = (name) => `/files/${encodeURIComponent(state.runId)}/${name}`;
const modeTitle = (value) => state.options?.modes.find((m) => m.value === value)?.title ?? value ?? "";

// ——— стартовый экран ———

async function showLanding() {
  disposeStage();
  Object.assign(state, { meta: null, runId: null, restyleLatest: null, restyleInput: null });
  $("project").hidden = true;
  $("landing").hidden = false;
  $("studio-screen").dataset.state = "ready";
  document.title = "GenFacade Studio · фасады и 3D-модель дома по плану";
  await loadRuns();
}

async function loadRuns() {
  state.runs = await api("/api/runs");
  $("st-runs-count").textContent = `${state.runs.length} ${plural(state.runs.length, ["проект", "проекта", "проектов"])}`;
  const cards = state.runs.map(runCard);
  $("st-runs").replaceChildren(...(cards.length ? cards
    : [el("li", { className: "empty-note" }, "Пока пусто — сгенерируйте первый дом выше.")]));
}

const plural = (n, forms) => forms[{ one: 0, few: 1, many: 2, other: 2 }[
  new Intl.PluralRules("ru").select(n)]] ?? forms[2];
const runName = (id) => id.replace(/^\d{8}-\d{6}-/, "").replace(/-\d+$/, "");
const fmtDate = (iso) => new Date(iso).toLocaleString("ru-RU",
  { day: "numeric", month: "short", year: "numeric" });

function runCard(run) {
  const link = el("a", { className: "card", href: `#/run/${encodeURIComponent(run.id)}` });
  const thumb = el("div", { className: "card-thumb" });
  if (run.thumb) {
    const img = el("img", { src: run.thumb, alt: "" });
    img.loading = "lazy";
    thumb.append(img);
  } else {
    thumb.append(houseGlyph());
  }
  const body = el("div", { className: "card-body" });
  const title = el("div", { className: "card-title" });
  title.append(el("h3", {}, runName(run.id)));
  if (run.mode) title.append(el("span", { className: "chip accent" }, modeTitle(run.mode)));
  const meta = el("div", { className: "card-meta" });
  const facts = [run.house?.roof ? state.options.roof[run.house.roof] : null,
    run.house?.floors ? plural(run.house.floors, ["этаж", "этажа", "этажей"]) : null,
    run.model].filter(Boolean);
  for (const [i, fact] of facts.entries()) {
    if (i) meta.append(el("span", { className: "sep" }, "·"));
    meta.append(el("span", {}, fact));
  }
  const foot = el("div", { className: "card-foot" });
  foot.append(el("span", {}, fmtDate(run.date)));
  if (run.warnings) foot.append(el("span", { className: "status warn" }, `${run.warnings} предупр.`));
  body.append(title, meta, foot);
  link.append(thumb, body);
  link.addEventListener("click", (e) => {
    e.preventDefault();
    openProject(run.id, "3d").catch((err) => toast(err.message, "error"));
  });
  const item = el("li");
  item.append(link);
  return item;
}

function houseGlyph() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "house-glyph");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.3");
  for (const d of ["M3 11 12 4l9 7", "M5 10v10h14V10", "M10 20v-5h4v5"]) {
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}

// ——— генерация ———

function buildExamples() {
  const host = $("st-examples");
  host.replaceChildren(...EXAMPLES.map((example) => {
    const button = el("button", { className: "st-example", type: "button" }, example.title);
    button.title = example.text;
    button.addEventListener("click", () => {
      $("st-text").value = example.text;
      $("st-text").focus();
    });
    return button;
  }));
}

function buildModes() {
  const host = $("st-modes");
  host.replaceChildren(...state.options.modes.map((mode) => {
    const label = el("label", { title: mode.hint });
    const input = el("input", { type: "radio", name: "st-mode", value: mode.value });
    input.checked = mode.value === state.options.default_mode;
    label.append(input, el("span", {}, mode.title));
    return label;
  }));
}

// Среда 3D-презентации (gf#560): подписи и список — из настроек смотрелки. «Авто» следует за
// стилем, ручной выбор живёт до смены проекта; в «Техническом» и BIM список скрыт.
function buildEnvironmentPick() {
  const house3d = state.options.house3d;
  $("st-env-label").textContent = house3d.environment_label;
  $("st-env-pick").setAttribute("aria-label", house3d.environment_label);
  const options = [["auto", house3d.environment_auto],
    ...Object.entries(house3d.environments).map(([id, env]) => [id, env.title])];
  $("st-env").replaceChildren(...options.map(([value, title]) => el("option", { value }, title)));
  $("st-env").addEventListener("change", (event) => {
    state.stage?.setEnvironment?.(event.target.value);
  });
}

function syncEnvironmentPick() {
  $("st-env-pick").hidden = state.view3d !== "presentation" || !state.stage;
  if (state.stage) $("st-env").value = state.stage.envPick ?? "auto";
}

async function buildPlans() {
  const plans = await api("/api/plans");
  const select = $("st-plans");
  select.replaceChildren(...plans.map((plan) => el("option", { value: plan.name }, plan.name)));
  if (!plans.length) {
    select.append(el("option", { value: "" }, "Планов нет — положите SVG в plans_dirs"));
    $("st-go").disabled = true;
  }
}

function startProgress() {
  const steps = PROGRESS;
  let i = 0;
  $("st-progress").hidden = false;
  $("st-progress-text").textContent = steps[0];
  state.progress = setInterval(() => {
    i = Math.min(i + 1, steps.length - 1);
    $("st-progress-text").textContent = steps[i];
  }, 900);
}

function stopProgress() {
  clearInterval(state.progress);
  state.progress = null;
  $("st-progress").hidden = true;
}

async function generate() {
  const text = $("st-text").value.trim();
  if (!text) {
    toast("Опишите дом одним предложением — например, выберите чип выше", "error");
    $("st-text").focus();
    return;
  }
  const mode = document.querySelector('input[name="st-mode"]:checked')?.value;
  const plan = $("st-plans").value;
  const button = $("st-go");
  button.disabled = true;
  button.classList.add("busy");
  startProgress();
  try {
    const { id } = await api("/api/runs", { plan_run: { plan, text, mode } });
    await openProject(id, "3d");
    toast(`Готово: ${runName(id)}`);
  } catch (err) {
    toast(err.message, "error");
  } finally {
    stopProgress();
    button.disabled = false;
    button.classList.remove("busy");
  }
}

// ——— маршрут и вкладки проекта ———

async function openProject(id, tab = "3d", { push = true } = {}) {
  const meta = await api(`/api/runs/${encodeURIComponent(id)}`);
  Object.assign(state, { meta, runId: id, view3d: "presentation", restyleLatest: null,
    restyleInput: null });
  $("landing").hidden = true;
  $("project").hidden = false;
  $("studio-screen").dataset.state = "ready";
  renderHead();
  if (push) history.pushState(null, "", `#/run/${encodeURIComponent(id)}?tab=${tab}`);
  await showTab(tab, false);
  document.title = `${runName(id)} · GenFacade Studio`;
  window.scrollTo({ top: 0 });
}

async function showTab(name, push = true) {
  state.tab = name;
  for (const button of document.querySelectorAll(".st-tab")) {
    button.setAttribute("aria-selected", String(button.dataset.tab === name));
  }
  for (const tab of ["3d", "ar", "pipeline"]) $(`st-panel-${tab}`).hidden = tab !== name;
  if (push && state.runId) {
    history.replaceState(null, "", `#/run/${encodeURIComponent(state.runId)}?tab=${name}`);
  }
  disposeStage();
  if (!state.meta) return;
  if (name === "3d") await render3d();
  else if (name === "ar") await renderAr();
  else await renderPipeline();
}

function renderHead() {
  const meta = state.meta, id = state.runId;
  $("st-run-title").textContent = meta.sample ? meta.sample.id : runName(id);
  const facts = [modeTitle(meta.request?.mode),
    meta.layout?.model ? `модель шага 4: ${meta.layout.model}` : null,
    fmtDate(meta.date)].filter(Boolean);
  $("st-run-meta").replaceChildren(...facts.map((fact) => el("span", { className: "chip" }, fact)));
  const sheet = meta.steps?.find((step) => step.n === 6)?.file;
  const svg = sheet ? staticFile(sheet) : null;
  bindDownloads({ svg, dxf: fileUrl("sheet.dxf"),
    ifc: `${fileUrl("house.ifc")}?download=true`, csv: fileUrl("schedule.csv") });
  for (const suffix of ["pdf", "svg", "dxf", "csv"]) {
    $(`st-ar-${suffix}`).href = $(`st-export-${suffix}`).href;
  }
}

// Одна панель экспорта в шапке и её копия над чертежом: ссылки одни и те же.
function bindDownloads({ svg, dxf, ifc, csv }) {
  for (const [name, href] of Object.entries({ svg, dxf, ifc, csv })) {
    const link = $(`st-export-${name}`);
    link.href = href ?? "#";
    link.hidden = !href;
  }
  $("st-export-pdf").href = fileUrl("sheet.pdf");
}

async function downloadPdf(event) {
  event.preventDefault();
  try {
    const res = await fetch(fileUrl("sheet.pdf"));
    if (!res.ok) {
      toast("PDF на этом стенде ещё не собирается — открываю лист SVG для печати", "error");
      const sheet = state.meta?.steps?.find((step) => step.n === 6)?.file;
      if (sheet) window.open(staticFile(sheet), "_blank", "noopener");
      return;
    }
    const blob = await res.blob();
    const link = el("a", { href: URL.createObjectURL(blob), download: `${state.runId}.pdf` });
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  } catch (err) {
    toast(err.message, "error");
  }
}

function disposeStage() {
  state.stage?.dispose?.();
  state.stage = null;
  $("tooltip").hidden = true;
}

// ——— вкладка 1: 3D-модель и BIM ———

async function render3d() {
  disposeStage();
  const scene = $("st-scene"), side = $("st-side");
  scene.replaceChildren();
  side.replaceChildren();
  $("st-snap-slot").replaceChildren();
  $("st-light").hidden = state.view3d !== "presentation";
  scene.dataset.view = state.view3d;
  for (const input of document.querySelectorAll('input[name="st-view"]')) {
    input.checked = input.value === state.view3d;
  }
  try {
    if (state.view3d === "bim") await renderBim(scene, side);
    else await renderHouse(scene, side);
  } catch (err) {
    scene.replaceChildren(el("p", { className: "empty-note" }, err.message));
  } finally {
    syncEnvironmentPick();
  }
}

async function renderHouse(scene, side) {
  const stage = new HouseStage(scene, state.options.house3d);
  state.stage = stage;
  await stage.load(fileUrl("house3d"));
  if (state.tab !== "3d" || state.stage !== stage) return;
  if (state.view3d === "presentation") {
    stage.setMode("presentation");
    const [, , snap] = stage.controls();
    $("st-snap-slot").replaceChildren(snap);
  }
  stage.setAtmosphere(document.querySelector('input[name="st-light"]:checked')?.value ?? "day");
  if (state.restyleLatest?.house3d) await stage.show(state.restyleLatest.house3d, stage.view);
  await mountEditChat(side);
  await mountRestylePanel(side);
}

async function renderBim(scene, side) {
  const tree = el("div", { className: "st-ifc-tree" });
  const details = el("div", { className: "st-ifc-details" });
  side.append(el("h3", { className: "st-side-title" }, "BIM-слои (IFC)"),
    el("p", { className: "st-side-note" },
      "Щёлкните объект в сцене или строку в дереве — подсветится и покажет свойства."),
    tree, details);
  const stage = new IfcStage(scene, state.options.house3d, details);
  state.stage = stage;
  await stage.load(fileUrl("house.ifc"));
  if (state.tab !== "3d" || state.stage !== stage) return;
  buildIfcTree(stage, tree);
}

// Дерево объектов файла по типам IFC. Выбор объекта — тот же, что щелчком по сцене:
// IfcStage._select подсвечивает меш и пишет свойства в панель.
function buildIfcTree(stage, host) {
  const groups = new Map();
  for (const mesh of stage.meshes) {
    const id = mesh.userData.expressID;
    const type = stage.api.GetNameFromTypeCode(stage.api.GetLineType(stage.model, id));
    if (!groups.has(type)) groups.set(type, []);
    groups.get(type).push(id);
  }
  const sorted = [...groups].sort((a, b) => b[1].length - a[1].length);
  host.replaceChildren(...sorted.map(([type, ids]) => ifcGroup(stage, type, ids)));
}

function ifcGroup(stage, type, ids) {
  const box = el("details", { className: "st-ifc-group" });
  box.open = ids.length <= 6;
  const summary = el("summary", { className: "st-ifc-summary" });
  summary.append(el("span", {}, type), el("span", { className: "chip" }, String(ids.length)));
  const list = el("ul", { className: "st-ifc-list" });
  for (const id of ids) {
    const line = stage.api.GetLine(stage.model, id);
    const button = el("button", { className: "st-ifc-item", type: "button" },
      line?.Name?.value || `#${id}`);
    button.addEventListener("click", () => stage._select(id));
    const item = el("li");
    item.append(button);
    list.append(item);
  }
  box.append(summary, list);
  return box;
}

async function mountRestylePanel(side) {
  if (!state.meta?.sheet_json) return;
  try {
    const panel = await mountRestyle(side, {
      api, runId: state.runId, sheetUrl: staticFile(state.meta.sheet_json), labels: state.options,
      onUpdate: syncRestyle,
      onReset: () => {
        state.restyleLatest = state.restyleInput = null;
        return render3d();
      },
      saved: state.restyleLatest ? { input: state.restyleInput, result: state.restyleLatest } : null,
    });
    state.restyle = panel;
  } catch (err) {
    toast(err.message, "error");
  }
}

function syncRestyle(result, input) {
  Object.assign(state, { restyleLatest: result, restyleInput: input });
  if (!state.stage || !result.house3d) return;
  state.stage.show(result.house3d, state.stage.view).catch((err) => toast(err.message, "error"));
}

// ——— чат итеративных правок и версии дома (gf#573) ———

async function mountEditChat(side) {
  if (!state.meta?.sheet_json) return;
  const box = el("section", { className: "st-chat", id: "st-chat" });
  const head = el("div", { className: "st-chat-head" });
  head.append(el("h3", { className: "st-side-title" }, "Изменить дом (чат)"));
  const verBar = el("div", { className: "st-versions", id: "st-versions" });
  const feed = el("div", { className: "st-chat-feed", id: "st-chat-feed" });
  const form = el("form", { className: "st-chat-form" });
  const input = el("input", {
    className: "input st-chat-input",
    type: "text",
    placeholder: "Крыша мансардная, добавить террасу…",
    autocomplete: "off",
  });
  const submit = el("button", { className: "btn st-chat-send", type: "submit" }, "Применить");
  form.append(input, submit);
  box.append(head, verBar, feed, form);
  side.append(box);

  const renderVersions = (versions, current) => {
    verBar.replaceChildren();
    for (const item of versions ?? []) {
      const btn = el(
        "button",
        {
          className: `st-ver${item.version === current ? " active" : ""}`,
          type: "button",
          title: item.prompt || item.reply || `v${item.version}`,
        },
        `v${item.version}`,
      );
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        try {
          const res = await api(fileUrl(`versions/${item.version}/restore`), {});
          renderVersions(res.versions, res.version);
          applyEditBundle(res);
          toast(`Версия v${res.version}`);
        } catch (err) {
          toast(err.message, "error");
        } finally {
          btn.disabled = false;
        }
      });
      verBar.append(btn);
    }
  };

  const appendMessage = (prompt, reply, unsupported) => {
    if (prompt) feed.append(el("p", { className: "st-chat-msg st-chat-user" }, prompt));
    if (reply) feed.append(el("p", { className: "st-chat-msg st-chat-bot" }, reply));
    if (unsupported?.length) {
      feed.append(
        el(
          "p",
          { className: "st-chat-msg st-chat-unsupported" },
          `Не поддерживается: ${unsupported.join(", ")}`,
        ),
      );
    }
    feed.scrollTop = feed.scrollHeight;
  };

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const prompt = input.value.trim();
    if (!prompt) return;
    input.disabled = submit.disabled = true;
    try {
      const res = await api(fileUrl("edit"), { prompt });
      input.value = "";
      appendMessage(prompt, res.reply, res.unsupported);
      renderVersions(res.versions, res.version);
      if (res.changed) applyEditBundle(res);
    } catch (err) {
      toast(err.message, "error");
    } finally {
      input.disabled = submit.disabled = false;
      input.focus();
    }
  });

  try {
    const info = await api(fileUrl("versions"));
    renderVersions(info.versions, info.current);
    for (const item of (info.versions ?? []).slice(-4)) {
      if (item.prompt) appendMessage(item.prompt, item.reply, item.unsupported);
    }
  } catch (err) {
    toast(err.message, "error");
  }
}

function applyEditBundle(res) {
  state.restyleLatest = { svg: res.svg, house3d: res.house3d };
  if (state.stage && res.house3d) {
    state.stage.show(res.house3d, state.stage.view).catch((err) => toast(err.message, "error"));
    if (res.environment) state.stage.setEnvironment?.(res.environment);
  }
}

// ——— вкладка 2: чертёж АР и ведомости ———

async function renderAr() {
  const canvas = $("st-ar-canvas"), scheduleHost = $("st-ar-schedule");
  canvas.replaceChildren();
  scheduleHost.replaceChildren();
  $("st-ar-zoom").textContent = "100%";
  const sheet = state.meta?.steps?.find((step) => step.n === 6)?.file;
  if (!sheet) {
    canvas.append(el("p", { className: "empty-note" }, "У прогона нет листа фасадов."));
    return;
  }
  const stage = new SvgStage(canvas, {
    tooltip: $("tooltip"), labels: state.options,
    onZoom: (percent) => { $("st-ar-zoom").textContent = `${percent}%`; },
  });
  state.stage = stage;
  try {
    await stage.load(staticFile(sheet));
    await preferAr(stage);
    if (state.restyleLatest?.svg) stage.show(state.restyleLatest.svg, { fit: false });
  } catch (err) {
    canvas.replaceChildren(el("p", { className: "empty-note" }, err.message));
  }
  $("st-ar-fit").onclick = () => stage.fit();
  await loadSchedule(scheduleHost);
}

// Полный чертёж АР (gf#535), если он уже на стенде; иначе — лист фасадов прогона.
async function preferAr(stage) {
  if (!state.arSvg) return;
  const res = await fetch(fileUrl("ar.svg"));
  if (res.ok) stage.show(await res.text());
}

async function loadSchedule(host) {
  try {
    const schedule = await api(fileUrl("schedule"));
    host.append(scheduleView(schedule, { csvUrl: fileUrl("schedule.csv"), labels: state.options }));
  } catch (err) {
    host.append(el("p", { className: "empty-note" }, `Ведомости: ${err.message}`));
  }
}

// ——— вкладка 3: пайплайн для защиты ———

async function renderPipeline() {
  const host = $("st-pipe");
  host.replaceChildren(el("p", { className: "empty-note" }, "Собираем шаги прогона…"));
  try {
    host.replaceChildren(...pipelineSteps(await api(fileUrl("pipeline"))));
  } catch (err) {
    host.replaceChildren(el("p", { className: "empty-note" }, err.message));
  }
}

function pipelineSteps(data) {
  return [
    stepCard(1, "Вход", inputBody(data)),
    stepCard(2, "Параметры дома", specBody(data)),
    stepCard(3, "Выход модели", modelBody(data)),
    stepCard(4, "После кодовой обработки", checkBody(data)),
  ];
}

function stepCard(n, title, body) {
  const card = el("section", { className: "st-step" });
  const head = el("div", { className: "st-step-head" });
  head.append(el("span", { className: "st-step-n" }, `шаг ${n}`), el("h2", {}, title));
  card.append(head, ...body);
  return card;
}

function inputBody(data) {
  const run = data.run ?? {};
  const nodes = [el("p", { className: "st-prompt" }, run.text || "Описание не сохранилось")];
  const facts = el("dl", { className: "facts" });
  for (const [key, value] of [["Режим", modeTitle(run.mode)], ["План", run.plan]]) {
    if (value) facts.append(el("dt", {}, key), el("dd", {}, value));
  }
  nodes.push(facts);
  if (data.plan_svg) {
    const box = el("div", { className: "st-plan" });
    box.append(el("img", { src: staticFile(data.plan_svg), alt: "План дома" }));
    nodes.push(box);
  }
  return nodes;
}

function specBody(data) {
  const spec = data.spec?.spec;
  if (!spec) return [el("p", { className: "empty-note" }, "Шаг 1 не записан.")];
  const facts = el("dl", { className: "facts" });
  const rows = [["Стиль", state.options.style?.[spec.style] ?? (spec.style || "—")], ["Этажей", spec.floors],
    ["Крыша", state.options.roof[spec.roof?.kind] ?? spec.roof?.kind],
    ["Сторон плана", data.model?.facades ?? "—"]];
  for (const [key, value] of rows) facts.append(el("dt", {}, key), el("dd", {}, String(value)));
  const palette = el("div", { className: "st-palette" });
  for (const material of spec.materials ?? []) {
    const swatch = el("span", { className: "swatch" });
    swatch.style.background = material.color || data.spec.colors?.[material.id] || "transparent";
    const item = el("span", { className: "st-swatch" });
    item.title = `${state.options.role?.[material.id] ?? material.id} · ${state.options.kind?.[material.kind] ?? material.kind}`;
    item.append(swatch);
    palette.append(item);
  }
  return [facts, el("p", { className: "st-note" }, "Это же условие видит модель шага 4."), palette];
}

function modelBody(data) {
  const model = data.model;
  if (!model) return [el("p", { className: "empty-note" }, "Модель шага 4 не ответила.")];
  const stats = el("div", { className: "st-stats" });
  for (const [label, value] of [["элементов", model.elements], ["зон отделки", model.zones],
    ["сторон", model.facades], ["попыток", model.attempts]]) {
    const box = el("div", { className: "st-stat" });
    box.append(el("b", {}, String(value)), el("span", {}, label));
    stats.append(box);
  }
  const nodes = [el("p", { className: "st-note" }, `Ответ: ${model.name ?? "модель"}`), stats];
  nodes.push(rawJson(model.file));
  return nodes;
}

function checkBody(data) {
  const check = data.check;
  if (!check) return [el("p", { className: "empty-note" }, "Проверка не записана.")];
  const ok = check.errors === 0;
  const status = el("p", { className: `status ${ok ? "ok" : "bad"}` });
  status.append(el("span", { className: "dot" }),
    el("span", {}, ok ? `0 ошибок · ${check.warnings} предупреждений` : `${check.errors} ошибок`));
  const facts = el("dl", { className: "facts" });
  facts.append(el("dt", {}, "Привязано проёмов"), el("dd", {}, String(check.openings)));
  const nodes = [status, facts];
  if (check.violations?.length) {
    const list = el("ul", { className: "st-violations" });
    for (const violation of check.violations.slice(0, 8)) {
      const side = violation.side == null ? "" : `сторона ${violation.side}: `;
      list.append(el("li", {}, `${side}${violation.rule}: ${violation.message}`));
    }
    nodes.push(list);
  }
  return nodes;
}

function rawJson(file) {
  const box = el("details", { className: "st-raw" });
  const pre = el("pre", { className: "st-json" });
  box.append(el("summary", {}, "Сырой ответ модели (JSON)"), pre);
  box.addEventListener("toggle", async () => {
    if (!box.open || box.dataset.loaded) return;
    box.dataset.loaded = "1";
    try {
      pre.textContent = JSON.stringify(await api(staticFile(file)), null, 2);
    } catch (err) {
      pre.textContent = err.message;
    }
  });
  return box;
}

// ——— запуск ———

function bindEvents() {
  $("st-form").addEventListener("submit", (event) => {
    event.preventDefault();
    generate();
  });
  $("st-back").addEventListener("click", () => {
    history.pushState(null, "", "#/");
    showLanding().catch((err) => toast(err.message, "error"));
  });
  $("st-export-pdf").addEventListener("click", downloadPdf);
  $("st-ar-pdf").addEventListener("click", downloadPdf);
  for (const button of document.querySelectorAll(".st-tab")) {
    button.addEventListener("click", () => showTab(button.dataset.tab)
      .catch((err) => toast(err.message, "error")));
  }
  for (const input of document.querySelectorAll('input[name="st-view"]')) {
    input.addEventListener("change", () => {
      state.view3d = input.value;
      render3d().catch((err) => toast(err.message, "error"));
    });
  }
  for (const input of document.querySelectorAll('input[name="st-light"]')) {
    input.addEventListener("change", () => {
      state.stage?.setAtmosphere?.(input.value);
    });
  }
  window.addEventListener("popstate", () => {
    route().catch((err) => toast(err.message, "error"));
  });
}

async function route() {
  const [path, query] = location.hash.replace(/^#\/?/, "").split("?");
  const match = /^run\/([^/?]+)$/.exec(path);
  if (!match) return showLanding();
  const tab = new URLSearchParams(query ?? "").get("tab") ?? "3d";
  return openProject(decodeURIComponent(match[1]), tab, { push: false });
}

async function init() {
  state.options = await api("/api/options");
  const studio = await api("/api/studio");
  state.arSvg = studio.ar_svg === true;
  buildExamples();
  buildModes();
  buildEnvironmentPick();
  await buildPlans();
  bindEvents();
  await route();
}

init().catch((err) => {
  $("studio-screen").dataset.state = "error";
  toast(err.message, "error");
});
